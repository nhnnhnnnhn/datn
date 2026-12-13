from __future__ import annotations

import json
import os

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.log import get_logger
from app.lib.serializers import grading_out, idiom_out
from app.models import Idiom, Submission, User
from app.services.ai_path import ensure_ai_on_path

log = get_logger("GRADING")

# Benchmark model name -> API id, used when GRADING_MODELS is empty.
# Gemini 2.5 Flash is no longer served on OpenRouter, so it goes to Google directly.
DEFAULT_GRADING_MODELS = {
    "gemini-2.5-flash": "gemini-2.5-flash",
    "gpt-4o": "openai/gpt-4o",
}


def grading_models(settings: Settings) -> dict[str, str]:
    raw = (settings.grading_models or "").strip()
    if not raw:
        return dict(DEFAULT_GRADING_MODELS)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        log.warning("GRADING_MODELS is not valid JSON, using the default map")
        return dict(DEFAULT_GRADING_MODELS)
    return {str(k): str(v) for k, v in data.items() if v} if isinstance(data, dict) else {}


def endpoint_for(model_id: str, settings: Settings) -> tuple[str | None, str | None]:
    """API key and base URL for a model id: Gemini ids without a provider go to Google."""
    from ai.llm_client import GEMINI_BASE_URL

    if "/" not in model_id and "gemini" in model_id.lower():
        return settings.gemini_api_key or None, GEMINI_BASE_URL
    return settings.llm_api_key or None, settings.llm_base_url or None


def grading_attempts(settings: Settings, topic: str | None, traits: list[str]) -> list[dict]:
    """Ordered grading attempts: benchmark ranking, then LLM_MODEL."""
    from ai.grading.router import rank_routes

    attempts: list[dict] = []
    for route in rank_routes(topic, traits, grading_models(settings)):
        key, base = endpoint_for(route.model_id, settings)
        if key:
            attempts.append(
                {
                    "model": route.model_id,
                    "api_key": key,
                    "base_url": base,
                    "few_shot": route.few_shot,
                }
            )
    if settings.llm_model and settings.llm_api_key:
        attempts.append(
            {
                "model": settings.llm_model,
                "api_key": settings.llm_api_key,
                "base_url": settings.llm_base_url or None,
                "few_shot": True,
            }
        )
    return attempts


def _screen(settings: Settings, idiom: Idiom, answer: str) -> str | None:
    from ai.gate import screen

    return screen(
        idiom.phrase,
        idiom.meaning,
        answer,
        model=settings.gate_model or None,
        api_key=settings.llm_api_key or None,
        threshold=settings.gate_threshold,
    )


def _grade_single(settings: Settings, idiom: Idiom, answer: str, meta: dict) -> dict:
    from ai.grading.evaluator import grade_explanation

    if settings.llm_api_key:
        os.environ.setdefault("LLM_API_KEY", settings.llm_api_key)
    if settings.llm_model:
        os.environ["LLM_MODEL"] = settings.llm_model
    if settings.llm_base_url:
        os.environ.setdefault("LLM_BASE_URL", settings.llm_base_url)

    result = grade_explanation(
        idiom.phrase,
        idiom.meaning,
        answer,
        model=settings.llm_model or None,
        api_key=settings.llm_api_key or None,
        base_url=settings.llm_base_url or None,
        traits=meta.get("traits") or [],
        topic=meta.get("topic"),
    )
    method = result.get("method") or "heuristic"
    if method.startswith("llm"):
        result["ai_model"] = settings.llm_model
    elif method == "heuristic_fallback":
        result["ai_model"] = f"fallback:{settings.llm_model or 'unknown'}"
    else:
        result["ai_model"] = f"heuristic:{method}"
    return result


def _grade_routed(settings: Settings, idiom: Idiom, answer: str, meta: dict) -> dict:
    from ai.grading.evaluator import grade_routed

    topic = meta.get("topic")
    traits = meta.get("traits") or []
    attempts = grading_attempts(settings, topic, traits)
    result = grade_routed(idiom.phrase, idiom.meaning, answer, attempts, traits=traits, topic=topic)
    method = result.get("method") or "heuristic"
    if method.startswith("llm"):
        result["ai_model"] = f"routed:{result.get('model')}"
    else:
        result["ai_model"] = f"heuristic:{method}"
    return result


def grade(db: Session, user: User, idiom_id: int, answer: str) -> dict:
    answer = (answer or "").strip()
    if not answer:
        raise HTTPException(status_code=400, detail="Bài làm đang để trống")

    idiom = db.query(Idiom).options(joinedload(Idiom.aspects)).filter(Idiom.id == idiom_id).first()
    if not idiom:
        raise HTTPException(status_code=404, detail="Không tìm thấy thành ngữ")

    ensure_ai_on_path()
    settings = get_settings()
    meta = idiom_out(idiom)

    blocked = _screen(settings, idiom, answer)
    if blocked:
        from ai.gate import blocked_result

        result = blocked_result(blocked)
        result["ai_model"] = f"gate:{blocked}"
    elif settings.grading_strategy == "routed":
        result = _grade_routed(settings, idiom, answer, meta)
    else:
        result = _grade_single(settings, idiom, answer, meta)

    payload = {
        "phrase": idiom.phrase,
        "reference": idiom.meaning,
        "scores": result["scores"],
        "overall": result["overall"],
        "feedback": result["feedback"],
        "method": result.get("method") or "heuristic",
    }

    sub = Submission(
        user_id=user.id,
        idiom_id=idiom.id,
        answer_text=answer,
        accuracy_score=result["scores"]["accuracy"],
        completeness_score=result["scores"]["completeness"],
        cultural_alignment_score=result["scores"]["nuance"],
        fluency_score=result["scores"]["fluency"],
        overall_score=result["overall"],
        feedback=payload,
        ai_model=result["ai_model"],
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    sub.idiom = idiom
    return grading_out(sub)


def history(db: Session, user: User, limit: int = 20) -> list[dict]:
    limit = min(100, max(1, limit or 20))
    rows = (
        db.query(Submission)
        .options(joinedload(Submission.idiom).joinedload(Idiom.aspects))
        .filter(Submission.user_id == user.id)
        .order_by(Submission.submitted_at.desc())
        .limit(limit)
        .all()
    )
    return [grading_out(r) for r in rows]
