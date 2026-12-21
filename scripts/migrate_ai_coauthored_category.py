#!/usr/bin/env python3
"""Add publication-category columns to the `papers` table.

Adds:
  - publication_type (VARCHAR(30), NOT NULL, default 'ai_generated')
  - coauthor_responsibility_accepted_at (TIMESTAMP, nullable)
  - coauthor_bypass_eligible (BOOLEAN, nullable)
  - paper_human_authors.coauthor_confirmed_at (TIMESTAMP, nullable)
  - submission_screenings.coauthored_kept (BOOLEAN, NOT NULL, default FALSE)

Idempotent (ADD COLUMN IF NOT EXISTS). Run by hand against dev first, then prod.
It is intentionally NOT wired into init_db().

USAGE:
    ./venv/bin/python scripts/migrate_ai_coauthored_category.py
"""
import sys
from pathlib import Path

# Make the repo root importable when run as `python scripts/<name>.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from models.database import SessionLocal  # noqa: E402

STATEMENTS = [
    "ALTER TABLE papers ADD COLUMN IF NOT EXISTS publication_type VARCHAR(30) NOT NULL DEFAULT 'ai_generated';",
    "ALTER TABLE papers ADD COLUMN IF NOT EXISTS coauthor_responsibility_accepted_at TIMESTAMP;",
    "ALTER TABLE papers ADD COLUMN IF NOT EXISTS coauthor_bypass_eligible BOOLEAN;",
    "ALTER TABLE paper_human_authors ADD COLUMN IF NOT EXISTS coauthor_confirmed_at TIMESTAMP;",
    "ALTER TABLE submission_screenings ADD COLUMN IF NOT EXISTS coauthored_kept BOOLEAN NOT NULL DEFAULT FALSE;",
]


def main():
    db = SessionLocal()
    try:
        url = db.bind.url.render_as_string(hide_password=True)
        print(f"Target database: {url}")
        for stmt in STATEMENTS:
            db.execute(text(stmt))
            db.commit()
            print(f"OK: {stmt}")
    except Exception as e:
        db.rollback()
        print(f"FAILED: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
