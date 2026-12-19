"""A stand-in judge: an LlmClient that calls no model, for running the whole pipeline without an API.

Set FLAG_IT_JUDGE_MODEL=stand-in. Its verdicts mean nothing; it exists to exercise everything around the
judge on real data: the loop, the tools and their history queries, the guardrails, routing and storage.

- First request: it calls cardholder_history and policy_lookup, so the tools and the ledger run.
- Second request: it submits one verdict per listed check, with citations that resolve.
- Each transaction gets one of three outcomes, picked from a hash of the user message, so a rerun gives
  the same answer and a batch reaches every agent route: all pass (agent_approve, about 40%), one fail
  (agent_flag, about 30%), or one unsure (human_review, about 30%).
"""

import hashlib
import json
from collections.abc import Sequence
from typing import Any

from flag_it.decide.agent.llm import Message, Reply, ToolSpec, ToolUse
from flag_it.decide.agent.prompt import SUBMIT

MODEL_TAG = "stand-in"


def _outcome(digest: bytes) -> str:
    bucket = digest[0] % 10
    return "pass" if bucket < 4 else "fail" if bucket < 7 else "unsure"


class StandInClient:
    model_tag = MODEL_TAG

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        force_tool: str | None = None,
    ) -> Reply:
        request = json.loads(messages[0].text)
        checks: list[dict[str, Any]] = request["checks"]
        digest = hashlib.sha256(messages[0].text.encode()).digest()
        tool_ids = [r.tool_use_id for m in messages for r in m.tool_results if not r.is_error]
        tool_names = {t.name for t in tools}
        if (
            not tool_ids
            and len(messages) == 1
            and {"cardholder_history", "policy_lookup"} <= tool_names
        ):
            return Reply(
                tool_uses=(
                    ToolUse("stand_in_history", "cardholder_history", {"limit": 5}),
                    ToolUse("stand_in_policy", "policy_lookup", {"rule_id": checks[0]["rule_id"]}),
                )
            )
        outcome = _outcome(digest)
        odd_one = digest[1] % len(checks)
        amount = request["transaction_view"]["transaction"]["amount"]
        verdicts = []
        for i, check in enumerate(checks):
            result = outcome if i == odd_one else "pass"
            evidence: list[dict[str, Any]] = []
            if result != "pass":
                evidence.append(
                    {
                        "kind": "field",
                        "ref": "transaction.amount",
                        "value": amount,
                        "note": "stand-in",
                    }
                )
                if tool_ids:
                    evidence.append({"kind": "tool_result", "ref": tool_ids[0]})
            if result == "fail":
                evidence.append({"kind": "policy", "ref": check["rule_id"]})
            verdicts.append(
                {
                    "check_id": check["check_id"],
                    "result": result,
                    "confidence": 0.9,
                    "evidence": evidence,
                }
            )
        return Reply(tool_uses=(ToolUse("stand_in_submit", SUBMIT, {"verdicts": verdicts}),))
