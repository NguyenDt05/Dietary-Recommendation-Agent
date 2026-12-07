"""Issue a new bearer token for an existing local user (operator access required)."""

import argparse
from pathlib import Path

from app.config import Settings
from app.db import Database


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user_id", type=int)
    parser.add_argument("--db", type=Path, default=Path(Settings().db_path))
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error("Database file does not exist")
    db = Database(str(args.db))
    try:
        if not db.get_user(args.user_id):
            parser.error("User does not exist")
        print(db.issue_user_token(args.user_id))
    finally:
        db.close()


if __name__ == "__main__":
    main()
