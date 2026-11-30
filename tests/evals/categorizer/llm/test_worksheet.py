from datetime import date
from pathlib import Path

import pandas as pd

from flag_it.evals.categorizer.llm.prompt import LlmAnswer
from flag_it.evals.categorizer.llm.worksheet import compare, match_rows, parse_marked, render_report

SAMPLE = Path(__file__).with_name("worksheet_sample.md")


def _marks(rules):
    return parse_marked(SAMPLE.read_text(), rules)


def test_parse_marks(rules):
    m = _marks(rules).set_index(["card", "n"])
    assert len(m) == 7
    assert m.loc[("office_general_supplies", 1), "mark_category"] == "lab_research_medical_supplies"
    assert m.loc[("office_general_supplies", 2), "mark_category"] == "office_general_supplies"
    assert m.loc[("office_general_supplies", 3), "mark_status"] == "unsure"
    assert m.loc[("office_general_supplies", 4), "mark_status"] == "invalid"
    assert m.loc[("restricted_items", 1), "mark_category"] == "restricted_items"
    assert m.loc[("restricted_items", 2), "mark_status"] == "multiple"
    assert m.loc[("restricted_items", 3), "mark_status"] == "blank"
    assert m.loc[("office_general_supplies", 1), "item"] == "T-UHP ZERO GRADE AIR NMB / K-BREATHI"
    assert m.loc[("office_general_supplies", 1), "amount"] == 84.0


def _rows():
    base = {"split": "train", "transaction_date": date(2024, 1, 1)}
    return pd.DataFrame(
        [
            {
                **base,
                "row_key": "f:9",
                "MERCHANT": "IN  STILLWATER STEEL & SU",
                "MCC_DESCRIPTION": "MISCELLANEOUS AND RETAIL STORES",
                "ITEM_DESCR": "T-UHP ZERO GRADE AIR NMB|K-BREATHI",
                "AMOUNT": 84.0,
            },
            {
                **base,
                "row_key": "f:2",
                "MERCHANT": "IN STILLWATER STEEL & SU",
                "MCC_DESCRIPTION": "MISCELLANEOUS AND RETAIL STORES",
                "ITEM_DESCR": "T-UHP ZERO GRADE AIR NMB|K-BREATHI",
                "AMOUNT": 84.0,
            },
            {
                **base,
                "row_key": None,
                "MERCHANT": "STAPLES 001",
                "MCC_DESCRIPTION": "STATIONARY OFFICE",
                "ITEM_DESCR": "POSTERS ONLINE EA",
                "AMOUNT": 73.5,
            },
            {
                **base,
                "row_key": "f:5",
                "MERCHANT": "STAPLES 001",
                "MCC_DESCRIPTION": "STATIONARY OFFICE",
                "ITEM_DESCR": "POSTERS ONLINE EA",
                "AMOUNT": 73.5,
                "split": "dev",
            },
        ]
    )


def test_match_picks_smallest_keyed_train_row(rules):
    m = match_rows(_marks(rules), _rows()).set_index(["card", "n"])
    assert m.loc[("office_general_supplies", 1), "row_key"] == "f:2"
    assert m.loc[("office_general_supplies", 1), "duplicates"] == 2
    # the only keyed Staples row is in dev, so it is never used
    assert pd.isna(m.loc[("office_general_supplies", 2), "row_key"])
    assert m.loc[("office_general_supplies", 2), "duplicates"] == 1
    assert m.loc[("restricted_items", 3), "duplicates"] == 0


def _answers():
    return {
        "f:2": LlmAnswer(
            category="lab_research_medical_supplies",
            confidence="sure",
            misfit=False,
            reason="gas, ruling 10",
        ),
    }


def test_compare_and_report(rules):
    marks = match_rows(_marks(rules), _rows())
    marks.loc[marks["n"].eq(4) & marks["card"].eq("office_general_supplies"), "row_key"] = "f:7"
    answers = {
        **_answers(),
        "f:7": LlmAnswer(
            category="services_shipping_fees",
            confidence="best_guess",
            misfit=False,
            reason="print job, ruling 9",
        ),
    }
    frame = compare(marks, answers)
    gas = frame.set_index(["card", "n"]).loc[("office_general_supplies", 1)]
    assert bool(gas["agree"]) and gas["ruling"] == "ruling 10"
    report = render_report(
        frame, model="m", prompt_version="p1", codebook_version="v1.0", errors={}
    )
    assert "Agreement" in report and "1 of 1" in report
    assert "office_supplies" in report  # invalid marks are listed
    assert "| office_general_supplies |" in report
