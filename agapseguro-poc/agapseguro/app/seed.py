"""
Run once after the containers are up:

    docker compose exec api python -m app.seed

Creates:
  - 3 sample policies (one per barangay)
  - 6 historical labeled events with embeddings, for the similarity search demo
"""

from app.database import Base, SessionLocal, engine
from app.embeddings import embed_text
from app.models import HistoricalEvent, Policy

SAMPLE_POLICIES = [
    dict(
        holder_name="Marisol Bautista",
        barangay="Brgy. Malanday",
        coverage_amount=50000.0,
        trigger_water_level_cm=150.0,
    ),
    dict(
        holder_name="Roberto Cruz",
        barangay="Brgy. Kalawaan",
        coverage_amount=75000.0,
        trigger_water_level_cm=150.0,
    ),
    dict(
        holder_name="Lourdes Santiago",
        barangay="Brgy. Sto. Nino",
        coverage_amount=60000.0,
        trigger_water_level_cm=150.0,
    ),
]

HISTORICAL_EVENTS = [
    dict(
        description="Sudden overnight rise in water level after continuous heavy rainfall, "
        "roads impassable, several homes flooded up to waist height",
        severity_tier=3,
        resulted_in_payout=True,
    ),
    dict(
        description="Moderate rainfall over several hours, water level rose gradually, "
        "minor street flooding, no reported home damage",
        severity_tier=1,
        resulted_in_payout=False,
    ),
    dict(
        description="Prolonged rainfall over two days, water level crept up slowly but "
        "steadily, eventually reaching ankle-to-knee height in low-lying areas",
        severity_tier=2,
        resulted_in_payout=True,
    ),
    dict(
        description="Brief intense downpour then quick recession, water level spiked "
        "then dropped within the hour, no significant flooding reported",
        severity_tier=1,
        resulted_in_payout=False,
    ),
    dict(
        description="Typhoon-driven rainfall with sustained high water level for over 12 "
        "hours, widespread flooding, evacuation of low-lying households",
        severity_tier=3,
        resulted_in_payout=True,
    ),
    dict(
        description="Steady moderate rain, water level rose to knee height in some streets, "
        "isolated household flooding reported",
        severity_tier=2,
        resulted_in_payout=True,
    ),
]


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Policy).count() == 0:
            for p in SAMPLE_POLICIES:
                db.add(Policy(**p))
            print(f"Seeded {len(SAMPLE_POLICIES)} policies.")
        else:
            print("Policies already seeded, skipping.")

        if db.query(HistoricalEvent).count() == 0:
            for e in HISTORICAL_EVENTS:
                embedding = embed_text(e["description"])
                db.add(HistoricalEvent(**e, embedding=embedding))
            print(f"Seeded {len(HISTORICAL_EVENTS)} historical events.")
        else:
            print("Historical events already seeded, skipping.")

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
