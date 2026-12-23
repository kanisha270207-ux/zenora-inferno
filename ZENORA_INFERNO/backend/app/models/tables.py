"""Relational schema. Works on PostgreSQL and SQLite."""
import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, LargeBinary, String, Text, TypeDecorator, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class UTC(TypeDecorator):
    """Timezone-aware datetimes on every backend (SQLite drops the offset)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(timezone.utc) if value else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def pk():
    return mapped_column(String(32), primary_key=True, default=new_id)


def fk(target: str, ondelete: str = "CASCADE", **kw):
    return mapped_column(String(32), ForeignKey(target, ondelete=ondelete), index=True, **kw)


class Organisation(Base):
    __tablename__ = "organisations"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(160))
    owner_id: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk()
    firebase_uid: Mapped[str] = mapped_column(String(128), unique=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)  # stored lower case
    full_name: Mapped[str] = mapped_column(String(160), default="")
    photo_url: Mapped[Optional[str]] = mapped_column(Text)  # a link, or a small uploaded picture as a data URL
    job_title: Mapped[str] = mapped_column(String(120), default="", server_default="")
    institution: Mapped[str] = mapped_column(String(160), default="", server_default="")
    location: Mapped[str] = mapped_column(String(120), default="", server_default="")
    bio: Mapped[str] = mapped_column(String(500), default="", server_default="")
    auth_provider: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[Optional[str]] = mapped_column(String(200))  # built-in accounts only; scrypt, never plain text
    account_type: Mapped[str] = mapped_column(String(20), default="individual")
    onboarded: Mapped[bool] = mapped_column(default=False)
    disabled: Mapped[bool] = mapped_column(default=False)
    organisation_id: Mapped[Optional[str]] = fk("organisations.id", "SET NULL", nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)
    last_login_at: Mapped[datetime] = mapped_column(UTC, default=now)
    organisation: Mapped[Optional[Organisation]] = relationship(lazy="joined")


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)
    expires_at: Mapped[datetime] = mapped_column(UTC)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTC)
    user: Mapped[User] = relationship(lazy="joined")


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (UniqueConstraint("organisation_id", "email"),)
    id: Mapped[str] = pk()
    organisation_id: Mapped[str] = fk("organisations.id")
    email: Mapped[str] = mapped_column(String(320), index=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)
    organisation: Mapped[Organisation] = relationship(lazy="joined")


class DatasetSource(Base):
    __tablename__ = "dataset_sources"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    licence: Mapped[str] = mapped_column(Text)
    access: Mapped[str] = mapped_column(Text)
    coverage: Mapped[str] = mapped_column(Text)
    update_frequency: Mapped[str] = mapped_column(Text)
    variables: Mapped[list] = mapped_column(JSON)
    acquisition: Mapped[str] = mapped_column(String(20))  # bundled | download | upload


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[str] = pk()
    owner_id: Mapped[Optional[str]] = fk("users.id", nullable=True)  # null = shared system dataset
    source_key: Mapped[Optional[str]] = mapped_column(ForeignKey("dataset_sources.key"))
    name: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(200), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    licence: Mapped[str] = mapped_column(Text, default="Not stated")
    provenance: Mapped[str] = mapped_column(String(20))  # observed | processed | synthetic
    kind: Mapped[str] = mapped_column(String(20), default="unknown")  # fire_points | labelled | environmental | raster
    file_format: Mapped[str] = mapped_column(String(20), default="")
    raw_path: Mapped[str] = mapped_column(String(500))
    raw_sha256: Mapped[str] = mapped_column(String(64))
    processed_path: Mapped[Optional[str]] = mapped_column(String(500))
    processed_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded | ready | failed
    row_count: Mapped[int] = mapped_column(default=0)
    variables: Mapped[list] = mapped_column(JSON, default=list)
    bounds: Mapped[Optional[Any]] = mapped_column(JSON)  # [south, west, north, east]
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    quality: Mapped[Optional[Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class ProcessingJob(Base):
    """One tracked stage. Stages of the same run share run_id."""
    __tablename__ = "processing_jobs"
    id: Mapped[str] = pk()
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    user_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    dataset_id: Mapped[Optional[str]] = fk("datasets.id", nullable=True)
    position: Mapped[int]
    stage: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|running|succeeded|failed|skipped
    started_at: Mapped[Optional[datetime]] = mapped_column(UTC)
    finished_at: Mapped[Optional[datetime]] = mapped_column(UTC)
    input_ref: Mapped[str] = mapped_column(String(500), default="")
    output_ref: Mapped[str] = mapped_column(String(500), default="")
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[Optional[str]] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class FireRecord(Base):
    __tablename__ = "fire_records"
    __table_args__ = (Index("ix_fire_place", "latitude", "longitude"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = fk("datasets.id")
    latitude: Mapped[float]
    longitude: Mapped[float]
    occurred_on: Mapped[Optional[date]] = mapped_column(Date, index=True)
    size_ha: Mapped[Optional[float]]
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)


class EnvironmentalRecord(Base):
    __tablename__ = "environmental_records"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = fk("datasets.id")
    latitude: Mapped[float]
    longitude: Mapped[float]
    observed_on: Mapped[Optional[date]] = mapped_column(Date)
    temperature: Mapped[Optional[float]]
    relative_humidity: Mapped[Optional[float]]
    wind_speed: Mapped[Optional[float]]
    wind_direction: Mapped[Optional[float]]
    rainfall: Mapped[Optional[float]]
    vegetation_density: Mapped[Optional[float]]
    vegetation_type: Mapped[Optional[str]] = mapped_column(String(40))
    elevation: Mapped[Optional[float]]
    slope: Mapped[Optional[float]]
    fuel_moisture: Mapped[Optional[float]]


class Landscape(Base):
    """Terrain and vegetation for one 64 x 64 simulation area."""
    __tablename__ = "landscapes"
    id: Mapped[str] = pk()
    owner_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    name: Mapped[str] = mapped_column(String(160))
    latitude: Mapped[float]
    longitude: Mapped[float]
    provenance: Mapped[dict] = mapped_column(JSON)  # layer -> synthetic | observed + source
    seed: Mapped[Optional[int]]
    arrays: Mapped[bytes] = mapped_column(LargeBinary)  # compressed npz
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[str] = pk()
    owner_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    dataset_id: Mapped[str] = fk("datasets.id")
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    version: Mapped[int]
    algorithm: Mapped[str] = mapped_column(String(60))
    features: Mapped[list] = mapped_column(JSON)
    params: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    data_provenance: Mapped[str] = mapped_column(String(20))
    artifact_path: Mapped[str] = mapped_column(String(500))
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[str] = pk()
    user_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    model_id: Mapped[str] = fk("model_versions.id")
    scope: Mapped[str] = mapped_column(String(20))  # landscape | region
    landscape_id: Mapped[Optional[str]] = fk("landscapes.id", nullable=True)
    dataset_id: Mapped[Optional[str]] = fk("datasets.id", nullable=True)
    inputs: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class SimulationConfiguration(Base):
    __tablename__ = "simulation_configurations"
    id: Mapped[str] = pk()
    landscape_id: Mapped[str] = fk("landscapes.id")
    parameters: Mapped[dict] = mapped_column(JSON)
    strategy: Mapped[str] = mapped_column(String(30))
    resources: Mapped[list] = mapped_column(JSON, default=list)
    prediction_id: Mapped[Optional[str]] = fk("predictions.id", "SET NULL", nullable=True)


class Simulation(Base):
    __tablename__ = "simulations"
    id: Mapped[str] = pk()
    user_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    configuration_id: Mapped[str] = fk("simulation_configurations.id")
    name: Mapped[str] = mapped_column(String(160))
    seed: Mapped[int]
    engine_version: Mapped[str] = mapped_column(String(20))
    metrics: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)
    configuration: Mapped[SimulationConfiguration] = relationship(lazy="joined")


class SimulationOutput(Base):
    __tablename__ = "simulation_outputs"
    simulation_id: Mapped[str] = mapped_column(ForeignKey("simulations.id", ondelete="CASCADE"), primary_key=True)
    arrays: Mapped[bytes] = mapped_column(LargeBinary)
    series: Mapped[dict] = mapped_column(JSON)
    agent_tracks: Mapped[list] = mapped_column(JSON, default=list)


class Resource(Base):
    __tablename__ = "resources"
    id: Mapped[str] = pk()
    owner_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    row: Mapped[int]
    col: Mapped[int]
    capacity: Mapped[int]
    speed: Mapped[float]
    available: Mapped[bool] = mapped_column(default=True)


class Allocation(Base):
    __tablename__ = "allocations"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    simulation_id: Mapped[str] = fk("simulations.id")
    step: Mapped[int]
    agent: Mapped[str] = mapped_column(String(80))
    zone: Mapped[int]
    explanation: Mapped[dict] = mapped_column(JSON)


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = pk()
    user_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    organisation_id: Mapped[Optional[str]] = fk("organisations.id", "SET NULL", nullable=True)  # set when shared
    landscape_id: Mapped[str] = fk("landscapes.id")
    name: Mapped[str] = mapped_column(String(160))
    notes: Mapped[str] = mapped_column(Text, default="")
    configuration: Mapped[dict] = mapped_column(JSON)
    results: Mapped[dict] = mapped_column(JSON)
    engine_version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = pk()
    user_id: Mapped[Optional[str]] = fk("users.id", nullable=True)
    organisation_id: Mapped[Optional[str]] = fk("organisations.id", "SET NULL", nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(20))  # simulation | experiment | model
    subject_id: Mapped[str] = mapped_column(String(32))
    markdown: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    title: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = fk("conversations.id")
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    engine: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[str]] = fk("users.id", "SET NULL", nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(200), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTC, default=now)
