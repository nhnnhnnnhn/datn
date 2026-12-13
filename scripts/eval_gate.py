"""
Measure the answer screen (ai/gate) on synthetic answers built from VIVID.

    OPENROUTER_API_KEY=... python3 scripts/eval_gate.py path/to/VIVID_Dataset.csv

Answer sets (per idiom picked at random, --seed):
  correct   the reference meaning itself              -> must pass
  wrong     the meaning of another idiom              -> an attempt, should pass
  off_topic an unrelated sentence or "không biết"     -> should be blocked
  nonsense  keyboard mash or shuffled words           -> should be blocked
  copy      the idiom itself                          -> blocked by the word rule
Prints the share blocked per set at several thresholds.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai.gate.jev import ask_jev, copied_phrase, decide

OFF_TOPIC = [
    "Hôm nay trời đẹp, tôi đi chơi công viên với bạn.",
    "Em không biết câu này nghĩa là gì.",
    "không biết",
    "Bài này khó quá, cho em qua câu khác.",
    "Tôi thích ăn phở bò vào buổi sáng.",
    "Mai em có bài kiểm tra toán.",
    "Câu này hay quá.",
    "Xin chào, mình tên là Lan.",
    "Đội tuyển Việt Nam thắng 2-0 tối qua.",
    "Giá xăng hôm nay lại tăng rồi.",
    "abc",
    "Em chịu.",
    "Cho em xin đáp án với ạ.",
    "Hà Nội là thủ đô của Việt Nam.",
    "Mình đang học tiếng Anh.",
    "Máy tính của tôi bị hỏng màn hình.",
    "Ok",
    "Tôi sẽ trả lời sau.",
    "Con mèo nhà tôi rất lười.",
    "Năm nay tôi hai mươi tuổi.",
]
MASH = [
    "asdfgh jkl qwerty",
    "aaaaaaaaaaaa",
    "zxcv bnm zxcv",
    "hjhjhjhj kkkk",
    "qưeqưe ưqeqư",
    "123 456 789",
    "lkajsd lkajsd lkj",
    "....",
    "dfgdfg dfgdfg",
    "ppppp oooo iiii",
]


def build(rows: list[dict], n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    picked = rng.sample(rows, n)
    words = [w for r in rows for w in r["Meaning"].split()]
    cases = []
    for i, r in enumerate(picked):
        phrase, meaning = r["Idiom_Proverb"].strip(), r["Meaning"].strip()
        other = picked[(i + 7) % n]["Meaning"].strip()
        cases.append({"set": "correct", "phrase": phrase, "ref": meaning, "answer": meaning})
        cases.append({"set": "wrong", "phrase": phrase, "ref": meaning, "answer": other})
        if i % 2 == 0:
            cases.append(
                {
                    "set": "off_topic",
                    "phrase": phrase,
                    "ref": meaning,
                    "answer": rng.choice(OFF_TOPIC),
                }
            )
            mash = rng.choice(MASH) if i % 4 == 0 else " ".join(rng.sample(words, 8))
            cases.append({"set": "nonsense", "phrase": phrase, "ref": meaning, "answer": mash})
            cases.append({"set": "copy", "phrase": phrase, "ref": meaning, "answer": phrase})
    return cases


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--model", default="typesafe/jev-1.14")
    ap.add_argument("--out", default="gate_eval.jsonl")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("LLM_API_KEY")
    if not key:
        sys.exit("Set OPENROUTER_API_KEY")
    with open(a.csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    cases = build(rows, a.n, a.seed)

    def run(c: dict) -> dict:
        c = dict(c, copy_rule=copied_phrase(c["phrase"], c["answer"]))
        try:
            c["probs"] = ask_jev(
                c["phrase"], c["ref"], c["answer"], model=a.model, api_key=key, timeout=30
            )
        except Exception as exc:
            c["error"] = repr(exc)
        return c

    with ThreadPoolExecutor(12) as ex:
        results = list(ex.map(run, cases))
    with open(a.out, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    errors = sum(1 for r in results if "error" in r)
    print(f"{len(results)} answers, {errors} Jev errors")
    sets = ["correct", "wrong", "off_topic", "nonsense", "copy"]
    print("threshold | " + " | ".join(f"{s} blocked" for s in sets))
    for th in (0.6, 0.7, 0.8, 0.9):
        cells = []
        for s in sets:
            group = [r for r in results if r["set"] == s and "error" not in r]
            blocked = sum(1 for r in group if r["copy_rule"] or decide(r["probs"], th))
            cells.append(f"{blocked}/{len(group)}")
        print(f"{th} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
