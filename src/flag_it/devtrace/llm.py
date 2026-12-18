"""Record the agent's conversation on the trace by wrapping its LLM client. The agent code is unchanged.

Each call records only what is new since the previous call (the first call records the system prompt and
the opening message; later calls record the tool results the agent sends back), then the model's reply,
or the error the call raised.
"""

from collections.abc import Sequence
from dataclasses import asdict
from uuid import UUID

from flag_it.decide.agent.llm import LlmClient, Message, Reply, ToolSpec
from flag_it.devtrace.events import emit


class TracingClient:
    def __init__(self, inner: LlmClient, txn_id: UUID, decision_id: UUID) -> None:
        self._inner = inner
        self._txn_id = txn_id
        self._decision_id = str(decision_id)
        self._sent = 0
        self._turn = 0

    @property
    def model_tag(self) -> str:
        return self._inner.model_tag

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        force_tool: str | None = None,
    ) -> Reply:
        self._turn += 1
        new = [asdict(m) for m in messages[self._sent :]]
        request = {
            "decision_id": self._decision_id,
            "turn": self._turn,
            "model": self.model_tag,
            "messages": new,
            "force_tool": force_tool,
        }
        if self._turn == 1:
            request["system"] = system
            request["tools"] = [spec.name for spec in tools]
        emit(self._txn_id, "agent.request", **request)
        self._sent = len(messages)
        try:
            reply = self._inner.complete(
                system=system, messages=messages, tools=tools, force_tool=force_tool
            )
        except Exception as error:
            emit(
                self._txn_id,
                "agent.error",
                decision_id=self._decision_id,
                turn=self._turn,
                error=f"{type(error).__name__}: {error}",
            )
            raise
        emit(
            self._txn_id,
            "agent.reply",
            decision_id=self._decision_id,
            turn=self._turn,
            **asdict(reply),
        )
        self._sent += (
            1  # the agent appends the reply as an assistant message; it is already recorded
        )
        return reply
