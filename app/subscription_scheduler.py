from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from app.database import SessionLocal
from app.models.subscription import Subscription
from app.models.user import User


def update_subscription_lifecycle():
    """Automatically activate and expire patient subscriptions."""

    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        # Find patients with active or scheduled subscriptions.
        patient_ids = db.scalars(
            select(Subscription.patient_id)
            .where(
                Subscription.status.in_(["active", "scheduled"]),
                Subscription.starts_at.is_not(None),
                Subscription.ends_at.is_not(None),
            )
            .distinct()
        ).all()

        for patient_id in patient_ids:

            # Lock the patient record to prevent conflicting updates.
            db.scalar(
                select(User)
                .where(User.id == patient_id)
                .with_for_update()
            )

            subscriptions = db.scalars(
                select(Subscription)
                .where(
                    Subscription.patient_id == patient_id,
                    Subscription.status.in_(["active", "scheduled"]),
                    Subscription.starts_at.is_not(None),
                    Subscription.ends_at.is_not(None),
                )
            ).all()

            for subscription in subscriptions:

                if subscription.ends_at <= now:
                    subscription.status = "expired"

                elif subscription.starts_at <= now:
                    subscription.status = "active"

                else:
                    subscription.status = "scheduled"

        db.commit()

        print(
            f"Subscription lifecycle checked successfully at {now.isoformat()}"
        )

    except Exception as error:
        db.rollback()
        print(f"Subscription lifecycle error: {error}")

    finally:
        db.close()


# Create the background scheduler.
scheduler = BackgroundScheduler(timezone="UTC")

scheduler.add_job(
    update_subscription_lifecycle,
    trigger="interval",
    minutes=1,
    id="subscription_lifecycle",
    replace_existing=True,
    max_instances=1,
    coalesce=True,
)