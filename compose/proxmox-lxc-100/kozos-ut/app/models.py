"""The tables. The schema of record is app/migrations/*.sql; these classes
mirror it and must be changed together with a new migration.
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    username: Mapped[str] = mapped_column(String, unique=True)
    car: Mapped[str] = mapped_column(String, unique=True)   # 'petrol' | 'electric'
    password_hash: Mapped[str] = mapped_column(String)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[str | None] = mapped_column(String, nullable=True)


class Rate(Base):
    __tablename__ = "rate"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    from_month: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(String)   # Decimal as text
    set_by: Mapped[int] = mapped_column(ForeignKey("user.id"))
    set_at: Mapped[str] = mapped_column(String)


class Day(Base):
    __tablename__ = "day"
    date: Mapped[str] = mapped_column(String, primary_key=True)
    car: Mapped[str] = mapped_column(String)   # 'petrol' | 'electric' | 'none'
    updated_by: Mapped[int] = mapped_column(ForeignKey("user.id"))
    updated_at: Mapped[str] = mapped_column(String)


class Extra(Base):
    __tablename__ = "extra"
    id: Mapped[int] = mapped_column(primary_key=True)
    form_id: Mapped[str] = mapped_column(String, unique=True)
    date: Mapped[str] = mapped_column(String)
    amount_minor: Mapped[int] = mapped_column(Integer)
    owed_by: Mapped[int] = mapped_column(ForeignKey("user.id"))
    note: Mapped[str] = mapped_column(String)
    created_by: Mapped[int] = mapped_column(ForeignKey("user.id"))
    created_at: Mapped[str] = mapped_column(String)
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)


class Refuel(Base):
    __tablename__ = "refuel"
    id: Mapped[int] = mapped_column(primary_key=True)
    form_id: Mapped[str] = mapped_column(String, unique=True)
    date: Mapped[str] = mapped_column(String)
    odometer: Mapped[int] = mapped_column(Integer)
    millilitres: Mapped[int] = mapped_column(Integer)
    total_minor: Mapped[int] = mapped_column(Integer)
    is_full: Mapped[int] = mapped_column(Integer, default=1)
    skip: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String)
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)


class Settlement(Base):
    __tablename__ = "settlement"
    month: Mapped[str] = mapped_column(String, primary_key=True)
    balance_minor: Mapped[int] = mapped_column(Integer)
    petrol_days: Mapped[int] = mapped_column(Integer)
    petrol_day_minor: Mapped[int] = mapped_column(Integer)
    electric_days: Mapped[int] = mapped_column(Integer)
    electric_day_minor: Mapped[int] = mapped_column(Integer)
    extras_minor: Mapped[int] = mapped_column(Integer)
    prices_json: Mapped[str] = mapped_column(String)
    paid_by: Mapped[int] = mapped_column(ForeignKey("user.id"))
    paid_at: Mapped[str] = mapped_column(String)
