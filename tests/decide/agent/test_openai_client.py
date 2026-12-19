"""The OpenAI-compatible adapter, tested with a stub in place of the SDK client: no network."""

import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from flag_it.decide.agent.anthropic_client import AnthropicClient
from flag_it.decide.agent.clients import default_client
from flag_it.decide.agent.llm import LlmUnavailable, Message, ToolResult, ToolSpec, ToolUse
from flag_it.decide.agent.openai_client import OpenAICompatibleClient

SPEC = ToolSpec("cardholder_history", "Past transactions.", {"type": "object", "properties": {}})


def stub(response=None, error=None):
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        if error:
            raise error
        return response

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), seen


def call(id, name, arguments):
    return SimpleNamespace(id=id, function=SimpleNamespace(name=name, arguments=arguments))


def response(content=None, tool_calls=None, finish_reason="stop"):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=finish_reason)])


def test_a_reply_with_text_and_tool_calls_is_translated():
    sdk, seen = stub(
        response("Looking.", [call("c1", "cardholder_history", '{"limit": 5}')], "tool_calls")
    )
    client = OpenAICompatibleClient("gpt-oss-20b", client=sdk, max_tokens=100)
    got = client.complete(system="S", messages=[Message("user", "hi")], tools=[SPEC])
    assert got.text == "Looking."
    assert got.tool_uses == (ToolUse("c1", "cardholder_history", {"limit": 5}),)
    assert seen["model"] == "gpt-oss-20b" and seen["max_tokens"] == 100
    assert seen["messages"] == [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "hi"},
    ]
    assert seen["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "cardholder_history",
                "description": "Past transactions.",
                "parameters": SPEC.parameters,
                "strict": True,
            },
        }
    ]
    assert seen["tool_choice"] == "auto"


def test_tool_calls_and_results_go_back_in_the_providers_shape():
    sdk, seen = stub(response("done"))
    history = [
        Message("user", "check this"),
        Message("assistant", "", (ToolUse("c1", "cardholder_history", {"limit": 5}),)),
        Message(
            "user",
            "Answer now.",
            tool_results=(ToolResult("c1", "[]"), ToolResult("c2", "limit reached", True)),
        ),
    ]
    OpenAICompatibleClient("m", client=sdk).complete(system="", messages=history, tools=[SPEC])
    assert seen["messages"] == [
        {"role": "user", "content": "check this"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "cardholder_history", "arguments": '{"limit": 5}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "[]"},
        {"role": "tool", "tool_call_id": "c2", "content": "error: limit reached"},
        {"role": "user", "content": "Answer now."},
    ]


def test_a_forced_tool_is_sent_as_a_named_tool_choice():
    sdk, seen = stub(response(tool_calls=[call("c1", "submit_verdicts", '{"verdicts": []}')]))
    client = OpenAICompatibleClient("m", client=sdk)
    got = client.complete(
        system="S", messages=[Message("user", "hi")], tools=[SPEC], force_tool="submit_verdicts"
    )
    assert seen["tool_choice"] == {"type": "function", "function": {"name": "submit_verdicts"}}
    assert got.tool_uses[0].arguments == {"verdicts": []}


def test_no_tools_sends_no_tool_choice():
    sdk, seen = stub(response("ok"))
    OpenAICompatibleClient("m", client=sdk).complete(
        system="S", messages=[Message("user", "hi")], tools=[]
    )
    assert "tools" not in seen and "tool_choice" not in seen


@pytest.mark.parametrize("raw", ['{"verdicts": [', "[1, 2]", None])
def test_arguments_that_are_not_a_json_object_become_empty(raw):
    sdk, _ = stub(response(tool_calls=[call("c1", "submit_verdicts", raw)]))
    got = OpenAICompatibleClient("m", client=sdk).complete(
        system="", messages=[Message("user", "hi")], tools=[SPEC]
    )
    assert got.tool_uses == (ToolUse("c1", "submit_verdicts", {}),)


def test_a_cut_off_reply_is_logged(caplog):
    sdk, _ = stub(response("partial", finish_reason="length"))
    OpenAICompatibleClient("m", client=sdk).complete(
        system="", messages=[Message("user", "hi")], tools=[]
    )
    assert "max_tokens" in caplog.text


REQUEST = httpx.Request("POST", "http://spark/v1/chat/completions")


def _status_error(cls, code):
    return cls("boom", response=httpx.Response(code, request=REQUEST), body=None)


@pytest.mark.parametrize(
    "error",
    [
        openai.APIConnectionError(request=REQUEST),
        openai.APITimeoutError(request=REQUEST),
        _status_error(openai.RateLimitError, 429),
        _status_error(openai.InternalServerError, 503),
    ],
)
def test_transient_errors_become_llm_unavailable(error):
    sdk, _ = stub(error=error)
    with pytest.raises(LlmUnavailable):
        OpenAICompatibleClient("m", client=sdk).complete(
            system="", messages=[Message("user", "hi")], tools=[]
        )


@pytest.mark.parametrize(
    "error",
    [
        _status_error(openai.AuthenticationError, 401),
        _status_error(openai.NotFoundError, 404),
        _status_error(openai.BadRequestError, 400),
    ],
)
def test_permanent_errors_propagate(error):
    sdk, _ = stub(error=error)
    with pytest.raises(openai.APIStatusError):
        OpenAICompatibleClient("m", client=sdk).complete(
            system="", messages=[Message("user", "hi")], tools=[]
        )


@pytest.fixture
def judge_env(monkeypatch):
    for name in (
        "FLAG_IT_JUDGE_MODEL",
        "FLAG_IT_JUDGE_BASE_URL",
        "FLAG_IT_JUDGE_API_KEY",
        "FLAG_IT_JUDGE_API_KEY_FILE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    return monkeypatch


def test_a_base_url_picks_the_openai_compatible_client_with_the_key_from_a_file(
    judge_env, tmp_path
):
    key = tmp_path / "judge-key"
    key.write_text("sekret\n")
    judge_env.setenv("FLAG_IT_JUDGE_BASE_URL", "http://localhost:8100/v1")
    judge_env.setenv("FLAG_IT_JUDGE_MODEL", "gpt-oss-20b")
    judge_env.setenv("FLAG_IT_JUDGE_API_KEY_FILE", str(key))
    client = default_client()
    assert isinstance(client, OpenAICompatibleClient) and client.model_tag == "gpt-oss-20b"
    assert client._client.api_key == "sekret"
    assert str(client._client.base_url).rstrip("/") == "http://localhost:8100/v1"


def test_a_base_url_without_a_model_is_refused(judge_env):
    judge_env.setenv("FLAG_IT_JUDGE_BASE_URL", "http://localhost:8100/v1")
    with pytest.raises(ValueError, match="FLAG_IT_JUDGE_MODEL"):
        default_client()


def test_without_a_base_url_it_is_the_anthropic_client(judge_env):
    assert isinstance(default_client(), AnthropicClient)


def test_arguments_go_out_as_json_text():
    sdk, seen = stub(response("ok"))
    history = [
        Message("user", "x"),
        Message("assistant", "", (ToolUse("c1", "policy_lookup", {"rule_id": "OSU-GEN-04"}),)),
        Message("user", tool_results=(ToolResult("c1", "text"),)),
    ]
    OpenAICompatibleClient("m", client=sdk).complete(system="", messages=history, tools=[SPEC])
    sent = seen["messages"][1]["tool_calls"][0]["function"]["arguments"]
    assert json.loads(sent) == {"rule_id": "OSU-GEN-04"}
