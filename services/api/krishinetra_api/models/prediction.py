"""Versioned disease/pest prediction records; inference is implemented elsewhere."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from krishinetra_api.db.base import Base

if TYPE_CHECKING:
    from krishinetra_api.models.report import Report


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("task IN ('disease', 'pest')", name="task"),
        CheckConstraint("status IN ('completed', 'failed')", name="status"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="confidence_range",
        ),
        CheckConstraint(
            "status != 'completed' OR (class_label IS NOT NULL AND confidence IS NOT NULL)",
            name="completed_has_result",
        ),
        UniqueConstraint(
            "report_id", "task", "model_name", "model_version", name="uq_predictions_model_run"
        ),
        Index("ix_predictions_report_created_at", "report_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    report_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.reports.id", ondelete="RESTRICT"), nullable=False
    )
    task: Mapped[str] = mapped_column(String(12), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    class_label: Mapped[str | None] = mapped_column(String(120))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    result_payload: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    report: Mapped[Report] = relationship(back_populates="predictions")
