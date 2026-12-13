"""
Pick the embedding model for "similar meaning" search.

    OPENROUTER_API_KEY=... python3 scripts/eval_embeddings.py path/to/VIVID_Dataset.csv

30 hand-written Vietnamese queries describe an idiom's meaning in everyday words
(not copied from the dataset). Each model embeds every idiom as "phrase. meaning"
and every query; we report how often the target idiom is ranked 1st / in the top 5.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys

import numpy as np
from openai import OpenAI

# query -> target idiom (exact Idiom_Proverb text)
QUERIES = {
    "kẻ khôn ranh nhưng nham hiểm": "Khôn có nọc",
    "làm qua làm lại cuối cùng chẳng thu được gì": "câu hào thả rãnh",
    "ngồi không yên, chỉ muốn chạy đi chỗ khác": "chân co, chân duỗi",
    "đói quá bụng xẹp lép": "bụng như bàn mai",
    "yêu nhanh thì cũng chán nhanh": "Thắm lắm phai nhiều",
    "trẻ người non dạ, suy nghĩ chưa chín": "Ăn chưa sạch, bạch chưa thông",
    "chậm chạp nhưng gặp may": "Lù đù có ông Cù độ mạng",
    "chê người thích khoe giàu": "có vàng, vàng nó hay phô",
    "không nhờ cậy được ai cả": "Chùa có đói, rút ngói mà ăn",
    "lời góp ý khó nghe nhưng có ích": "Thuốc đắng dã tật",
    "kinh nghiệm nuôi cá trồng cây tránh làm tổn thương": (
        "Trồng cây đừng có chạm lá, nuôi cá đừng có chạm vây"
    ),
    "kiêu căng tự mãn ra mặt": "Dương dương đắc ý",
    "người có chức vụ thì không thể làm ẩu": "To đầu khó chui",
    "còn điều kiện thì còn phát triển được": "còn gà trống, gà mái thì còn gà giò",
    "xấu người nhưng giàu thì vẫn được quý": "Sù sì da cóc, lắm thóc thì hơn",
    "việc phụ tốn kém hơn việc chính": "Lại mặt to hơn đám cưới",
    "thất bại một lần thì phải rút kinh nghiệm": "choại vỏ dưa, vỏ dừa phải tránh",
    "cho nhiều hay ít đều đáng quý": "Nhiều no lòng, ít mát ruột",
    "sảy thai hại sức khỏe hơn sinh con": "Một con sa bằng ba con đẻ",
    "lộn xộn, chẳng ra đâu vào đâu": "Cua nhà nọ, rọ nhà kia",
    "đất nước thái bình yên ổn": "Hải yến hà thanh",
    "dự báo thời tiết khi thấy mây đen phía nam": "Cơn đằng nam vừa làm vừa chơi",
    "chỉ của cải do mình làm ra mới có giá trị": (
        "của làm ra để trên gác, của cờ bạc để ngoài sân, của phù vân để ngoài ngõ"
    ),
    "không biết thì đừng tỏ ra hiểu biết": "dốt đặc hơn hay chữ lông",
    "kinh nghiệm cấy lúa vụ chiêm vụ mùa": "Chiêm cấy to tẽ, mùa cấy nhẻ con",
    "phép lịch sự khi ăn cỗ": "Ăn đưa xuống, uống đưa lên",
    "lười làm mà ham ăn": "Ăn ở trần, mần mặc áo",
    "ai cũng như ai, chẳng ai kém ai": "Kẻ chặt cây người ăn trái",
    "phụ nữ không nên cay nghiệt": (
        "dẽ dàng là thói hồng nhan, càng cay nghiệt lắm càng oan trái nhiều"
    ),
    "bắt chước theo kẻ xấu": "đánh đu với tỉnh",
}

MODELS = {
    "baai/bge-m3": ("", ""),
    "cohere/embed-multilingual-v3.0": ("", ""),
    "google/gemini-embedding-001": ("", ""),
    "intfloat/multilingual-e5-large": ("passage: ", "query: "),
}


def embed(client: OpenAI, model: str, texts: list[str]) -> np.ndarray:
    out = []
    for i in range(0, len(texts), 64):
        resp = client.embeddings.create(model=model, input=texts[i : i + 64])
        out.extend(d.embedding for d in sorted(resp.data, key=lambda d: d.index))
    m = np.array(out, dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--models", nargs="*", default=list(MODELS))
    a = ap.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY") or sys.exit("Set OPENROUTER_API_KEY")
    with open(a.csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    phrases = [r["Idiom_Proverb"].strip() for r in rows]
    docs = [f"{r['Idiom_Proverb'].strip()}. {r['Meaning'].strip()}" for r in rows]
    targets = [phrases.index(t) for t in QUERIES.values()]
    client = OpenAI(api_key=key, base_url="https://openrouter.ai/api/v1")

    print("model | top-1 | top-5 | top-10")
    for model in a.models:
        doc_prefix, query_prefix = MODELS.get(model, ("", ""))
        try:
            d = embed(client, model, [doc_prefix + t for t in docs])
            q = embed(client, model, [query_prefix + t for t in QUERIES])
        except Exception as exc:
            print(f"{model} | error: {exc}")
            continue
        ranks = []
        for qi, target in enumerate(targets):
            order = np.argsort(-(d @ q[qi]))
            ranks.append(int(np.where(order == target)[0][0]) + 1)
        n = len(ranks)
        print(
            f"{model} | {sum(r == 1 for r in ranks)}/{n} | {sum(r <= 5 for r in ranks)}/{n}"
            f" | {sum(r <= 10 for r in ranks)}/{n}"
        )


if __name__ == "__main__":
    main()
