"""Grading: benchmark routing, answer screening and the /grading endpoint (no network)."""

import pytest

from app.core.config import Settings, get_settings
from app.services import grading_service
from app.services.ai_path import ensure_ai_on_path

ensure_ai_on_path()

from ai import gate  # noqa: E402
from ai.gate import jev as gate_screen  # noqa: E402
from ai.grading import evaluator  # noqa: E402
from ai.grading.router import rank_routes  # noqa: E402

BOTH = {"gemini-2.5-flash": "gemini-2.5-flash", "gpt-4o": "openai/gpt-4o"}

LLM_REPLY = {
    "scores": {"accuracy": 4, "nuance": 4, "fluency": 5, "completeness": 4},
    "overall": 4,
    "feedback": {"summary": "Tốt.", "comments": {}, "issues": [], "strengths": []},
}


# --- routing -----------------------------------------------------------------


def test_routes_pick_gemini_few_shot_for_life_lessons():
    first = rank_routes("life_lessons", [], BOTH)[0]
    assert (first.model, first.few_shot) == ("gemini-2.5-flash", True)


def test_routes_pick_gpt4o_zero_shot_for_virtues():
    first = rank_routes("virtues", [], BOTH)[0]
    assert (first.model_id, first.few_shot) == ("openai/gpt-4o", False)


def test_traits_change_the_pick():
    # Criticism alone favours Gemini; a literal-only expression favours GPT-4o
    assert rank_routes("criticism", [], BOTH)[0].model == "gemini-2.5-flash"
    assert rank_routes("social", ["literal"], BOTH)[0].model == "gpt-4o"


def test_routes_skip_models_that_are_not_configured():
    routes = rank_routes("love", ["pragmatic"], {"gpt-4o": "openai/gpt-4o"})
    assert [r.model for r in routes] == ["gpt-4o"]


def test_each_model_appears_once():
    routes = rank_routes("other", [], BOTH)
    assert len(routes) == 2


# --- grade_routed --------------------------------------------------------------


def test_grade_routed_falls_back_to_next_attempt(monkeypatch):
    calls = []

    def fake_chat_json(messages, *, model, **kwargs):
        calls.append((model, messages[0]["content"]))
        if model == "gemini-2.5-flash":
            raise RuntimeError("404 model gone")
        return dict(LLM_REPLY)

    monkeypatch.setattr(evaluator, "chat_json", fake_chat_json)
    attempts = [
        {"model": "gemini-2.5-flash", "api_key": "g-key", "base_url": None, "few_shot": True},
        {"model": "openai/gpt-4o", "api_key": "or-key", "base_url": None, "few_shot": False},
    ]
    result = evaluator.grade_routed("A", "nghĩa A", "giải thích", attempts)
    assert result["method"] == "llm"
    assert result["model"] == "openai/gpt-4o"
    assert [m for m, _ in calls] == ["gemini-2.5-flash", "openai/gpt-4o"]
    # few-shot prompt carries the graded samples, zero-shot does not
    assert "[Ví dụ minh họa điểm cao]" in calls[0][1]
    assert "[Ví dụ minh họa điểm cao]" not in calls[1][1]


def test_grade_routed_uses_heuristic_when_all_attempts_fail(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(evaluator, "chat_json", boom)
    attempts = [{"model": "openai/gpt-4o", "api_key": "k", "base_url": None, "few_shot": False}]
    result = evaluator.grade_routed("A", "nghĩa A", "nghĩa A", attempts)
    assert result["method"] == "heuristic_fallback"


def test_attempts_send_gemini_to_google_and_end_with_llm_model():
    settings = Settings(
        llm_api_key="or-key",
        llm_model="google/gemini-3.1-flash-lite",
        gemini_api_key="g-key",
        grading_strategy="routed",
    )
    attempts = grading_service.grading_attempts(settings, "life_lessons", [])
    assert [a["model"] for a in attempts] == [
        "gemini-2.5-flash",
        "openai/gpt-4o",
        "google/gemini-3.1-flash-lite",
    ]
    assert attempts[0]["api_key"] == "g-key"
    assert "generativelanguage.googleapis.com" in attempts[0]["base_url"]
    assert attempts[1]["api_key"] == "or-key"


def test_attempts_skip_gemini_without_google_key():
    settings = Settings(llm_api_key="or-key", llm_model="", grading_strategy="routed")
    attempts = grading_service.grading_attempts(settings, "life_lessons", [])
    assert [a["model"] for a in attempts] == ["openai/gpt-4o"]


# --- screening -------------------------------------------------------------------


def test_copy_rule():
    assert gate.copied_phrase("Ăn cháo đá bát", "ăn cháo đá bát")
    assert gate.copied_phrase("Ăn cháo đá bát", "Ăn cháo, đá bát!")
    assert not gate.copied_phrase("Ăn cháo đá bát", "chê kẻ vô ơn, được giúp rồi quay lưng")


def test_screen_blocks_only_above_threshold(monkeypatch):
    monkeypatch.setattr(
        gate_screen, "ask_jev", lambda *a, **k: {"nonsense": 0.95, "off_topic": 0.1}
    )
    assert gate.screen("A", "B", "asdf qwer", model="typesafe/jev-1.14", api_key="k") == "nonsense"
    monkeypatch.setattr(gate_screen, "ask_jev", lambda *a, **k: {"nonsense": 0.6, "off_topic": 0.2})
    assert gate.screen("A", "B", "câu trả lời", model="typesafe/jev-1.14", api_key="k") is None


def test_off_topic_needs_no_explanation_attempt():
    # Unrelated chatter: blocked
    assert gate.decide({"nonsense": 0.05, "off_topic": 0.9, "attempt": 0.04}) == "off_topic"
    # A wrong explanation (meaning of another idiom) still gets graded
    assert gate.decide({"nonsense": 0.05, "off_topic": 0.9, "attempt": 0.5}) is None


def test_screen_lets_answer_through_when_jev_fails(monkeypatch):
    def boom(*a, **k):
        raise TimeoutError

    monkeypatch.setattr(gate_screen, "ask_jev", boom)
    assert gate.screen("A", "B", "câu trả lời", model="typesafe/jev-1.14", api_key="k") is None


def test_screen_off_without_model():
    assert gate.screen("A", "B", "câu trả lời", model=None, api_key="k") is None


# --- endpoint --------------------------------------------------------------------


@pytest.fixture()
def settings(monkeypatch):
    values = {}

    def fake():
        return Settings(**values)

    monkeypatch.setattr(grading_service, "get_settings", fake)
    return values


def test_copied_answer_is_blocked_without_llm(client, settings, monkeypatch):
    settings.update(llm_api_key="k", llm_model="openai/gpt-4o")
    monkeypatch.setattr(evaluator, "chat_json", lambda *a, **k: pytest.fail("LLM called"))
    res = client.post("/grading", json={"idiomId": 1, "answer": "một"})
    assert res.status_code == 200
    assert res.json()["overall"] == 0
    assert "chép lại" in res.json()["feedback"]["summary"]


def test_routed_grading_records_model(client, settings, session_factory, monkeypatch):
    settings.update(
        llm_api_key="k", grading_strategy="routed", grading_models='{"gpt-4o": "openai/gpt-4o"}'
    )
    monkeypatch.setattr(evaluator, "chat_json", lambda *a, **k: dict(LLM_REPLY))
    res = client.post("/grading", json={"idiomId": 1, "answer": "người yêu nhau thật lòng"})
    assert res.status_code == 200
    assert res.json()["overall"] >= 4
    assert "model" not in res.json()

    from app.models import Submission

    with session_factory() as db:
        assert db.query(Submission).one().ai_model == "routed:openai/gpt-4o"


def test_default_settings_keep_single_strategy():
    get_settings.cache_clear()
    assert Settings().grading_strategy == "single"
