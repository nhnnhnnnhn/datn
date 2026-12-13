"""Similar-meaning search: text matches first, then close meanings (embedding calls faked)."""

import numpy as np
import pytest

from app.core.config import Settings
from app.models import Idiom
from app.services import semantic_search

# idioms 1..3 from conftest ("một", "hai", "ba"), each with its own direction
VECTORS = {1: [1.0, 0.0, 0.0], 2: [0.0, 1.0, 0.0], 3: [0.0, 0.0, 1.0]}


@pytest.fixture()
def enabled(monkeypatch, session_factory):
    settings = Settings(llm_api_key="k", embedding_model="test/embed")
    monkeypatch.setattr(semantic_search, "get_settings", lambda: settings)
    calls = []

    def fake_embed(texts, _settings):
        calls.append(list(texts))
        out = []
        for t in texts:
            if "hai" in t:
                out.append([0.1, 0.99, 0.0])
            elif t.startswith("bốn"):
                out.append([0.0, 0.0, 1.0])
            else:
                out.append([0.0, 0.0, 0.0])
        return out

    monkeypatch.setattr(semantic_search, "embed", fake_embed)
    semantic_search._query_vector.cache_clear()
    semantic_search.invalidate()
    with session_factory() as db:
        for idiom in db.query(Idiom).all():
            idiom.embedding = semantic_search.to_bytes(VECTORS[idiom.id])
            idiom.embedding_model = "test/embed"
        db.commit()
    yield calls
    semantic_search._query_vector.cache_clear()
    semantic_search.invalidate()


def test_similar_group_follows_text_matches(client, enabled):
    body = client.get("/idioms", params={"q": "người hai mặt"}).json()
    assert body["items"] == []
    assert [i["phrase"] for i in body["similar"]] == ["hai"]


def test_similar_group_skips_idioms_already_matched(client, enabled):
    body = client.get("/idioms", params={"q": "hai"}).json()
    assert [i["phrase"] for i in body["items"]] == ["hai"]
    assert body["similar"] == []


def test_unrelated_query_returns_no_similar(client, enabled):
    body = client.get("/idioms", params={"q": "zzz"}).json()
    assert body["similar"] == []


def test_search_works_without_embedding_model(client):
    body = client.get("/idioms", params={"q": "hai"}).json()
    assert [i["phrase"] for i in body["items"]] == ["hai"]
    assert body["similar"] == []


def test_embedding_failure_falls_back_to_text_search(client, enabled, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("quota")

    monkeypatch.setattr(semantic_search, "embed", boom)
    semantic_search._query_vector.cache_clear()
    body = client.get("/idioms", params={"q": "người hai mặt"}).json()
    assert body["similar"] == []


def test_admin_edit_refreshes_vector(admin_client, enabled, session_factory):
    res = admin_client.post(
        "/admin/idioms",
        json={"phrase": "bốn", "explanation": "nghĩa bốn", "topic": "love", "traits": []},
    )
    assert res.status_code in (200, 201), res.text
    new_id = res.json()["id"]
    with session_factory() as db:
        idiom = db.get(Idiom, new_id)
        assert idiom.embedding_model == "test/embed"
        assert np.allclose(semantic_search.from_bytes(idiom.embedding), [0.0, 0.0, 1.0])
