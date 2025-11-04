import enum

from sqlalchemy import Enum, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import BaseModel
from core.models.job_record import JobRecord
from core.models.user import User


class ActivityTypeEnum(enum.Enum):
    ANNOTATION = "annotation"
    VALIDATION = "validation"


class BillingRecord(BaseModel):
    id: Mapped[int] = mapped_column(primary_key=True)
    job_record_id: Mapped[int] = mapped_column(ForeignKey("jobrecord.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.tg_id"), nullable=False)
    activity_type: Mapped[ActivityTypeEnum] = mapped_column(
        Enum(ActivityTypeEnum, name="activity_type"),
        nullable=False,
    )
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False)

    job_record: Mapped["JobRecord"] = relationship(foreign_keys=[job_record_id])
    user: Mapped["User"] = relationship(foreign_keys=[user_id])
