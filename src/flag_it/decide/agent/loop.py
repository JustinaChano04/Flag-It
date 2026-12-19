"""The agent's tool loop (contracts.md step 7).

The model works with the tools and ends by calling submit_verdicts. Its arguments hold the verdicts keyed
by check ID, every listed check required (prompt.build_answer_format), and are turned back into AgentOutput's list
before validation. Tool calls are bounded by settings.max_tool_calls: once reached, the tool results carry
an instruction to answer now and the next request asks the client to force submit_verdicts, so the model
answers with what it has (a check it can't settle is unsure, which sends the run to a person). Some models
can't be forced to call a tool (the Anthropic adapter never forces), so the instruction stays in the
history and a reply without an answer still gets the one retry below. An invalid answer (a schema error,
or a missing or extra check) is sent back as an error and the model gets one retry; the second failure is
InvalidOutput.
"""

from collections.abc import Sequence
from typing import Protocol

from pydantic import ValidationError

from flag_it.contracts.decide import AgentOutput
from flag_it.contracts.rules import AgentSettings
from flag_it.decide.agent.llm import LlmClient, Message, ToolResult, ToolSpec, ToolUse
from flag_it.decide.agent.prompt import SUBMIT, build_answer_format, unkey

LIMIT_REACHED = f"You have used all your tool calls. Answer now by calling {SUBMIT}."


class InvalidOutput(Exception):
    """The model's answer failed validation, again after one retry."""


class Toolbox(Protocol):
    def specs(self) -> Sequence[ToolSpec]: ...

    def call(self, use: ToolUse) -> ToolResult: ...


def _problems(arguments: dict, check_ids: Sequence[str]) -> tuple[AgentOutput | None, str | None]:
    """Validate the keyed answer. The missing-or-extra check stays for clients whose server does not
    enforce the schema (the Anthropic adapter does not send strict)."""
    listed = unkey(arguments)
    try:
        output = AgentOutput.model_validate(listed)
    except ValidationError as error:
        first = error.errors()[0]
        loc = list(first["loc"])
        verdicts = listed.get("verdicts")
        # name the check, not the list index unkey made: verdicts.3.result -> verdicts.OSU-PRH-09a.result
        if len(loc) > 1 and loc[0] == "verdicts" and isinstance(loc[1], int):
            if isinstance(verdicts, list) and loc[1] < len(verdicts):
                body = verdicts[loc[1]]
                if isinstance(body, dict) and "check_id" in body:
                    loc[1] = body["check_id"]
        return None, f"invalid answer: {first['msg']} (at {'.'.join(str(p) for p in loc)})"
    got, wanted = {v.check_id for v in output.verdicts}, set(check_ids)
    if got != wanted:
        return None, (
            f"invalid answer: give exactly one verdict for each of {sorted(wanted)}; "
            f"missing {sorted(wanted - got)}, not asked for {sorted(got - wanted)}"
        )
    return output, None


def run_agent(
    client: LlmClient,
    *,
    system: str,
    user_message: str,
    toolbox: Toolbox,
    settings: AgentSettings,
    check_ids: Sequence[str],
) -> AgentOutput:
    messages: list[Message] = [Message("user", user_message)]
    tools = (*toolbox.specs(), build_answer_format(check_ids))
    calls = 0
    retried = False
    while True:
        force = SUBMIT if calls >= settings.max_tool_calls else None
        reply = client.complete(system=system, messages=messages, tools=tools, force_tool=force)
        # An assistant message with no text and no tool calls is an empty content list, which the API rejects.
        messages.append(
            Message(
                "assistant",
                reply.text or ("" if reply.tool_uses else "(no answer)"),
                reply.tool_uses,
            )
        )
        submitted = next((u for u in reply.tool_uses if u.name == SUBMIT), None)
        if submitted is None:
            if not reply.tool_uses:  # prose only
                if retried:
                    raise InvalidOutput("the model did not submit an answer")
                retried = True
                messages.append(Message("user", f"Answer by calling {SUBMIT}."))
                continue
            results: list[ToolResult] = []
            for use in reply.tool_uses:
                if calls >= settings.max_tool_calls:
                    results.append(ToolResult(use.id, "tool call limit reached: answer now", True))
                else:
                    calls += 1
                    results.append(toolbox.call(use))
            # Appended once, with the results that reach the cap, and kept: the history stays append-only.
            at_cap = calls >= settings.max_tool_calls
            messages.append(
                Message("user", LIMIT_REACHED if at_cap else "", tool_results=tuple(results))
            )
            continue
        output, problem = _problems(dict(submitted.arguments), check_ids)
        if output is not None:
            return output
        if retried:
            raise InvalidOutput(problem)
        retried = True
        messages.append(
            Message(
                "user",
                tool_results=tuple(
                    ToolResult(
                        u.id,
                        problem if u.id == submitted.id else "not run: fix your answer first",
                        True,
                    )
                    for u in reply.tool_uses
                ),
            )
        )
