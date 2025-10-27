from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import BaseModel
from core.models.user import user_project_association

if TYPE_CHECKING:
    from core.models.user import User


class Project(BaseModel):
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    tg_group_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    users: Mapped[list["User"]] = relationship(
        secondary=user_project_association,
        back_populates="projects",
    )
