# app/sequential_executor.py
import logging
from typing import Any, Dict, List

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
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError

from app.agent import GenericMCPAgent
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SequentialAgentExecutor(AgentExecutor):
    """
    A2A-compliant executor that runs a list of sub-agents sequentially.

    Config schema (provided via deploy with workflow_type=="sequential"):
      {
        "workflow_type": "sequential",
        "steps": [agent_id, ...],      # list of previously deployed agent_ids
        "step_configs": [ {single-agent cfg}, ... ]  # captured at deploy time
      }
    Each step is executed as a GenericMCPAgent with its own prompt/tools.
    """

    def __init__(self, agent_config: Dict[str, Any]):
        self.agent_config = agent_config
        self.step_configs: List[Dict[str, Any]] = agent_config.get("step_configs", [])

    def _build_step_node(
        self,
        step_cfg: Dict[str, Any],
        updater: TaskUpdater,
        task_id: str,
        context_id: str,
        steps_total: int,
    ):
        agent = GenericMCPAgent(
            prompt=step_cfg["prompt"],
            mcp_urls=step_cfg["mcp_urls"],
            model_source=step_cfg.get("model_source"),
            model_name=step_cfg.get("model_name"),
        )

        async def node(state: Dict[str, Any]) -> Dict[str, Any]:
            # Orchestration-level start message
            idx = int(state.get("step_index", 0)) + 1
            await updater.update_status(
                TaskState.working,
                new_agent_text_message(
                    f"Starting step {idx}/{steps_total}: {step_cfg.get('name', 'agent')}",
                    context_id,
                    task_id,
                ),
            )

            prev_text = state.get("last_output") or state["input"]
            last_message = None
            async for item in agent.astream(prev_text, context_id):
                is_task_complete = item["is_task_complete"]
                require_user_input = item["require_user_input"]

                if not is_task_complete and not require_user_input:
                    await updater.update_status(
                        TaskState.working,
                        new_agent_text_message(item["content"], context_id, task_id),
                    )
                elif require_user_input:
                    # Bubble input request and signal halt to the graph
                    await updater.update_status(
                        TaskState.input_required,
                        new_agent_text_message(item["content"], context_id, task_id),
                        final=True,
                    )
                    return {
                        **state,
                        "halt": True,
                        "step_index": idx,
                    }
                else:
                    last_message = item["content"]

            if last_message is None:
                last_message = ""

            # Orchestration-level complete message
            await updater.update_status(
                TaskState.working,
                new_agent_text_message(
                    f"Completed step {idx}/{steps_total}", context_id, task_id
                ),
            )

            return {
                **state,
                "last_output": last_message,
                "step_index": idx,
                "halt": False,
            }

        return node

    def _build_graph(
        self,
        step_configs: List[Dict[str, Any]],
        updater: TaskUpdater,
        task_id: str,
        context_id: str,
    ):
        steps_total = len(step_configs)
        graph = StateGraph(dict)

        previous = START
        for i, cfg in enumerate(step_configs, start=1):
            node_name = f"step_{i}"
            graph.add_node(
                node_name,
                self._build_step_node(cfg, updater, task_id, context_id, steps_total),
            )
            graph.add_edge(previous, node_name)

            def route(state: Dict[str, Any]) -> str:
                return "halt" if state.get("halt") else "cont"

            next_name = f"step_{i + 1}" if i < steps_total else "END"
            graph.add_conditional_edges(
                node_name,
                route,
                {
                    "halt": END,
                    "cont": next_name if next_name != "END" else END,
                },
            )
            previous = node_name

        memory = MemorySaver()
        return graph.compile(checkpointer=memory)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        if self._validate_request(context):
            raise ServerError(error=InvalidParamsError())

        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)  # type: ignore
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.contextId)

        if not self.step_configs:
            raise ServerError(error=InvalidParamsError())

        try:
            graph = self._build_graph(
                step_configs=self.step_configs,
                updater=updater,
                task_id=task.id,
                context_id=task.contextId,
            )

            init_state: Dict[str, Any] = {
                "input": query,
                "last_output": "",
                "step_index": 0,
                "steps_total": len(self.step_configs),
                "context_id": task.contextId,
                "halt": False,
            }

            final_state = await graph.ainvoke(
                init_state,
                config={"configurable": {"thread_id": task.contextId}},
            )

            if final_state.get("halt"):
                # Input required already emitted; stop here.
                return

            result_text = final_state.get("last_output", "")
            await updater.add_artifact(
                [Part(root=TextPart(text=result_text))],
                name="sequential-result",
            )
            await updater.complete()

        except Exception as e:
            logger.exception("Error in sequential workflow execution")
            raise ServerError(error=InternalError()) from e

    def _validate_request(self, context: RequestContext) -> bool:
        return False

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())
