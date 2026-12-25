"""One-time administrator utility to claim or revert pre-authentication legacy Stratwise records."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.models import Analysis, Business, ChatConversation, LegacyClaimBatch, User, now


def main():
    parser = argparse.ArgumentParser(description="Claim or revert pre-auth Stratwise records.")
    parser.add_argument("action", choices=["status", "claim", "revert"])
    parser.add_argument("--email", help="Target owner account email (required for claim/revert).")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.action == "status":
            print(
                {
                    "unclaimed_businesses": db.query(Business).filter(Business.owner_id.is_(None)).count(),
                    "unclaimed_analyses": db.query(Analysis).filter(Analysis.owner_id.is_(None)).count(),
                    "unclaimed_conversations": db.query(ChatConversation).filter(ChatConversation.owner_id.is_(None)).count(),
                }
            )
            return

        if not args.email:
            raise SystemExit("--email is required for claim or revert")
        user = db.query(User).filter_by(email=args.email.strip().lower()).first()
        if not user:
            raise SystemExit(f"User not found: {args.email}")

        if args.action == "claim":
            businesses = db.query(Business).filter(Business.owner_id.is_(None)).all()
            analyses = db.query(Analysis).filter(Analysis.owner_id.is_(None)).all()
            conversations = db.query(ChatConversation).filter(ChatConversation.owner_id.is_(None)).all()
            if not (businesses or analyses or conversations):
                print("No unclaimed legacy records found.")
                return
            for b in businesses:
                b.owner_id = user.id
            for a in analyses:
                a.owner_id = user.id
            for c in conversations:
                c.owner_id = user.id
            batch = LegacyClaimBatch(
                claimed_by_user_id=user.id,
                business_ids=[b.id for b in businesses],
                analysis_ids=[a.id for a in analyses],
                conversation_ids=[c.id for c in conversations],
            )
            db.add(batch)
            db.commit()
            print(f"Claimed batch #{batch.id}: {len(businesses)} businesses, {len(analyses)} analyses, {len(conversations)} conversations.")
        elif args.action == "revert":
            batch = (
                db.query(LegacyClaimBatch)
                .filter(LegacyClaimBatch.claimed_by_user_id == user.id, LegacyClaimBatch.reverted_at.is_(None))
                .order_by(LegacyClaimBatch.id.desc())
                .first()
            )
            if not batch:
                print("No active claim batch found to revert.")
                return
            for bid in batch.business_ids or []:
                b = db.get(Business, bid)
                if b and b.owner_id == user.id:
                    b.owner_id = None
            for aid in batch.analysis_ids or []:
                a = db.get(Analysis, aid)
                if a and a.owner_id == user.id:
                    a.owner_id = None
            for cid in batch.conversation_ids or []:
                c = db.get(ChatConversation, cid)
                if c and c.owner_id == user.id:
                    c.owner_id = None
            batch.reverted_at = now()
            db.commit()
            print(f"Reverted claim batch #{batch.id}.")


if __name__ == "__main__":
    main()
