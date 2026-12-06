import argparse

from app.config import get_settings
from app.db.database import SessionLocal
from app.db.seed import seed_demo_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Create fictional Infinity AI demo records.")
    parser.add_argument("--reset", action="store_true", help="replace only the marked demo organization")
    parser.add_argument("--confirm-demo-reset", action="store_true", help="explicitly confirm demo data reset")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        counts = seed_demo_data(db, get_settings(), reset=args.reset, confirm_reset=args.confirm_demo_reset)
    except Exception as exc:
        db.rollback()
        parser.error(str(exc))
    finally:
        db.close()
    for name, count in counts.items():
        print(f"{name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
