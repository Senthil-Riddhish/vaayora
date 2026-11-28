"""AI gateway pieces: config rules, client errors, circuit breaker, quota, privacy, routing.
Providers are mocked with respx; no live calls."""

import json
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
import respx

from app.llm import config as llm_config
from app.llm.circuit import CircuitBreaker
from app.llm.client import LlmBadOutput, LlmRateLimited, LlmUnavailable, chat
from app.llm.gateway import CallBudget, Gateway
from app.llm.privacy import Anonymiser, age_band, conditions_in_words, scrub_text
from app.llm.quota import QuotaTracker

GROQ = "https://api.groq.com/openai/v1/chat/completions"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
KEYS = {"groq_api_key": "gsk_test", "gemini_api_key": "gem_test", "openrouter_api_key": "or_test"}


def ok(text: str = "fine", tokens: int = 42) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": text}}], "usage": {"total_tokens": tokens}},
    )


# ---------- config ----------


def test_shipped_config_is_valid_and_health_goes_to_groq_only() -> None:
    config = llm_config.load()
    assert config.roles["health_answer"] == ["groq-answer"]
    for name in config.roles["health_answer"]:
        assert config.provider_of(name).health_allowed
    assert not config.providers["gemini"].health_allowed
    assert not config.providers["openrouter"].health_allowed


def _yaml(**overrides: Any) -> str:
    raw = {
        "providers": {
            "groq": {
                "base_url": "https://api.groq.com/openai/v1",
                "key_setting": "groq_api_key",
                "health_allowed": True,
                "day_resets_in": "UTC",
            },
            "gemini": {
                "base_url": "https://g.example/v1",
                "key_setting": "gemini_api_key",
                "health_allowed": False,
                "day_resets_in": "America/Los_Angeles",
            },
        },
        "models": {
            "a": {
                "provider": "groq",
                "id": "m",
                "requests_per_minute": 1,
                "requests_per_day": 1,
                "tokens_per_day": 10,
                "max_tokens": 10,
            },
            "b": {
                "provider": "gemini",
                "id": "m",
                "requests_per_minute": 1,
                "requests_per_day": 1,
                "tokens_per_day": 10,
                "max_tokens": 10,
            },
        },
        "roles": {"route": ["a"], "answer": ["a", "b"], "health_answer": ["a"]},
    }
    for path, value in overrides.items():
        node: Any = raw
        *parents, last = path.split(".")
        for part in parents:
            node = node[part]
        node[last] = value
    return json.dumps(raw)  # JSON is valid YAML


def test_config_rejects_health_on_a_non_health_provider() -> None:
    llm_config.parse(_yaml())
    with pytest.raises(ValueError, match="health"):
        llm_config.parse(_yaml(**{"roles.health_answer": ["a", "b"]}))


@pytest.mark.parametrize(
    "override",
    [
        {"roles.answer": ["missing"]},
        {"models.a.provider": "nobody"},
        {"providers.groq.key_setting": "database_url"},
        {"providers.groq.day_resets_in": "Mars/Base"},
    ],
)
def test_config_rejects_mistakes(override: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        llm_config.parse(_yaml(**override))


# ---------- client ----------


async def test_client_success_and_request_shape(block_network: respx.MockRouter) -> None:
    route = block_network.post(GROQ).mock(return_value=ok("hello", 99))
    async with httpx.AsyncClient() as http:
        result = await chat(
            http,
            base_url="https://api.groq.com/openai/v1",
            api_key="gsk_secret",
            model="m",
            messages=[{"role": "user", "content": "q"}],
            max_tokens=50,
            json_mode=True,
            extra={"reasoning_effort": "low"},
        )
    assert (result.text, result.tokens) == ("hello", 99)
    sent = json.loads(route.calls.last.request.content)
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["reasoning_effort"] == "low" and sent["max_tokens"] == 50
    assert route.calls.last.request.headers["authorization"] == "Bearer gsk_secret"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(429), LlmRateLimited),
        (httpx.Response(503), LlmUnavailable),
        (httpx.Response(401), LlmBadOutput),
        (httpx.Response(200, json={"choices": []}), LlmBadOutput),
        (httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}), LlmBadOutput),
        (httpx.Response(200, text="not json"), LlmBadOutput),
    ],
)
async def test_client_errors_are_typed_and_secret_free(
    block_network: respx.MockRouter, response: httpx.Response, error: type[Exception]
) -> None:
    block_network.post(GROQ).mock(return_value=response)
    async with httpx.AsyncClient() as http:
        with pytest.raises(error) as caught:
            await chat(
                http,
                base_url="https://api.groq.com/openai/v1",
                api_key="gsk_secret",
                model="m",
                messages=[],
                max_tokens=5,
            )
    assert "gsk_secret" not in str(caught.value)


async def test_client_timeout(block_network: respx.MockRouter) -> None:
    block_network.post(GROQ).mock(side_effect=httpx.ConnectTimeout("slow"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(LlmUnavailable):
            await chat(
                http,
                base_url="https://api.groq.com/openai/v1",
                api_key="k",
                model="m",
                messages=[],
                max_tokens=5,
            )


# ---------- circuit breaker ----------


def test_circuit_opens_cools_down_and_reopens_fast() -> None:
    now = [0.0]
    circuit = CircuitBreaker(failures_to_open=3, cooldown_s=60, clock=lambda: now[0])
    for _ in range(2):
        circuit.record_failure("m")
    assert not circuit.is_open("m")
    circuit.record_failure("m")
    assert circuit.is_open("m")
    now[0] = 61
    assert not circuit.is_open("m")  # half-open: one try allowed
    circuit.record_failure("m")
    assert circuit.is_open("m")  # one more failure re-opens at once
    circuit.record_success("m")
    assert not circuit.is_open("m")


# ---------- quota ----------


class FakePool:
    def __init__(self, row: dict[str, int] | None = None, fail: bool = False) -> None:
        self.row = row
        self.fail = fail
        self.writes: list[tuple[Any, ...]] = []

    async def fetchrow(self, _sql: str, *args: Any) -> dict[str, int] | None:
        if self.fail:
            raise OSError("down")
        return self.row

    async def execute(self, _sql: str, *args: Any) -> None:
        if self.fail:
            raise OSError("down")
        self.writes.append(args)


def _config(rpm: int = 2, rpd: int = 3, tpd: int = 10_000) -> llm_config.LlmConfig:
    return llm_config.parse(
        _yaml(
            **{
                "models.a.requests_per_minute": rpm,
                "models.a.requests_per_day": rpd,
                "models.a.tokens_per_day": tpd,
                "models.b.requests_per_day": 5,
                "models.b.tokens_per_day": 10_000,
            }
        )
    )


async def test_quota_minute_and_day_limits() -> None:
    clock = [0.0]
    quota = QuotaTracker(_config(rpm=2, rpd=3), monotonic=lambda: clock[0])
    assert await quota.allow("a") and await quota.allow("a")
    assert not await quota.allow("a")  # 3rd in the same minute
    clock[0] = 61
    assert await quota.allow("a")  # 3rd request of the day (allow reserves it)
    assert not await quota.allow("a")  # day used up, even before any record()
    await quota.record("a", 10)


async def test_quota_tokens_and_provider_day() -> None:
    quota = QuotaTracker(_config(tpd=3000), now=lambda: datetime(2026, 11, 28, 6, 0, tzinfo=UTC))
    await quota.record("a", 1000)
    assert not await quota.allow("a")  # 1000 + 2500 estimate > 3000
    # Gemini's day is Pacific time: 06:00 UTC is still the 27th there.
    assert quota._today("b") == date(2026, 11, 27)
    assert quota._today("a") == date(2026, 11, 28)


async def test_quota_seeds_from_and_writes_to_the_database() -> None:
    pool = FakePool(row={"requests": 3, "tokens": 50})
    quota = QuotaTracker(_config(rpd=3), pool=pool)  # type: ignore[arg-type]
    assert not await quota.allow("a")  # already used 3 today in another process
    await quota.record("a", 7)
    assert pool.writes and pool.writes[-1][0] == "a" and pool.writes[-1][2] == 7


async def test_quota_survives_a_database_outage() -> None:
    quota = QuotaTracker(_config(), pool=FakePool(fail=True))  # type: ignore[arg-type]
    assert await quota.allow("a")
    await quota.record("a", 5)  # no exception


# ---------- privacy ----------


def test_names_become_labels_and_come_back() -> None:
    anon = Anonymiser(["Dad", "Dadi", "आशा", "dad"])
    assert anon.labels == {"Dad": "member A", "Dadi": "member B", "आशा": "member C"}
    assert anon.by_position == ["member A", "member B", "member C", "member D"]
    assert anon.name_for("member D") == "dad"  # a repeated nickname keeps its own label
    text = anon.scrub("Can DAD and Dadi walk? आशा too. Daddy-long-legs no.")
    assert text == "Can member A and member B walk? member C too. Daddy-long-legs no."
    assert anon.restore("member A: wait. Member B fine. सदस्य C भी। member Z?") == (
        "Dad: wait. Dadi fine. आशा भी। member Z?"
    )
    assert anon.label("dadi") == "member B" and anon.name_for("Member C") == "आशा"
    assert Anonymiser([]).scrub("Hello") == "Hello"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("my 67 year old dad", "my aged 60+ dad"),
        ("she is 8 years old", "she is aged 6-12"),
        ("papa 72 saal ke hain", "papa aged 60+ hain"),
        ("दादी 80 साल की हैं", "दादी aged 60+ हैं"),
        ("दादी ८० साल की हैं", "दादी aged 60+ हैं"),
        ("aged 15", "aged 13-17"),
        ("we live at 28.61392, 77.20901", "we live at [location]"),  # the pair as one
        ("pin 110001 please", "pin [area] please"),
        ("call +91 98765 43210", "call [phone]"),
        ("mail asha@example.com", "mail [email]"),
        ("AQI 350 at 6 pm", "AQI 350 at 6 pm"),  # plain numbers stay
    ],
)
def test_scrub_text(raw: str, expected: str) -> None:
    assert scrub_text(raw) == expected


@pytest.mark.parametrize(
    ("age", "band"),
    [
        (0, "under 6"),
        (5, "under 6"),
        (6, "6-12"),
        (12, "6-12"),
        (13, "13-17"),
        (17, "13-17"),
        (18, "18-59"),
        (59, "18-59"),
        (60, "60+"),
        (99, "60+"),
    ],
)
def test_age_band_boundaries(age: int, band: str) -> None:
    assert age_band(age) == band


def test_conditions_in_general_words() -> None:
    assert conditions_in_words(["heart", "asthma", "unknown"]) == [
        "a heart condition",
        "a lung condition (asthma)",
    ]


# ---------- gateway ----------


def gateway(http: httpx.AsyncClient, keys: dict[str, str | None] | None = None) -> Gateway:
    config = llm_config.load()
    return Gateway(config, KEYS if keys is None else keys, http, QuotaTracker(config))


MESSAGES = [{"role": "user", "content": "q"}]
SAFE = [{"role": "user", "content": "code-written question"}]


async def test_without_a_sanitised_version_untrusted_providers_are_skipped(
    block_network: respx.MockRouter,
) -> None:
    block_network.post(GROQ).mock(return_value=httpx.Response(503))
    gemini = block_network.post(GEMINI).mock(return_value=ok())
    openrouter = block_network.post(OPENROUTER).mock(return_value=ok())
    budget = CallBudget()
    async with httpx.AsyncClient() as http:
        assert await gateway(http).complete("answer", MESSAGES, budget) is None
    assert gemini.call_count == 0 and openrouter.call_count == 0
    assert budget.calls == ["groq-answer"]


async def test_answer_falls_through_providers(block_network: respx.MockRouter) -> None:
    groq = block_network.post(GROQ).mock(return_value=httpx.Response(503))
    gemini = block_network.post(GEMINI).mock(return_value=ok("from gemini"))
    async with httpx.AsyncClient() as http:
        result = await gateway(http).complete(
            "answer", MESSAGES, CallBudget(), untrusted_messages=SAFE
        )
    assert result is not None and result.model == "gemini-answer"
    assert groq.call_count == 1 and gemini.call_count == 1
    # Gemini got the sanitised version, never the original.
    assert json.loads(gemini.calls.last.request.content)["messages"] == SAFE


async def test_health_never_reaches_gemini_or_openrouter(block_network: respx.MockRouter) -> None:
    block_network.post(GROQ).mock(return_value=httpx.Response(503))
    gemini = block_network.post(GEMINI).mock(return_value=ok())
    openrouter = block_network.post(OPENROUTER).mock(return_value=ok())
    async with httpx.AsyncClient() as http:
        result = await gateway(http).complete("health_answer", MESSAGES, CallBudget())
    assert result is None  # → template answer
    assert gemini.call_count == 0 and openrouter.call_count == 0


async def test_budget_caps_attempts_at_two(block_network: respx.MockRouter) -> None:
    for url in (GROQ, GEMINI, OPENROUTER):
        block_network.post(url).mock(return_value=httpx.Response(500))
    budget = CallBudget()
    async with httpx.AsyncClient() as http:
        assert (
            await gateway(http).complete("answer", MESSAGES, budget, untrusted_messages=SAFE)
            is None
        )
    assert budget.remaining == 0 and budget.calls == ["groq-answer", "gemini-answer"]


async def test_missing_keys_and_open_circuits_do_not_spend_budget(
    block_network: respx.MockRouter,
) -> None:
    openrouter = block_network.post(OPENROUTER).mock(return_value=ok("last resort"))
    budget = CallBudget()
    async with httpx.AsyncClient() as http:
        gw = gateway(http, {**KEYS, "groq_api_key": None})
        for _ in range(3):
            gw.circuit.record_failure("gemini-answer")
        result = await gw.complete("answer", MESSAGES, budget, untrusted_messages=SAFE)
    assert result is not None and result.model == "openrouter-answer"
    assert budget.calls == ["openrouter-answer"] and openrouter.call_count == 1


async def test_no_keys_at_all_means_template(block_network: respx.MockRouter) -> None:
    async with httpx.AsyncClient() as http:
        gw = gateway(http, dict.fromkeys(KEYS))
        assert await gw.complete("answer", MESSAGES, CallBudget()) is None


# ---------- router parsing ----------


@pytest.mark.parametrize(
    ("text", "intent", "member"),
    [
        (
            '{"intent":"forecast","member":"member A (60+)","when":"morning"}',
            "forecast",
            "member A",
        ),
        (
            '{"intent":"activity_timing","member":"Member b","when":null}',
            "activity_timing",
            "member B",
        ),
        ('{"intent":"activity_timing","member":"member Z","when":null}', "activity_timing", None),
        ('{"intent":"aqi_now","member":null,"when":"now","extra":"ignored"}', "aqi_now", None),
    ],
)
def test_router_output_is_validated(text: str, intent: str, member: str | None) -> None:
    from app.orchestrator.router import parse

    plan = parse(text, ["member A", "member B"])
    assert plan is not None and plan.intent == intent and plan.member == member


@pytest.mark.parametrize(
    "text", ["not json", '{"intent":"hack"}', '{"intent":"aqi_now","when":"yesterday"}', "[]"]
)
def test_router_rejects_invalid_output(text: str) -> None:
    from app.orchestrator.router import parse

    assert parse(text, ["member A"]) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Dadiji and Dad2 and Ravi_2", "member B and member A2 and member E_2"),
        ("दादीजी कहाँ", "member C कहाँ"),
        ("दादी और दाद", "member C और member D"),
        ("Daddy-long-legs", "Daddy-long-legs"),
    ],
)
def test_names_with_endings_and_hindi_letters(raw: str, expected: str) -> None:
    anon = Anonymiser(["Dad", "Dadi", "दादी", "दाद", "Ravi"])
    assert anon.scrub(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("we live at 28.61,77.20", "we live at [location]"),
        ("near 28.6, 77.2", "near [location]"),
        ("House 45, Sector 21 Dwarka", "[address], [address] Dwarka"),
        ("flat no. 7B", "[address]"),
        ("मकान नंबर 12, गली 4", "[address], [address]"),
    ],
)
def test_short_coordinates_and_addresses(raw: str, expected: str) -> None:
    assert scrub_text(raw) == expected


async def test_untrusted_skip_does_not_use_up_quota(block_network: respx.MockRouter) -> None:
    block_network.post(GROQ).mock(return_value=httpx.Response(503))
    async with httpx.AsyncClient() as http:
        gw = gateway(http)
        await gw.complete("answer", MESSAGES, CallBudget())  # no sanitised version
        assert "gemini-answer" not in gw.quota._days  # never even checked


def test_ipv6_clients_are_limited_per_64() -> None:
    from starlette.requests import Request

    from app.ratelimit import client_id

    def request(host: str) -> Request:
        return Request({"type": "http", "client": (host, 1), "headers": []})

    a = client_id(request("2401:4900:1c00:1234:aaaa::1"), 0)
    b = client_id(request("2401:4900:1c00:1234:bbbb::9"), 0)
    assert a == b == "2401:4900:1c00:1234::/64"
    assert client_id(request("203.0.113.7"), 0) == "203.0.113.7"
    assert client_id(request("::ffff:203.0.113.7"), 0) == "203.0.113.7"
    assert client_id(request("not-an-ip"), 0) == "not-an-ip"
