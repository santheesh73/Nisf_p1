import json
import sys
import types

import httpx
import pytest

from app.core.config import get_settings
from app.providers.llm import get_llm_provider
from app.providers.llm.chat_base import ChatLLMProvider
from app.providers.llm.http_providers import GeminiProvider, HuggingFaceProvider, OpenAIProvider
from app.providers.llm.local_provider import LocalLLMProvider
from app.services.critic import CriticService
from app.services.critic.directive_builder import DirectiveBuilder
from app.services.scoring import ScoringService
from app.tests.helpers import ScriptedProvider

SCORES = {"clarity": 40.0, "engagement": 90.0, "readability": 55.0, "attention_coefficient": 60.0}
GOOD_CRITIC = json.dumps(
    {
        "directives": [
            {
                "target_dimension": "readability",
                "issue": "Long sentences.",
                "rewrite_instruction": "Split it.",
                "priority": 2,
                "risk_level": "HIGH",
            },
            {
                "target_dimension": "Clarity",
                "issue": "Vague offer.",
                "rewrite_instruction": "Name the product.",
                "priority": 1,
            },
            {"target_dimension": "clarity", "issue": "dup", "rewrite_instruction": "dup", "priority": 3},
            {"target_dimension": "bogus", "issue": "x", "rewrite_instruction": "y", "priority": 4},
        ]
    }
)


# ---- critic ---------------------------------------------------------------------------------


def test_llm_critic_returns_prioritised_validated_directives():
    provider = ScriptedProvider([GOOD_CRITIC])
    directives = provider.generate_critic_feedback("Some copy", SCORES, {"clarity": "vague"})
    assert [d.target_dimension for d in directives] == ["clarity", "readability"]  # sorted, deduped, valid only
    assert [d.priority for d in directives] == [1, 2] and all(d.source == "llm" for d in directives)
    assert directives[1].risk_level == "high"
    call = provider.calls[0]
    assert call["json_mode"] is True and call["temperature"] == 0.0
    assert "vague" in call["messages"][1]["content"]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "no json",
        '{"directives": []}',
        '{"directives": [{"target_dimension": "zzz", "issue": "i", "rewrite_instruction": "r", "priority": 1}]}',
        "{oops",
    ],
)
def test_llm_critic_rejects_invalid_output(bad):
    with pytest.raises(ValueError):
        ScriptedProvider([bad]).generate_critic_feedback("c", SCORES)


def test_critic_service_uses_configured_llm_when_available(monkeypatch):
    from app.services.critic import critic_service

    monkeypatch.setattr(critic_service, "get_llm_provider", lambda: ScriptedProvider([GOOD_CRITIC]))
    score = ScoringService(use_judge=False).score_text("Start building faster workflows with TeamFlow today.")
    directives = CriticService().critique("Start building faster workflows with TeamFlow today.", score)
    assert directives and all(d.source == "llm" for d in directives)


def test_critic_service_falls_back_to_rules_when_llm_fails(monkeypatch):
    from app.services.critic import critic_service

    monkeypatch.setattr(critic_service, "get_llm_provider", lambda: ScriptedProvider(["garbage"]))
    score = ScoringService(use_judge=False).score_text("Buy now.")
    directives = CriticService().critique("Buy now.", score)
    assert directives and all(d.source == "heuristic" for d in directives)
    assert len(directives) <= 3


def test_critic_service_with_local_provider_gives_directives():
    score = ScoringService(use_judge=False).score_text("Buy now.")
    assert CriticService().critique("Buy now.", score)


def test_directive_builder_fallback_orders_weakest_first():
    directives = DirectiveBuilder().build(
        {"clarity": 30.0, "engagement": 90.0, "safety": 100.0, "attention_coefficient": 70.0}
    )
    assert directives[0].target_dimension == "clarity" and directives[0].risk_level == "high"
    assert all(d.target_dimension != "attention_coefficient" for d in directives)


def test_local_critic_defaults():
    provider = LocalLLMProvider()
    assert provider.generate_critic_feedback("x", {"attention_coefficient": 50.0})[0].target_dimension == "engagement"
    assert provider.supports_json_completion is False and provider.complete_json("s", "u") is None


# ---- generation through ChatLLMProvider --------------------------------------------------------


def test_chat_provider_returns_fewer_variants_rather_than_adding_templates():
    replies = ['["Save time with TeamFlow today.", "Plan sprints in minutes with TeamFlow."]', "[]"]
    provider = ScriptedProvider(replies)
    variants = provider.generate_variants("TeamFlow planning tool", "ad", "clear", "web", 3, ["TeamFlow"])
    assert variants == ["Save time with TeamFlow today.", "Plan sprints in minutes with TeamFlow."]
    assert len(provider.calls) == 2 and provider.last_provider_name == "scripted"


def test_chat_provider_falls_back_to_local_on_errors_when_allowed():
    provider = ScriptedProvider([RuntimeError("boom")] * 4)
    variants = provider.generate_variants("TeamFlow planning tool", "ad", "clear", "web", 3)
    assert len(variants) == 3 and provider.last_provider_name == "local"


def test_chat_provider_raises_when_fallback_disabled(settings_override):
    settings_override(allow_llm_fallback=False)
    provider = ScriptedProvider([RuntimeError("boom")] * 4)
    with pytest.raises(RuntimeError, match="fallback is disabled"):
        provider.generate_variants("TeamFlow planning tool", "ad", "clear", "web", 3)


def test_chat_provider_retries_transient_errors(settings_override):
    settings_override(llm_max_retries=1)
    provider = ScriptedProvider(
        [TimeoutError("slow"), '["One good line for you.", "Another good line for you.", "A third good line for you."]']
    )
    assert len(provider.generate_variants("tool", "ad", "clear", "web", 3)) == 3
    assert len(provider.calls) == 2


def test_chat_provider_parses_line_lists():
    parsed = ChatLLMProvider._parse_numbered_or_line_list("1. First line here.\n2) Second line here.\n- Third line.")
    assert parsed == ["First line here.", "Second line here.", "Third line."]
    assert ChatLLMProvider._parse_numbered_or_line_list("One sentence. Two sentences.") == [
        "One sentence.",
        "Two sentences.",
    ]
    assert ChatLLMProvider._parse_json_array("noise ['a', 'b'] tail") == ["a", "b"]
    assert ChatLLMProvider._parse_json_array("nothing") == []


def test_complete_json_uses_json_mode():
    provider = ScriptedProvider(['{"a": 1}'])
    assert provider.complete_json("sys", "user") == '{"a": 1}'
    assert provider.calls[0]["json_mode"] is True


# ---- HTTP providers (mock transport, no network) -------------------------------------------------


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_openai_provider_request_shape_and_parsing():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"], seen["body"] = (
            str(request.url),
            request.headers["authorization"],
            json.loads(request.content),
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    provider = OpenAIProvider("sk-test", "gpt-test", client=_client(handler))
    assert provider.complete_json("system", "user") == '{"ok": true}'
    assert seen["url"] == "https://api.openai.com/v1/chat/completions" and seen["auth"] == "Bearer sk-test"
    assert seen["body"]["model"] == "gpt-test" and seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["temperature"] == 0.0


def test_huggingface_provider_uses_router_endpoint():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "[]"}}]})

    HuggingFaceProvider("hf-test", "org/model", client=_client(handler)).complete_json("s", "u")
    assert seen["url"] == "https://router.huggingface.co/v1/chat/completions"


def test_gemini_provider_maps_system_prompt_and_json_mime():
    seen = {}

    def handler(request):
        seen["key"], seen["body"], seen["url"] = (
            request.headers["x-goog-api-key"],
            json.loads(request.content),
            str(request.url),
        )
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"x":'}, {"text": " 1}"}]}}]})

    provider = GeminiProvider("g-key", "gemini-test", client=_client(handler))
    assert provider.complete_json("SYS", "USER") == '{"x": 1}'
    assert seen["key"] == "g-key" and "key=" not in seen["url"]  # secret travels in a header, not the URL
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_http_provider_errors_propagate_for_judge_fallback():
    provider = OpenAIProvider("k", "m", client=_client(lambda request: httpx.Response(500)))
    with pytest.raises(httpx.HTTPStatusError):
        provider.complete_json("s", "u")


# ---- selection / groq -----------------------------------------------------------------------


@pytest.fixture
def fake_groq(monkeypatch):
    module = types.ModuleType("groq")
    calls = []

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            content = (
                '{"ok": true}' if "response_format" in kwargs else '["A fine line about tools.", "Another fine line."]'
            )
            return types.SimpleNamespace(
                choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))]
            )

    class Groq:
        def __init__(self, api_key, timeout=None):
            self.chat = types.SimpleNamespace(completions=Completions())
            self.timeout = timeout

    module.Groq = Groq
    monkeypatch.setitem(sys.modules, "groq", module)
    return calls


def test_groq_provider_supports_json_completion_and_timeouts(monkeypatch, fake_groq, settings_override):
    settings = settings_override(llm_provider="groq", groq_api_key="k", llm_call_timeout_seconds=7.0)
    provider = get_llm_provider()
    assert provider.name == "groq" and provider.client.timeout == 7.0 and settings.groq_api_key == "k"
    assert provider.supports_json_completion
    assert provider.complete_json("s", "u") == '{"ok": true}'
    assert fake_groq[-1]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    ("name", "key_attr", "cls"),
    [
        ("openai", "openai_api_key", OpenAIProvider),
        ("gemini", "gemini_api_key", GeminiProvider),
        ("huggingface", "huggingface_api_key", HuggingFaceProvider),
    ],
)
def test_provider_selection_builds_real_http_providers(settings_override, name, key_attr, cls):
    settings_override(llm_provider=name, **{key_attr: "secret"})
    assert isinstance(get_llm_provider(), cls)


def test_missing_key_falls_back_or_raises(settings_override):
    settings_override(llm_provider="openai", openai_api_key=None, allow_llm_fallback=True)
    assert isinstance(get_llm_provider(), LocalLLMProvider)
    settings_override(allow_llm_fallback=False)
    with pytest.raises(RuntimeError):
        get_llm_provider()
    settings_override(llm_provider="mystery")
    assert isinstance(get_llm_provider(), LocalLLMProvider)


def test_settings_cache_is_cleared_between_tests():
    assert get_settings().llm_provider == "local"


def test_reasoning_models_get_token_headroom(monkeypatch, fake_groq, settings_override):
    settings_override(llm_provider="groq", groq_api_key="k", groq_model="openai/gpt-oss-120b")
    get_llm_provider().complete_json("s", "u", max_tokens=250)
    assert fake_groq[-1]["reasoning_effort"] == "low" and fake_groq[-1]["max_tokens"] == 250 + 1024
    settings_override(groq_model="some/plain-model")
    get_llm_provider().complete_json("s", "u", max_tokens=250)
    assert "reasoning_effort" not in fake_groq[-1] and fake_groq[-1]["max_tokens"] == 250


def test_token_usage_is_read_from_the_api_response():
    from app.core.llm_usage import track_usage

    openai = OpenAIProvider(
        "k",
        "m",
        client=_client(
            lambda r: httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "{}"}}],
                    "usage": {"prompt_tokens": 11, "completion_tokens": 7},
                },
            )
        ),
    )
    gemini = GeminiProvider(
        "k",
        "m",
        client=_client(
            lambda r: httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
                    "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3, "thoughtsTokenCount": 40},
                },
            )
        ),
    )
    with track_usage() as usage:
        openai.complete_json("s", "u")
        gemini.complete_json("s", "u")
    assert [(c.prompt_tokens, c.completion_tokens) for c in usage.calls] == [(11, 7), (5, 43)]  # thinking is billed too
