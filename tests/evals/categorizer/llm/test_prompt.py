from datetime import date
from types import SimpleNamespace

from flag_it.evals.categorizer.llm.prompt import (
    PROMPT_VERSION,
    LlmAnswer,
    answer_schema,
    render_row,
    system_blocks,
)


def _row():
    return SimpleNamespace(
        MERCHANT="IN STILLWATER STEEL & SU",
        MCC_DESCRIPTION="MISCELLANEOUS AND RETAIL STORES",
        ITEM_DESCR="T-UHP ZERO GRADE AIR NMB|K-BREATHING AIR NMB",
        AMOUNT=84.0,
        transaction_date=date(2024, 3, 5),
    )


def test_schema_lists_every_category_and_forbids_extras(rules):
    schema = answer_schema(rules)
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]["category"]["enum"]) == set(rules.categories)
    assert len(rules.categories) == 16
    assert schema["properties"]["confidence"]["enum"] == ["sure", "best_guess", "cant_tell"]
    assert set(schema["required"]) == {"category", "confidence", "misfit", "reason"}


def test_render_row_matches_label_studio_text_and_lists_history():
    history = [
        {"date": "2024-03-01", "merchant": "FISHER", "mcc": "LAB", "item": "VIALS", "amount": 12.5},
        {"date": "2024-02-01", "merchant": "AMAZON", "mcc": "BOOK", "item": "PENS", "amount": 3.0},
    ]
    text = render_row(_row(), history)
    assert "Merchant: IN STILLWATER STEEL & SU\nMCC: MISCELLANEOUS AND RETAIL STORES" in text
    assert "Amount: $84.00\nDate: 2024-03-05" in text
    assert "| 2024-03-01 | FISHER | LAB | VIALS | $12.50 |" in text
    assert "| 2024-02-01 | AMAZON | BOOK | PENS | $3.00 |" in text


def test_render_row_says_when_there_is_no_history():
    assert "No earlier purchases." in render_row(_row(), [])


def test_render_row_keeps_pipes_out_of_table_cells():
    history = [{"date": "d", "merchant": "M", "mcc": "C", "item": "A|B", "amount": 1.0}]
    assert "| A / B |" in render_row(_row(), history)


def test_system_caches_the_codebook_last():
    blocks = system_blocks("# Codebook\n**Version:** v1.0.")
    assert blocks[-1]["text"].startswith("# Codebook")
    assert blocks[-1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert all("cache_control" not in b for b in blocks[:-1])


def test_answer_model_validates():
    a = LlmAnswer.model_validate(
        {"category": "lodging", "confidence": "sure", "misfit": False, "reason": "hotel"}
    )
    assert a.category == "lodging" and PROMPT_VERSION
