"""
"Similar meaning" search over idioms with an embedding model.

Each idiom stores the float32 vector of "phrase. meaning" (computed once by
scripts/build_embeddings.py, refreshed when an admin edits the idiom). Vectors
are loaded into memory and compared by cosine similarity; the query text is
embedded on each new search. Without EMBEDDING_MODEL or an API key, or when the
embedding call fails, search returns nothing and text search works as before.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sqlalchemy.orm import Session, joinedload, undefer

from app.core.config import Settings, get_settings
from app.core.log import get_logger
from app.lib.serializers import idiom_out
from app.models import Idiom
from app.services.ai_path import ensure_ai_on_path

log = get_logger("SEARCH")

# Below this cosine similarity a result is treated as unrelated. Set for
# google/gemini-embedding-001: unrelated queries ("máy tính bị hỏng", "asdfgh")
# top out near 0.6-0.69, the intended idiom usually scores 0.74 or more.
MIN_SCORE = 0.7
# Other worker processes pick up admin edits after at most this long.
INDEX_TTL_SECONDS = 600


@dataclass
class _Index:
    model: str
    ids: np.ndarray
    matrix: np.ndarray  # rows are unit vectors
    loaded_at: float


_index: _Index | None = None
_lock = threading.Lock()


def enabled(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(settings.embedding_model and settings.llm_api_key)


def idiom_text(idiom: Idiom) -> str:
    return f"{idiom.phrase.strip()}. {idiom.meaning.strip()}"


def to_bytes(vector: Iterable[float]) -> bytes:
    return np.asarray(list(vector), dtype=np.float32).tobytes()


def from_bytes(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


def _unit(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


def embed(texts: list[str], settings: Settings) -> list[list[float]]:
    ensure_ai_on_path()
    from ai.llm_client import embed_texts

    return embed_texts(
        texts,
        model=settings.embedding_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url or None,
    )


@lru_cache(maxsize=512)
def _query_vector(model: str, text: str) -> np.ndarray:
    vector = np.asarray(embed([text], get_settings())[0], dtype=np.float32)
    return _unit(vector)


def invalidate() -> None:
    global _index
    with _lock:
        _index = None


def _load_index(db: Session, model: str) -> _Index | None:
    global _index
    with _lock:
        fresh = _index and _index.model == model
        if fresh and time.monotonic() - _index.loaded_at < INDEX_TTL_SECONDS:
            return _index
        rows = (
            db.query(Idiom.id, Idiom.embedding)
            .filter(
                Idiom.archived_at.is_(None),
                Idiom.embedding.is_not(None),
                Idiom.embedding_model == model,
            )
            .all()
        )
        if not rows:
            _index = None
            return None
        vectors = [from_bytes(blob) for _, blob in rows]
        dim = len(vectors[0])
        keep = [(i, v) for (i, _), v in zip(rows, vectors, strict=True) if len(v) == dim]
        _index = _Index(
            model=model,
            ids=np.array([i for i, _ in keep]),
            matrix=_unit(np.vstack([v for _, v in keep])),
            loaded_at=time.monotonic(),
        )
        return _index


def similar(
    db: Session,
    q: str,
    *,
    exclude_ids: set[int] | None = None,
    allowed_ids: set[int] | None = None,
    limit: int = 5,
) -> list[dict]:
    """Idioms whose meaning is closest to the query, best first."""
    settings = get_settings()
    text = (q or "").strip()
    if not text or not enabled(settings):
        return []
    index = _load_index(db, settings.embedding_model)
    if index is None:
        return []
    try:
        query = _query_vector(settings.embedding_model, text)
    except Exception as exc:  # network, quota, bad model id
        log.warning("embedding query failed: %s", exc)
        return []
    if query.shape[0] != index.matrix.shape[1]:
        log.warning("query vector size %s does not match index", query.shape[0])
        return []

    scores = index.matrix @ query
    exclude_ids = exclude_ids or set()
    picked: list[int] = []
    for pos in np.argsort(-scores):
        if scores[pos] < MIN_SCORE or len(picked) >= limit:
            break
        idiom_id = int(index.ids[pos])
        if idiom_id in exclude_ids or (allowed_ids is not None and idiom_id not in allowed_ids):
            continue
        picked.append(idiom_id)
    if not picked:
        return []
    rows = db.query(Idiom).options(joinedload(Idiom.aspects)).filter(Idiom.id.in_(picked)).all()
    by_id = {r.id: r for r in rows}
    return [idiom_out(by_id[i]) for i in picked if i in by_id]


def refresh_idioms(db: Session, idioms: list[Idiom], settings: Settings | None = None) -> int:
    """Compute and store vectors for these idioms. Returns how many were stored."""
    settings = settings or get_settings()
    if not idioms or not enabled(settings):
        return 0
    vectors = embed([idiom_text(i) for i in idioms], settings)
    for idiom, vector in zip(idioms, vectors, strict=True):
        idiom.embedding = to_bytes(vector)
        idiom.embedding_model = settings.embedding_model
    db.commit()
    invalidate()
    return len(idioms)


def refresh_idiom_quietly(db: Session, idiom_id: int) -> None:
    """After an admin edit: best effort, the idiom is saved whatever happens here."""
    if not enabled():
        invalidate()
        return
    try:
        idiom = db.query(Idiom).options(undefer(Idiom.embedding)).filter(Idiom.id == idiom_id).one()
        refresh_idioms(db, [idiom])
    except Exception as exc:
        db.rollback()
        invalidate()
        log.warning("could not embed idiom %s: %s", idiom_id, exc)
