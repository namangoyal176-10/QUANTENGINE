"""Persistence and transaction boundary for isolated workspaces."""

import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String, create_engine, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

ROOT = Path(__file__).resolve().parents[3]
DATABASE_URL = os.getenv("QUANTENGINE_DATABASE_URL", f"sqlite:///{ROOT / 'quantengine.db'}")

if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password: Mapped[str | None] = mapped_column(String(255))
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    admin: Mapped[bool] = mapped_column(Boolean, default=False)
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)
    watchlist: Mapped[list] = mapped_column(JSON, default=list)
    starting_cash: Mapped[int] = mapped_column(BigInteger, default=10_000_000)
    cash: Mapped[int] = mapped_column(BigInteger, default=10_000_000)


class LoginSession(Base):
    __tablename__ = "sessions"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int] = mapped_column(BigInteger, index=True)


class Position(Base):
    __tablename__ = "positions"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    shares: Mapped[int] = mapped_column(Integer)
    basis: Mapped[int] = mapped_column(BigInteger)


class Fill(Base):
    __tablename__ = "paper_fills"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(36), primary_key=True)
    created: Mapped[int] = mapped_column(BigInteger, index=True)
    order: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    cash_delta: Mapped[int] = mapped_column(BigInteger)
    realized: Mapped[int] = mapped_column(BigInteger)


class PaperCursor(Base):
    __tablename__ = "paper_cursors"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    index: Mapped[int] = mapped_column(Integer)


class PaperIntent(Base):
    __tablename__ = "paper_intents"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(36), primary_key=True)
    created: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(12))
    order: Mapped[dict] = mapped_column(JSON)
    reservation: Mapped[int] = mapped_column(BigInteger)


class Replay(Base):
    __tablename__ = "replays"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20))
    seed: Mapped[str] = mapped_column(String(32))
    authorized_observations: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cursor: Mapped[int] = mapped_column(Integer)
    first: Mapped[int] = mapped_column(Integer)
    stop: Mapped[int] = mapped_column(Integer)
    cash: Mapped[int] = mapped_column(BigInteger)
    shares: Mapped[int] = mapped_column(Integer)
    events: Mapped[list] = mapped_column(JSON)
    pending: Mapped[dict | None] = mapped_column(JSON, nullable=True)


def make_engine(url):
    sqlite = url.startswith("sqlite")
    engine = create_engine(url, pool_pre_ping=True, connect_args={"timeout": 15} if sqlite else {})
    if sqlite:

        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys = ON")

    return engine


engine = make_engine(DATABASE_URL)


@contextmanager
def transaction(engine, *, write=False):
    with Session(engine, expire_on_commit=False) as db, db.begin():
        if write and engine.dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield db


def find_account(db, account_id, *, write=False):
    query = select(Account).where(Account.id == account_id)
    return db.scalar(query.with_for_update() if write else query)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int] = mapped_column(BigInteger)


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"
    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    result: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(BigInteger)


class MarketInstrument(Base):
    __tablename__ = "market_instruments"
    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(220))
    sector: Mapped[str] = mapped_column(String(50), index=True)
    instrument_key: Mapped[str] = mapped_column(String(120), unique=True)
    exchange: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(12))
    index_memberships: Mapped[list | None] = mapped_column(JSON, nullable=True)
    synced_at: Mapped[int] = mapped_column(BigInteger)


class HistoricalImport(Base):
    __tablename__ = "historical_imports"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    source: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(64))
    rows: Mapped[list] = mapped_column(JSON)
    quality: Mapped[dict] = mapped_column(JSON)
    synced_at: Mapped[int] = mapped_column(BigInteger)


class ProviderCheck(Base):
    __tablename__ = "provider_checks"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    checked_at: Mapped[int] = mapped_column(BigInteger)
    success_at: Mapped[int | None] = mapped_column(BigInteger)
    detail: Mapped[str | None] = mapped_column(String(250))


class WorkspaceEvaluation(Base):
    __tablename__ = "workspace_evaluations"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    result: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(BigInteger)


class ShadowForecast(Base):
    __tablename__ = "shadow_forecasts"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    forecast_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    outcome: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created: Mapped[int] = mapped_column(BigInteger)


class LiveMarketState(Base):
    __tablename__ = "live_market_state"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    channel: Mapped[str] = mapped_column(String(20), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    updated: Mapped[int] = mapped_column(BigInteger)


class EmailVerification(Base):
    __tablename__ = "email_verifications"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)


class OAuthIdentity(Base):
    __tablename__ = "oauth_identities"
    provider: Mapped[str] = mapped_column(String(12), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)


class OAuthAttempt(Base):
    __tablename__ = "oauth_attempts"
    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(12))
    verifier: Mapped[str] = mapped_column(String(64))
    expires: Mapped[int] = mapped_column(BigInteger)


class SavedStrategy(Base):
    __tablename__ = "saved_strategies"
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    parameters: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(BigInteger)
