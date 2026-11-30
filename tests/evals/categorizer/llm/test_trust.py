from datetime import datetime, timezone

import pandas as pd
import pytest

from flag_it.evals.categorizer.labels import Label
from flag_it.evals.categorizer.llm.store import LlmLabel
from flag_it.evals.categorizer.llm.trust import LlmPredictor, render_trust, trust_bar
from flag_it.evals.categorizer.score import scored_frame

T = datetime(2026, 12, 1, tzinfo=timezone.utc)
SCORES = {"sure": 0.9, "best_guess": 0.6, "cant_tell": 0.3}


def _llm(key, category, confidence="sure"):
    return LlmLabel(
        row_key=key,
        purpose="eval",
        model="m",
        prompt_version="p1",
        codebook_version="v1.0",
        category=category,
        confidence=confidence,
        misfit=False,
        labeled_at=T,
        input_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
        output_tokens=0,
    )


def _human(key, category, confidence="sure", label_pass="first"):
    return Label(
        row_key=key,
        set_name="pilot",
        label_pass=label_pass,
        category=category,
        confidence=confidence,
        misfit=False,
        note="",
        labeler="JC",
        labeled_at=T,
        seconds=None,
        codebook_version="v1.0",
    )


def test_predictor_maps_confidence_and_refuses_missing_rows():
    p = LlmPredictor("m-p1-v1.0", {"a": _llm("a", "lodging", "best_guess")}, SCORES)
    out = p.predict(pd.DataFrame({"row_key": ["a"]}))
    assert out.loc["a", "category"] == "lodging" and out.loc["a", "confidence"] == 0.6
    with pytest.raises(KeyError):
        p.predict(pd.DataFrame({"row_key": ["a", "b"]}))


def _setup():
    keys = [f"k{i}" for i in range(10)]
    truth = ["lodging"] * 6 + ["office_general_supplies"] * 4
    human = [_human(k, c) for k, c in zip(keys, truth)]
    human[9] = _human("k9", "office_general_supplies", "cant_tell")
    human += [_human(k, c, label_pass="relabel") for k, c in zip(keys[:5], truth[:5])]
    llm = {k: _llm(k, c) for k, c in zip(keys, truth)}
    llm["k8"] = _llm("k8", "equipment_tools")  # one real disagreement
    llm["k9"] = _llm("k9", "office_general_supplies", "best_guess")
    samples = pd.DataFrame(
        {
            "row_key": keys,
            "split": "dev",
            "group": "g",
            "seen": True,
            "informative": True,
            "is_extra": False,
            "set_name": "pilot",
        }
    )
    rows = pd.DataFrame({"row_key": keys, "split": "dev", "group": "g"})
    pred = LlmPredictor("m-p1-v1.0", llm, SCORES).predict(rows)
    return scored_frame(human, samples, rows, pred), human, llm


def test_trust_bar():
    frame, human, llm = _setup()
    t = trust_bar(frame, human, llm, margin=0.05)
    assert t["agreement"] == pytest.approx(8 / 9)
    assert t["self_agreement"] == 1.0 and t["bar"] == pytest.approx(0.95)
    assert t["passes"] is False
    assert t["cant_tell_rows"] == 1 and t["cant_tell_not_sure"] == 1.0
    assert t["confusion"] == [("office_general_supplies", "equipment_tools", 1)]


def test_render_trust_has_verdict():
    frame, human, llm = _setup()
    text = render_trust("m-p1-v1.0", ["pilot"], trust_bar(frame, human, llm, margin=0.05))
    assert "Does not pass" in text and "office_general_supplies" in text
