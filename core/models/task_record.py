from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import BaseModel


class TaskRecord(BaseModel):
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    organization_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    project_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    task_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    task_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    tracker_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
