"""Which llm checks the agent is given (llm_checks_to_judge), on the real rules."""

from types import MappingProxyType

import pytest

from flag_it.contracts.enums import CheckMethod
from flag_it.contracts.rules import load_rules
from flag_it.decide.checks.deployment import Deployment
from flag_it.decide.checks.engine import RuleCheckOutcome, llm_checks_to_judge

RULES = load_rules()
TODAY = Deployment(frozenset({"transaction", "receipt"}))
MEALS = "meals_refreshments"


def outcome(gates=None, skipped=()):
    return RuleCheckOutcome(flags=(), gates=MappingProxyType(gates or {}), skipped=tuple(skipped))


def judged(deployment=TODAY, category=MEALS, **kwargs):
    return llm_checks_to_judge(RULES, category, deployment, outcome(**kwargs))


def test_checks_needing_an_input_the_deployment_lacks_are_left_out():
    ids = judged()
    for check_id in ("OSU-GEN-05b", "OSU-GEN-09a", "OSU-RST-05b", "OSU-RST-10b", "OSU-TRV-14a"):
        assert check_id not in ids
    assert ids == [
        "OSU-GEN-02b",
        "OSU-GEN-06a",
        "OSU-GEN-10a",
        "OSU-PRH-09a",
        "OSU-PRH-10b",
        "OSU-PRH-13a",
        "OSU-PRH-18a",
        "OSU-PRH-21a",
    ]


def test_a_check_needing_a_receipt_is_kept_because_the_deployment_has_receipts():
    assert "OSU-GEN-10a" in judged()


def test_adding_an_input_switches_its_checks_back_on():
    works = Deployment(TODAY.inputs | {"records:works"})
    ids = judged(works, skipped=["OSU-RST-10a"])  # RST-10a also needs a sales tax permits table
    assert {"OSU-GEN-05b", "OSU-GEN-09a"} <= set(ids)
    assert "OSU-RST-10b" not in ids  # its gate is still skipped


@pytest.mark.parametrize(
    ("found", "sent"),
    [(True, True), (None, True), (False, False)],
    ids=["gate found it", "gate could not tell", "gate found nothing"],
)
def test_a_gated_check_is_sent_only_when_its_gate_did_not_find_nothing(found, sent):
    assert ("OSU-SPL-01c" in judged(gates={"OSU-SPL-01a": found})) is sent


def test_a_gated_check_whose_gate_did_not_run_is_left_out():
    assert "OSU-SPL-01c" not in judged()


def test_a_gated_check_is_sent_when_any_of_its_gates_found_it():
    assert "OSU-SPL-01c" in judged(gates={"OSU-SPL-01a": False, "OSU-SPL-01b": True})


def test_with_every_input_deployed_every_applicable_ungated_check_is_sent():
    inputs = {i for _, c in RULES.checks_for(MEALS, CheckMethod.LLM) for i in c.requires}
    ids = judged(Deployment(frozenset(inputs) | {"transaction"}))
    ungated = [c.id for _, c in RULES.checks_for(MEALS, CheckMethod.LLM) if c.when is None]
    assert [i for i in ids if i in ungated] == ungated
