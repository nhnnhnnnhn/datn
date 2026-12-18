def _deck_with_idioms(client, count: int) -> dict:
    res = client.post("/flashcards/decks/generate", json={"count": count})
    assert res.status_code == 200, res.text
    return res.json()


def _deck_idiom_ids(client, deck_id: str) -> set[int]:
    return {c["idiomId"] for c in client.get(f"/flashcards/decks/{deck_id}/cards").json()}


def test_generate_without_deck_draws_from_whole_bank(client):
    res = client.post("/quizzes/generate", json={"count": 3, "types": ["meaning"]})
    assert res.status_code == 200, res.text
    assert len(res.json()["questions"]) == 3


def test_generate_with_deck_only_asks_about_deck_idioms(client):
    deck = _deck_with_idioms(client, 1)
    allowed = _deck_idiom_ids(client, deck["id"])
    assert len(allowed) == 1

    res = client.post(
        "/quizzes/generate", json={"count": 5, "types": ["meaning"], "deckId": deck["id"]}
    )
    assert res.status_code == 200, res.text
    questions = res.json()["questions"]
    assert questions and {q["idiomId"] for q in questions} <= allowed
    assert res.json()["config"]["deckId"] == deck["id"]


def test_generate_with_deck_takes_distractors_from_the_whole_bank(client):
    deck = _deck_with_idioms(client, 1)
    res = client.post(
        "/quizzes/generate", json={"count": 1, "types": ["meaning"], "deckId": deck["id"]}
    )
    assert res.status_code == 200, res.text
    assert len(res.json()["questions"][0]["options"]) > 1


def test_generate_with_unknown_deck_is_404(client):
    res = client.post("/quizzes/generate", json={"count": 3, "deckId": "nope"})
    assert res.status_code == 404


def test_generate_with_another_users_deck_is_404(client, session_factory):
    from fastapi.testclient import TestClient

    from app.main import app

    deck = _deck_with_idioms(client, 1)
    with TestClient(app) as other:
        token = other.post(
            "/auth/register",
            json={"name": "B", "email": "b@test.local", "password": "secret12", "role": "student"},
        ).json()["token"]
        other.headers["Authorization"] = f"Bearer {token}"
        res = other.post("/quizzes/generate", json={"count": 3, "deckId": deck["id"]})
    assert res.status_code == 404


def test_generate_with_empty_deck_is_400(client):
    decks = client.get("/flashcards/decks").json()
    assert any(d["cardCount"] == 0 for d in decks), decks
    empty = next(d for d in decks if d["cardCount"] == 0)
    res = client.post("/quizzes/generate", json={"count": 3, "deckId": empty["id"]})
    assert res.status_code == 400
