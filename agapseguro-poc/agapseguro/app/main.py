from typing import List

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db, redis_client
from app.embeddings import embed_text
from app.models import AuditLog, HistoricalEvent, Payout, Policy, Reading
from app.schemas import (
    PayoutOut,
    PolicyOut,
    ReadingIn,
    ReadingOut,
    TriggerCheckIn,
    TriggerCheckOut,
)

app = FastAPI(title="AgapSeguro PoC", version="0.1.0")

WATER_LEVEL_TIER_2_CM = 100.0  # ambiguous zone starts here
SIMILARITY_MATCH_THRESHOLD = 0.35  # cosine distance below this = "similar enough"


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


def log_audit(db: Session, event_type: str, details: str):
    db.add(AuditLog(event_type=event_type, details=details))
    db.commit()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/policies", response_model=List[PolicyOut])
def list_policies(db: Session = Depends(get_db)):
    return db.query(Policy).all()


@app.post("/api/ingest-reading", response_model=ReadingOut)
def ingest_reading(reading: ReadingIn, db: Session = Depends(get_db)):
    """Writes a sensor reading to PostgreSQL AND caches the latest value in
    Redis -- this is the polyglot persistence principle: one write, two
    stores, each serving a different access pattern (durable history vs.
    fast 'what's the current level right now' lookup)."""
    db_reading = Reading(
        barangay=reading.barangay,
        water_level_cm=reading.water_level_cm,
        rainfall_mm=reading.rainfall_mm,
    )
    db.add(db_reading)
    db.commit()
    db.refresh(db_reading)

    redis_client.set(f"latest_water_level:{reading.barangay}", reading.water_level_cm)
    redis_client.set(f"latest_rainfall:{reading.barangay}", reading.rainfall_mm)

    log_audit(
        db,
        "reading_ingested",
        f"barangay={reading.barangay} water_level_cm={reading.water_level_cm} "
        f"rainfall_mm={reading.rainfall_mm}",
    )
    return db_reading


@app.get("/api/latest-reading/{barangay}")
def latest_reading(barangay: str):
    """Fast path: read from Redis cache instead of hitting Postgres."""
    level = redis_client.get(f"latest_water_level:{barangay}")
    rainfall = redis_client.get(f"latest_rainfall:{barangay}")
    if level is None:
        raise HTTPException(status_code=404, detail="No readings cached for this barangay")
    return {
        "barangay": barangay,
        "water_level_cm": float(level),
        "rainfall_mm": float(rainfall) if rainfall else 0.0,
        "source": "redis_cache",
    }


@app.post("/api/evaluate-trigger", response_model=TriggerCheckOut)
def evaluate_trigger(payload: TriggerCheckIn, db: Session = Depends(get_db)):
    """The core PoC flow:
    1. Look up the policy + latest reading for the barangay (polyglot: Postgres + Redis)
    2. Check against the hard numeric threshold
    3. If ambiguous, embed the event description and run a pgvector similarity
       search against historical labeled events (AI component)
    4. If triggered, auto-create a payout + immutable audit log entry
    """
    policy = (
        db.query(Policy)
        .filter(Policy.barangay == payload.barangay, Policy.active.is_(True))
        .first()
    )
    if not policy:
        raise HTTPException(status_code=404, detail="No active policy for this barangay")

    cached_level = redis_client.get(f"latest_water_level:{payload.barangay}")
    if cached_level is None:
        raise HTTPException(
            status_code=400,
            detail="No readings ingested yet for this barangay -- call /api/ingest-reading first",
        )
    water_level = float(cached_level)

    threshold_breached = water_level >= policy.trigger_water_level_cm

    matched_similar_event = None
    similar_event_tier = None
    severity_tier = 0
    reasoning_parts = []

    if threshold_breached:
        severity_tier = 3
        reasoning_parts.append(
            f"Water level {water_level}cm crossed hard threshold "
            f"{policy.trigger_water_level_cm}cm -> automatic Tier 3 (severe)."
        )
    elif water_level >= WATER_LEVEL_TIER_2_CM:
        # Ambiguous zone: consult historical events via vector similarity search
        description = payload.event_description or (
            f"Water level {water_level}cm in {payload.barangay}, "
            f"rainfall context ongoing."
        )
        query_embedding = embed_text(description)

        nearest = (
            db.query(HistoricalEvent)
            .order_by(HistoricalEvent.embedding.cosine_distance(query_embedding))
            .first()
        )

        if nearest:
            distance = db.query(
                HistoricalEvent.embedding.cosine_distance(query_embedding)
            ).filter(HistoricalEvent.id == nearest.id).scalar()

            matched_similar_event = nearest.description
            similar_event_tier = nearest.severity_tier

            if distance is not None and distance <= SIMILARITY_MATCH_THRESHOLD:
                severity_tier = nearest.severity_tier
                reasoning_parts.append(
                    f"Water level {water_level}cm is in the ambiguous zone. "
                    f"Nearest historical event (cosine distance={distance:.3f}): "
                    f"'{nearest.description}' -> tier {nearest.severity_tier} adopted."
                )
            else:
                severity_tier = 1
                reasoning_parts.append(
                    f"Water level {water_level}cm is in the ambiguous zone but no "
                    f"sufficiently similar historical event was found "
                    f"(nearest distance={distance:.3f}) -> defaulted to Tier 1 (minor)."
                )
        else:
            severity_tier = 1
            reasoning_parts.append(
                "Ambiguous zone with no historical events seeded -> defaulted to Tier 1."
            )
    else:
        reasoning_parts.append(
            f"Water level {water_level}cm below all thresholds -> no action taken."
        )

    payout_created = False
    payout_amount = None

    if severity_tier >= 1:
        tier_multiplier = {1: 0.25, 2: 0.6, 3: 1.0}.get(severity_tier, 0)
        payout_amount = round(policy.coverage_amount * tier_multiplier, 2)

        payout = Payout(
            policy_id=policy.id,
            amount=payout_amount,
            severity_tier=severity_tier,
            trigger_reason=" ".join(reasoning_parts),
        )
        db.add(payout)
        db.commit()
        payout_created = True

        log_audit(
            db,
            "payout_triggered",
            f"policy_id={policy.id} barangay={payload.barangay} tier={severity_tier} "
            f"amount={payout_amount} reasoning={' '.join(reasoning_parts)}",
        )
    else:
        log_audit(
            db,
            "trigger_evaluated_no_payout",
            f"barangay={payload.barangay} water_level={water_level} "
            f"reasoning={' '.join(reasoning_parts)}",
        )

    return TriggerCheckOut(
        barangay=payload.barangay,
        latest_water_level_cm=water_level,
        threshold_breached=threshold_breached,
        matched_similar_event=matched_similar_event,
        similar_event_tier=similar_event_tier,
        severity_tier=severity_tier,
        payout_created=payout_created,
        payout_amount=payout_amount,
        reasoning=" ".join(reasoning_parts),
    )


@app.get("/api/payouts", response_model=List[PayoutOut])
def list_payouts(db: Session = Depends(get_db)):
    return db.query(Payout).order_by(desc(Payout.created_at)).all()


@app.get("/api/audit-log")
def get_audit_log(db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(50).all()
    return [
        {"id": l.id, "event_type": l.event_type, "details": l.details, "created_at": l.created_at}
        for l in logs
    ]
