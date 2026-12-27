import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database.connection import SessionLocal
from app.intelligence.repository import get_analysis_candidates


def describe_object(obj):
    """Display candidate information without exposing long content."""

    if isinstance(obj, dict):
        for key, value in obj.items():

            if hasattr(value, "__table__"):
                print(f"\n  {key}:")
                describe_object(value)

            elif isinstance(value, str):
                if len(value) > 250:
                    print(f"  {key}: [Content omitted: " f"{len(value)} characters]")
                else:
                    print(f"  {key}: {value}")

            else:
                print(f"  {key}: {value}")

        return

    if hasattr(obj, "__table__"):
        print(f"  {type(obj).__name__}")

        for column in obj.__table__.columns:
            value = getattr(obj, column.key, None)

            if isinstance(value, str) and len(value) > 250:
                value = f"[Content omitted: {len(value)} characters]"

            print(f"    {column.key}: {value}")

        return

    print(f"  {type(obj).__name__}: {obj}")


def main():
    db = SessionLocal()

    try:
        candidates = get_analysis_candidates(
            db,
            limit=200,
        )

        print("=" * 55)
        print("PENDING INTELLIGENCE ANALYSIS CANDIDATES")
        print("=" * 55)

        print(f"\nTotal candidates: {len(candidates)}")

        if not candidates:
            print("\nNo eligible candidates found.")
            print("A new or modified competitor page may be needed.")
            return

        for index, candidate in enumerate(candidates, start=1):
            print(f"\nCandidate {index}")
            print("-" * 40)

            objects = candidate if isinstance(candidate, tuple) else (candidate,)

            for obj in objects:
                describe_object(obj)

        print("\n" + "=" * 55)
        print("PREVIEW COMPLETE - NO DATA WAS MODIFIED")
        print("=" * 55)

    finally:
        db.close()


if __name__ == "__main__":
    main()
