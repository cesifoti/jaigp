#!/usr/bin/env python3
"""Insert the coauthor_endorsement_bypass_min_badge governance rule into an existing DB.

Idempotent single-row insert for databases where seed_governance.py has already
run (seed_governance_rules() only seeds an empty table). Mirrors how
daily_submission_limit was added.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from models.database import SessionLocal
from models.governance import GovernanceRule
import services.governance


def main():
    db = SessionLocal()
    try:
        url = db.bind.url.render_as_string(hide_password=True)
        print(f"Target database: {url}")
        slug = "coauthor_endorsement_bypass_min_badge"
        if db.query(GovernanceRule).filter(GovernanceRule.slug == slug).first():
            print("already present")
            return
        default = "bronze"
        rule = GovernanceRule(
            slug=slug,
            section="endorsement",
            title="Co-Author Endorsement Bypass (minimum badge)",
            description=(
                "Minimum badge a human co-author must hold for an AI Co-Authored paper "
                "to skip the endorsement step automatically, once it has cleared the AI screen."
            ),
            options_json=["any", "copper", "bronze", "silver", "gold"],
            default_value=default,
            active_value=default,
            is_votable=True,
            display_order=5,
        )
        db.add(rule)
        db.commit()
        services.governance.invalidate_cache()
        print(f"inserted {slug} (active_value={default})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
