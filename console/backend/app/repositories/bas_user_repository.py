from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.bas_user import BasUser


class BasUserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_username(self, username: str) -> BasUser | None:
        return self.session.scalar(select(BasUser).where(BasUser.username == username))

    def create(self, username: str, password_hash: str, role: str = "operator") -> BasUser:
        row = BasUser(username=username, password_hash=password_hash, role=role)
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def update_password(self, user: BasUser, password_hash: str) -> None:
        user.password_hash = password_hash
        self.session.commit()

    def touch_login(self, user: BasUser) -> None:
        user.last_login_at = utcnow()
        self.session.commit()
