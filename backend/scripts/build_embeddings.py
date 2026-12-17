"""
Compute the "similar meaning" vectors for idioms (run once after deploying,
and again after changing EMBEDDING_MODEL).

Usage (from backend/, with EMBEDDING_MODEL and LLM_API_KEY in .env):
  python scripts/build_embeddings.py          # idioms with no vector for this model
  python scripts/build_embeddings.py --all    # recompute every active idiom
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # backend/
sys.path.insert(0, str(ROOT))

from sqlalchemy import or_
from sqlalchemy.orm import undefer

from app.core.config import get_settings
from app.db.database import SessionLocal
from app.models import Idiom
from app.services import semantic_search


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--all", action="store_true", help="recompute every active idiom")
    parser.add_argument("--batch", type=int, default=64)
    args = parser.parse_args()

    settings = get_settings()
    if not semantic_search.enabled(settings):
        print("Set EMBEDDING_MODEL and LLM_API_KEY in backend/.env first", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        query = (
            db.query(Idiom).options(undefer(Idiom.embedding)).filter(Idiom.archived_at.is_(None))
        )
        if not args.all:
            query = query.filter(
                or_(
                    Idiom.embedding.is_(None),
                    Idiom.embedding_model.is_(None),
                    Idiom.embedding_model != settings.embedding_model,
                )
            )
        idioms = query.order_by(Idiom.id).all()
        print(f"{len(idioms)} idioms to embed with {settings.embedding_model}")
        done = 0
        for start in range(0, len(idioms), args.batch):
            done += semantic_search.refresh_idioms(db, idioms[start : start + args.batch], settings)
            print(f"  {done}/{len(idioms)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
