"""
Screen a learner's answer before it is graded.

Three kinds of answer are stopped without calling the grading LLM:
- copy: the answer only repeats the idiom itself (word-overlap rule, no API call);
- nonsense: keyboard mash or word salad (Jev decision model);
- off_topic: no attempt at all to explain this idiom (Jev decision model).

A wrong explanation is still an attempt and goes on to grading. Thresholds were
set with scripts/eval_gate.py; any Jev error lets the answer through.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.error
import urllib.request
from typing import Any

DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"

QUESTIONS = {
    "nonsense": {
        "type": "noul",
        "instructions": (
            "Bài làm trong `bai_lam` có phải là chữ gõ bừa, ký tự vô nghĩa, hoặc một chuỗi "
            "từ ghép lung tung không thành câu tiếng Việt có nghĩa không?"
        ),
    },
    "off_topic": {
        "type": "noul",
        "instructions": (
            "Bài làm trong `bai_lam` có phải hoàn toàn KHÔNG cố giải thích câu trong "
            "`thanh_ngu` không (nói chuyện khác, trả lời cho có, hoặc nói là không biết)? "
            "Một lời giải thích sai nghĩa hoặc thiếu ý vẫn là có cố giải thích, "
            "nên trả lời là không."
        ),
    },
    "attempt": {
        "type": "noul",
        "instructions": (
            "Bài làm trong `bai_lam` có phải là một lời giải thích ý nghĩa, một bài học hoặc "
            "lời khuyên, như cách người ta giải nghĩa một câu thành ngữ, tục ngữ (đúng hay sai "
            "đều được) không?"
        ),
    },
}

MESSAGES = {
    "copy": (
        "Bài làm đang chép lại chính câu thành ngữ",
        "Hãy viết bằng lời của bạn điều câu này muốn nói, thay vì chép lại câu.",
        "literal_interpretation",
    ),
    "nonsense": (
        "Bài làm chưa thành câu có nghĩa",
        "Hãy viết một hoặc hai câu tiếng Việt rõ ràng giải thích ý nghĩa của câu.",
        "unclear_wording",
    ),
    "off_topic": (
        "Bài làm chưa nói về câu này",
        "Hãy giải thích ý nghĩa của chính câu thành ngữ đang luyện, đoán sai vẫn được góp ý.",
        "missing_points",
    ),
}


def _words(text: str) -> list[str]:
    decomposed = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    plain = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()
    return re.findall(r"\w+", plain)


def copied_phrase(phrase: str, answer: str) -> bool:
    """True when the answer is (almost) only the idiom's own words."""
    ans = _words(answer)
    phr = set(_words(phrase))
    if not ans or not phr:
        return False
    in_phrase = sum(1 for w in ans if w in phr)
    covered = len(phr & set(ans)) / len(phr)
    return in_phrase / len(ans) >= 0.8 and covered >= 0.6


def ask_jev(
    phrase: str,
    reference: str,
    answer: str,
    *,
    model: str,
    api_key: str,
    timeout: float = 3.0,
    url: str = DECISIONS_URL,
) -> dict[str, float]:
    """Return Jev's probability for each question in QUESTIONS. Raises on any failure."""
    body = {
        "model": model,
        "state": {"thanh_ngu": phrase, "nghia_chuan": reference, "bai_lam": answer},
        "questions": QUESTIONS,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    answers = data["answers"]
    out: dict[str, float] = {}
    for key in QUESTIONS:
        item = answers[key]
        if item.get("type") != "noul":
            raise ValueError(f"unexpected answer type for {key}: {item.get('type')}")
        out[key] = float(item["noul"])
    return out


def screen(
    phrase: str,
    reference: str,
    answer: str,
    *,
    model: str | None,
    api_key: str | None,
    threshold: float = 0.7,
    timeout: float = 3.0,
) -> str | None:
    """Return why the answer is blocked ("copy", "nonsense", "off_topic"), or None to grade it."""
    if copied_phrase(phrase, answer):
        return "copy"
    if not model or not api_key:
        return None
    try:
        probs = ask_jev(phrase, reference, answer, model=model, api_key=api_key, timeout=timeout)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
        return None
    return decide(probs, threshold)


# Off-topic alone also fires on wrong explanations (e.g. the meaning of another
# idiom). On the tuning set, real off-topic answers scored "attempt" <= 0.09 and
# wrong explanations mostly far above, so off-topic also needs attempt < this.
ATTEMPT_CEILING = 0.1


def decide(probs: dict[str, float], threshold: float = 0.7) -> str | None:
    """Turn Jev's probabilities into a block reason, or None to grade the answer."""
    if probs.get("nonsense", 0.0) >= threshold:
        return "nonsense"
    if probs.get("off_topic", 0.0) >= threshold and probs.get("attempt", 1.0) < ATTEMPT_CEILING:
        return "off_topic"
    return None


def blocked_result(reason: str) -> dict[str, Any]:
    """Grading result for a blocked answer: zero everywhere, with a hint to retry."""
    title, detail, issue_type = MESSAGES[reason]
    summary = f"{title}. {detail}"
    return {
        "scores": {"accuracy": 0, "nuance": 0, "fluency": 0, "completeness": 0},
        "overall": 0,
        "feedback": {
            "summary": summary,
            "comments": {k: title + "." for k in ("accuracy", "nuance", "fluency", "completeness")},
            "issues": [
                {"criterion": "accuracy", "type": issue_type, "title": title, "detail": detail}
            ],
            "strengths": [],
            "missingKeywords": [],
        },
        "method": f"gate:{reason}",
    }
