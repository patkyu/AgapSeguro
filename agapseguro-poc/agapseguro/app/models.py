from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base

EMBEDDING_DIM = 64


class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    holder_name = Column(String, nullable=False)
    barangay = Column(String, nullable=False)
    coverage_amount = Column(Float, nullable=False)
    trigger_water_level_cm = Column(Float, nullable=False, default=150.0)
    active = Column(Boolean, default=True)

    payouts = relationship("Payout", back_populates="policy")


class Reading(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, index=True)
    barangay = Column(String, nullable=False, index=True)
    water_level_cm = Column(Float, nullable=False)
    rainfall_mm = Column(Float, default=0.0)
    recorded_at = Column(DateTime, default=datetime.utcnow)


class HistoricalEvent(Base):
    """Seed data: past labeled disaster events used for similarity search."""

    __tablename__ = "historical_events"

    id = Column(Integer, primary_key=True, index=True)
    description = Column(Text, nullable=False)
    severity_tier = Column(Integer, nullable=False)  # 1 = minor, 2 = moderate, 3 = severe
    resulted_in_payout = Column(Boolean, default=False)
    embedding = Column(Vector(EMBEDDING_DIM))


class Payout(Base):
    __tablename__ = "payouts"

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=False)
    amount = Column(Float, nullable=False)
    severity_tier = Column(Integer, nullable=False)
    trigger_reason = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    policy = relationship("Policy", back_populates="payouts")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String, nullable=False)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
