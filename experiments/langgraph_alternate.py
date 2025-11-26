# app/supervisor_executor.py
import json
import logging
import os
from typing import Any, Dict, List, Optional

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    InvalidParamsError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
    Message,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError

from app.agent import GenericMCPAgent
from langgraph.checkpoint.memory import MemorySaver
from langgraph_supervisor import create_supervisor
from langchain_openai import ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import AIMessage, ToolMessage
from langgraph._internal._runnable import RunnableCallable
from langgraph._internal._config import patch_configurable
from langgraph.pregel.remote import RemoteGraph
from uuid import UUID, uuid5, uuid4
from psycopg import AsyncConnection
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.config import DB_CONN
from langgraph_supervisor.handoff import METADATA_KEY_HANDOFF_DESTINATION
from typing import Annotated
from langchain_core.tools import tool, BaseTool, InjectedToolCallId
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from langgraph_supervisor import create_handoff_tool
from langchain_core.messages import HumanMessage, ToolMessage


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_custom_handoff_tool(
    *, agent_name: str, name: str | None, description: str | None
) -> BaseTool:
    @tool(name, description=description)
    def handoff_to_agent(
        task_description: Annotated[
            str,
            "Detailed description of what the next agent should do, including all of the relevant context.",
        ],
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ):
        tool_message = ToolMessage(
            content=f"Successfully transferred to {agent_name}",
            name=name,
            tool_call_id=tool_call_id,
        )
        messages = state["messages"]

        return Command(
            goto=agent_name,
            graph=Command.PARENT,
            update={
                "messages": messages + [tool_message],
                "active_agent": agent_name,
                "task_description": task_description,
            },
        )

    handoff_to_agent.metadata = {METADATA_KEY_HANDOFF_DESTINATION: agent_name}
    return handoff_to_agent


class SupervisorAgentExecutor(AgentExecutor):
    """A2A executor that runs a supervisor graph coordinating sub-agents."""

    def __init__(self, agent_config: Dict[str, Any]):
        self.agent_config = agent_config
        self.sub_agents: List[Dict[str, Any]] = agent_config.get("step_configs", [])
        self.prompt = agent_config.get("prompt", "You are a helpful supervisor")
        self.model_source = agent_config.get("model_source")
        self.model_name = agent_config.get("model_name")

    def _make_streaming_call_agent(
        self,
        agent: GenericMCPAgent,
        updater: TaskUpdater,
        task_id: str,
        context_id: str,
    ) -> RunnableCallable:
        """Wrap a GenericMCPAgent to stream intermediate events via TaskUpdater."""

        def call_agent(state: dict, config: Optional[Dict[str, Any]] = None) -> dict:
            import asyncio

            return asyncio.run(acall_agent(state, config))

        async def acall_agent(
            state: dict, config: Optional[Dict[str, Any]] = None
        ) -> dict:
            # 1) Normalize config shape

            ai_message = state["messages"][-2]
            if ai_message.tool_calls:
                tool_call = ai_message.tool_calls[0]
                task_description = tool_call["args"]["task_description"]

            if task_description:
                state = {"messages": [HumanMessage(content=task_description)]}

            base_cfg = config or {}
            cfg: Dict[str, Any] = {
                "configurable": dict(base_cfg.get("configurable") or {})
            }

            if not cfg["configurable"].get("thread_id"):
                derived_tid = (
                    f"{context_id}:{getattr(agent._graph, 'name', 'subagent')}"
                )
                cfg["configurable"]["thread_id"] = derived_tid

            if isinstance(agent._graph, RemoteGraph):
                parent_tid = cfg["configurable"]["thread_id"]
                namespaced_tid = str(
                    uuid5(UUID(int=0), f"{parent_tid}:{agent._graph.name}")
                )
                cfg = patch_configurable(cfg, {"thread_id": namespaced_tid})

            # 4) Stream updates
            async for item in agent._graph.astream(state, cfg, stream_mode="values"):
                print("item from acall", item)
                message = item["messages"][-1]
                open("message.txt", "a").write(str(item["messages"]) + "\n")

                if isinstance(message, AIMessage):
                    for rs in agent._extract_reasoning_summaries(message):
                        msg = Message(
                            role="agent",
                            parts=[
                                Part(
                                    root=TextPart(
                                        text=rs, metadata={"eventType": "reasoning"}
                                    )
                                )
                            ],
                            message_id=str(uuid4()),
                        )
                        await updater.update_status(TaskState.working, msg)
                    if message.tool_calls:
                        tool_names, args = (
                            agent._extract_tool_names_from_ai_message(message) or []
                        )
                        names_str = (
                            ", ".join(tool_names) if tool_names else "MCP tool(s)"
                        )
                        msg = Message(
                            role="agent",
                            parts=[
                                Part(
                                    root=TextPart(
                                        text=names_str,
                                        metadata={
                                            "eventType": "tool_call",
                                            "tool_names": tool_names,
                                            "args": args,
                                        },
                                    )
                                )
                            ],
                            message_id=str(uuid4()),
                        )
                        await updater.update_status(TaskState.working, msg)

                elif isinstance(message, ToolMessage):
                    print("tool message", message)
                    if getattr(message, "name", None) == "ask_user":
                        q = (
                            message.content
                            if isinstance(message.content, str)
                            else str(message.content)
                        )
                        msg = Message(
                            role="agent",
                            parts=[
                                Part(
                                    root=TextPart(
                                        text=q, metadata={"eventType": "input_required"}
                                    )
                                )
                            ],
                            message_id=str(uuid4()),
                        )
                        await updater.update_status(
                            TaskState.input_required, msg, final=True
                        )
                        break

                    elif "assign_to" in getattr(message, "name", None):
                        content = (
                            message.content
                            if isinstance(message.content, str)
                            else str(message.content)
                        )
                        msg = Message(
                            role="agent",
                            parts=[
                                Part(
                                    root=TextPart(
                                        text=content,
                                        metadata={"eventType": "agent_transfer"},
                                    )
                                )
                            ],
                            message_id=str(uuid4()),
                        )
                        await updater.update_status(TaskState.working, msg)

                    else:
                        content, source_name, raw_text, error_flag = (
                            agent._summarize_tool_message(message)
                        )
                        msg = Message(
                            role="agent",
                            parts=[
                                Part(
                                    root=TextPart(
                                        text=content,
                                        metadata={
                                            "eventType": "tool_result",
                                            "source_name": source_name,
                                            "raw_text": raw_text,
                                            "error_flag": error_flag,
                                        },
                                    )
                                )
                            ],
                            message_id=str(uuid4()),
                        )
                        await updater.update_status(TaskState.working, msg)

            # 5) IMPORTANT: use the SAME cfg for get_state()
            state_obj = agent._graph.get_state(cfg)
            messages = state_obj.values.get("messages", [])
            return {"messages": messages}

        return RunnableCallable(call_agent, acall_agent)

    async def _build_graph(
        self,
        updater: TaskUpdater,
        task_id: str,
        context_id: str,
        checkpointer: Optional[Any] = None,
    ):
        agents = []
        built_agents: List[GenericMCPAgent] = []
        print("sub_agents", self.sub_agents)
        for cfg in self.sub_agents:
            cfg = cfg.dict()
            gagent = GenericMCPAgent(
                prompt=cfg["prompt"],
                mcp_urls=cfg.get("mcp_urls", []),
                model_source=cfg.get("model_source"),
                model_name=cfg.get("model_name"),
                name=cfg.get("name"),
            )
            # Sub-agents remain stateless under supervisor
            await gagent._build_graph(MemorySaver())
            agents.append(gagent._graph)
            built_agents.append(gagent)

        # Build supervisor model
        model_source = self.model_source or "other"
        if model_source == "google":
            supervisor_llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash")
        else:
            supervisor_llm = ChatOpenAI(
                model=self.model_name or "gpt-5-nano",
                openai_api_key=os.getenv("OPENAI_API_KEY", "EMPTY"),
            )

        # workflow = create_supervisor(
        #     agents,
        #     model=supervisor_llm,
        #     prompt=self.prompt,
        #     include_agent_name="inline",
        #     tools = [
        #         create_custom_handoff_tool(agent_name="workspace_agent", name="assign_to_workspace_agent" , description="Assign the task to the workspace agent"),
        #         create_custom_handoff_tool(agent_name="domain_agent", name="assign_to_domain_checker_agent" , description="Assign the task to the domain agent"),
        #     ]
        # )
        workflow = create_supervisor(
            agents,
            model=supervisor_llm,
            prompt=self.prompt,
            include_agent_name="inline",
            tools=[
                # dynamically generate: name = "assign_to_<agent_name>", description = "Assign the task to the <agent_name>"
                *[
                    create_custom_handoff_tool(
                        agent_name=(
                            getattr(gagent._graph, "name", gagent.name) or gagent.name
                        ),
                        name=f"assign_to_{(getattr(gagent._graph, 'name', gagent.name) or gagent.name)}",
                        description=f"Assign the task to the {(getattr(gagent._graph, 'name', gagent.name) or gagent.name)}",
                    )
                    for gagent in built_agents
                ]
            ],
        )

        # Replace each node's runnable with streaming wrapper
        for gagent in built_agents:
            node_spec = workflow.nodes.get(gagent._graph.name)
            print("node_spec", node_spec)
            if node_spec is None:
                continue
            node_spec.runnable = self._make_streaming_call_agent(
                gagent, updater, task_id, context_id
            )

        # Use provided checkpointer (e.g., AsyncPostgresSaver) for supervisor-level persistence
        memory = checkpointer if checkpointer is not None else MemorySaver()
        return workflow.compile(checkpointer=memory)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        if self._validate_request(context):
            raise ServerError(error=InvalidParamsError())

        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)  # type: ignore
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.contextId)

        try:
            # Supervisor-level Postgres checkpointer
            async with await AsyncConnection.connect(DB_CONN, autocommit=True) as conn:
                checkpointer = AsyncPostgresSaver(conn)
                await checkpointer.setup()

                graph = await self._build_graph(
                    updater=updater,
                    task_id=task.id,
                    context_id=task.contextId,
                    checkpointer=checkpointer,
                )

                inputs = {"messages": [("user", query)]}
                config = {"configurable": {"thread_id": task.contextId}}

                async for item in graph.astream(inputs, config, stream_mode="values"):
                    message = item["messages"][-1]
                    print("message", message)
                    open("message.txt", "a").write(str(message) + "\n")
                    print("tool message", message)

                    if isinstance(message, ToolMessage):
                        if getattr(message, "name", None) == "ask_user":
                            q = (
                                message.content
                                if isinstance(message.content, str)
                                else str(message.content)
                            )
                            await updater.update_status(
                                TaskState.input_required,
                                new_agent_text_message(q, task.contextId, task.id),
                                final=True,
                            )
                            return
                        elif "assign_to" in getattr(message, "name", None):
                            content = (
                                message.content
                                if isinstance(message.content, str)
                                else str(message.content)
                            )
                            msg = Message(
                                role="agent",
                                parts=[
                                    Part(
                                        root=TextPart(
                                            text=content,
                                            metadata={"eventType": "agent_transfer"},
                                        )
                                    )
                                ],
                                message_id=str(uuid4()),
                            )
                            await updater.update_status(TaskState.working, msg)

                state = await graph.aget_state(config)
                messages = state.values.get("messages", [])
                final_text = ""
                for m in reversed(messages):
                    if isinstance(m, AIMessage) and m.content:
                        final_text = m.content
                        break

                await updater.add_artifact(
                    [Part(root=TextPart(text=final_text))], name="supervisor-result"
                )
                await updater.complete()

        except Exception as e:
            logger.exception("Error in supervisor workflow execution")
            raise ServerError(error=InternalError()) from e

    def _validate_request(self, context: RequestContext) -> bool:
        return False

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())
