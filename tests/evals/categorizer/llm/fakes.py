"""Fake Anthropic clients: no network, no spend."""

import json
from types import SimpleNamespace


def message(answer=None, *, stop_reason="end_turn", text=None):
    body = text if text is not None else json.dumps(answer)
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=body),
        ],
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=300,
            output_tokens=120,
            cache_read_input_tokens=7000,
            cache_creation_input_tokens=0,
        ),
    )


def answer(category="lodging", confidence="sure", misfit=False, reason="hotel room"):
    return {"category": category, "confidence": confidence, "misfit": misfit, "reason": reason}


class FakeMessages:
    def __init__(self, reply):
        self.reply = reply  # a function: params -> message
        self.calls = []
        self.batches = FakeBatches(self)

    def create(self, **params):
        self.calls.append(params)
        return self.reply(params)


class FakeBatches:
    def __init__(self, messages, results_override=None, polls_before_end=1):
        self.messages = messages
        self.created = []
        self.polls_before_end = polls_before_end
        self.results_override = results_override or {}

    def create(self, requests):
        self.created.append(list(requests))
        return SimpleNamespace(id=f"batch_{len(self.created)}", processing_status="in_progress")

    def retrieve(self, batch_id):
        self.polls_before_end -= 1
        status = "ended" if self.polls_before_end <= 0 else "in_progress"
        return SimpleNamespace(
            id=batch_id,
            processing_status=status,
            request_counts=SimpleNamespace(processing=0, succeeded=0, errored=0),
        )

    def results(self, batch_id):
        requests = self.created[int(batch_id.split("_")[1]) - 1]
        for r in reversed(requests):  # any order, as the real API
            cid = r["custom_id"]
            if cid in self.results_override:
                yield SimpleNamespace(custom_id=cid, result=self.results_override[cid])
            else:
                msg = self.messages.reply(r["params"])
                yield SimpleNamespace(
                    custom_id=cid, result=SimpleNamespace(type="succeeded", message=msg)
                )


class FakeClient:
    def __init__(self, reply=lambda params: message(answer())):
        self.messages = FakeMessages(reply)
