import hashlib
from collections import Counter

from flag_it.contracts.enums import Route
from flag_it.db import examples as db_ex
from flag_it.db import records
from flag_it.decide.agent import stand_in
from flag_it.decide.agent.anthropic_client import AnthropicClient
from flag_it.decide.agent.clients import default_client
from flag_it.decide.agent.handler import handle_investigate
from flag_it.decide.agent.llm import Message, ToolResult
from flag_it.decide.agent.prompt import build_user_message
from flag_it.decide.agent.stand_in import StandInClient
from tests.decide.agent.test_handler import BOTH, RULES, job, waiting_run


def test_every_outcome_is_reachable():
    counts = Counter(
        stand_in._outcome(hashlib.sha256(str(i).encode()).digest()) for i in range(1000)
    )
    assert set(counts) == {"pass", "fail", "unsure"}


def test_it_looks_things_up_then_answers_with_citations_that_resolve(conn):
    run = waiting_run(conn)
    client = StandInClient()
    decided = handle_investigate(conn, client, RULES, job(run))
    reasons = decided.escalation_reasons
    assert not any(r in ("citation_unresolved", "invalid_output", "agent_failed") for r in reasons)
    if decided.route is Route.HUMAN_REVIEW:
        assert len(reasons) == 1 and reasons[0].startswith("unsure:")
    else:
        assert decided.route in (Route.AGENT_APPROVE, Route.AGENT_FLAG) and reasons == ()
    assert [v.check_id for v in records.load_agent_verdicts(conn, run.decision_id)] == list(BOTH)


def test_the_same_transaction_gets_the_same_answer():
    message = build_user_message(db_ex.snapshot(), RULES, BOTH, [])
    asked = [
        Message("user", message),
        Message("assistant"),
        Message("user", tool_results=(ToolResult("t1", "[]"),)),
    ]
    first = StandInClient().complete(system="", messages=asked, tools=[])
    again = StandInClient().complete(system="", messages=asked, tools=[])
    assert first == again and first.tool_uses[0].name == "submit_verdicts"


def test_the_setting_picks_the_stand_in(monkeypatch):
    monkeypatch.setenv("FLAG_IT_JUDGE_MODEL", "stand-in")
    assert isinstance(default_client(), StandInClient)
    monkeypatch.setenv("FLAG_IT_JUDGE_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert isinstance(default_client(), AnthropicClient)
