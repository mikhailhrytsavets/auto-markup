import enum

from sqlalchemy import BigInteger, Enum, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import BaseModel
from core.models.task_record import TaskRecord
from core.models.user import User


class JobStatusEnum(enum.Enum):
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    CLOSED_BY_VALIDATOR = "closed_by_validator"


class JobRecord(BaseModel):
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("taskrecord.id"), nullable=False)
    annotator_id: Mapped[int] = mapped_column(ForeignKey("user.tg_id"), nullable=False)
    validator_id: Mapped[int | None] = mapped_column(ForeignKey("user.tg_id"), nullable=True)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[JobStatusEnum] = mapped_column(
        Enum(JobStatusEnum, name="job_status"),
        nullable=False,
        default=JobStatusEnum.IN_PROGRESS,
    )

    task: Mapped["TaskRecord"] = relationship(foreign_keys=[task_id])
    annotator: Mapped["User"] = relationship(foreign_keys=[annotator_id])
    validator: Mapped["User"] = relationship(foreign_keys=[validator_id])
