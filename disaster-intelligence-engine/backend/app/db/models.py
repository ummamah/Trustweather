"""Database schema for the TrustWeather shared data contract.

Field names mirror the contract in CLAUDE.md as closely as a relational schema
allows. Where the contract nests an object (``location``, ``media``,
``classification``), this schema either flattens it into columns on ``items``
or splits it into a child table, so the columns stay queryable and indexable.

Allowed values for the short "enum-like" strings are declared as tuples below
and enforced with CHECK constraints. They are plain strings rather than native
PostgreSQL ENUM types because adding a new source type in a later phase would
otherwise need an ALTER TYPE migration. See docs/decisions.md (D-005).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# --------------------------------------------------------------------------
# Allowed values (kept in sync with the shared contract)
# --------------------------------------------------------------------------

SOURCE_TYPES = (
    "imd_warning",
    "sachet_alert",
    "open_meteo",
    "gdacs_event",
    "gdelt_news",
    "usgs_quake",
    "social_replay",
    "citizen_report",
)

LOCATION_METHODS = ("gps", "text_extraction", "source_metadata", "none")

MEDIA_TYPES = ("image", "video", "audio")

CLASSIFICATION_KINDS = ("text", "image")

TRUST_VERDICTS = ("trusted", "suspicious", "fake")

INCIDENT_TYPES = (
    "flood",
    "heavy_rain",
    "cyclone",
    "landslide",
    "heatwave",
    "earthquake",
    "other",
)

SOURCE_HEALTH = ("ok", "degraded", "failing", "unknown")

# SRID 4326 = WGS84 lat/lon, which is what every one of our sources emits.
SRID = 4326


def _in_check(column: str, allowed: tuple[str, ...]) -> str:
    values = ", ".join(f"'{v}'" for v in allowed)
    return f"{column} IN ({values})"


class Base(DeclarativeBase):
    pass


# --------------------------------------------------------------------------
# Geography reference tables (populated from data/geo/INDIA_DISTRICTS.geojson)
# --------------------------------------------------------------------------


class State(Base):
    """One row per state / UT. Target is 36 (28 states + 8 UTs).

    Geometry is derived by dissolving district polygons on the state field.
    """

    __tablename__ = "states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Canonical name we use everywhere in the app and the dashboard.
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    # Census/LGD-style short code where we have one.
    code: Mapped[str | None] = mapped_column(String(8))
    is_union_territory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=SRID), nullable=True)
    centroid_lat: Mapped[float | None] = mapped_column(Float)
    centroid_lon: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    districts: Mapped[list[District]] = relationship(back_populates="state")
    aliases: Mapped[list[StateNameAlias]] = relationship(back_populates="state")


class District(Base):
    """One row per district polygon in the supplied GeoJSON (820 features).

    ``centroid_lat`` / ``centroid_lon`` are the points Open-Meteo is polled at,
    which is why every district carries its state: rainfall aggregates up to the
    state without any runtime point-in-polygon work.
    """

    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    # Exact spelling as it appears in the GeoJSON, kept for traceability.
    source_name: Mapped[str | None] = mapped_column(String(120))
    state_id: Mapped[int] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), nullable=False, index=True
    )
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=SRID), nullable=True)
    centroid_lat: Mapped[float | None] = mapped_column(Float)
    centroid_lon: Mapped[float | None] = mapped_column(Float)

    state: Mapped[State] = relationship(back_populates="districts")

    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_district_state_name"),)


class StateNameAlias(Base):
    """Spelling-variant table: maps whatever a feed calls a state to our canonical row.

    Feeds disagree constantly ("Orissa" vs "Odisha", "NCT of Delhi" vs "Delhi",
    "Dadra & Nagar Haveli & Daman & Diu" vs the pre-2020 pair). Every alias is
    marked ``verified`` only after a human has checked it.
    """

    __tablename__ = "state_name_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alias: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    # Lowercased, punctuation-stripped form used for lookups.
    alias_normalised: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    state_id: Mapped[int] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Which feed this spelling was seen in, e.g. "imd_cap", "gdacs".
    seen_in: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    state: Mapped[State] = relationship(back_populates="aliases")


# --------------------------------------------------------------------------
# Ingested items (the shared contract)
# --------------------------------------------------------------------------


class Item(Base):
    """One ingested piece of information from any source."""

    __tablename__ = "items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    # The source's own stable id (CAP <identifier>, GDACS eventid, tweet id...).
    # Paired with source_name this makes re-fetching a feed idempotent: a repeat
    # of the same alert updates rather than duplicating.
    source_uid: Mapped[str | None] = mapped_column(String(256))

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    event_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )

    text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="unknown"
    )

    # --- contract "location" object, flattened ---
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    geom = mapped_column(Geometry("POINT", srid=SRID), nullable=True)
    state: Mapped[str | None] = mapped_column(String(80), index=True)
    district: Mapped[str | None] = mapped_column(String(120))
    location_method: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="none"
    )

    # --- provenance flags (hard rule: replayed/mock data must be labelled) ---
    is_mock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false", index=True
    )
    is_replay: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false", index=True
    )
    # True when fetched from a historical backfill rather than a live poll.
    is_backfill: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    # Verbatim source payload, so a parser bug can be re-run without re-fetching.
    raw: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")

    # --- added by my pipeline (Phase 5) ---
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items.id", ondelete="SET NULL"), index=True
    )
    cluster_id: Mapped[str | None] = mapped_column(String(64), index=True)

    # Link back to the archived response this item was parsed out of.
    archive_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("raw_archive.id", ondelete="SET NULL")
    )

    media: Mapped[list[ItemMedia]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )
    classifications: Mapped[list[Classification]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )
    trust_result: Mapped[TrustResult | None] = relationship(
        back_populates="item", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        # Postgres treats NULLs as distinct in a UNIQUE constraint, which is
        # what we want: items with no natural key (citizen reports, replayed
        # tweets) never collide, while a re-fetched CAP alert does.
        UniqueConstraint("source_name", "source_uid", name="uq_item_source_uid"),
        CheckConstraint(_in_check("source_type", SOURCE_TYPES), name="ck_item_source_type"),
        CheckConstraint(
            _in_check("location_method", LOCATION_METHODS), name="ck_item_loc_method"
        ),
        # Dashboard's hottest query: recent items for one state.
        Index("ix_items_state_received", "state", "received_at"),
        # No manual GiST index on `geom` here: GeoAlchemy2 already emits
        # idx_items_geom automatically for every Geometry column. Declaring one
        # as well produced two identical indexes on our highest-write table.
    )


class ItemMedia(Base):
    """Attached image/video/audio. ``sha256`` is the handover key to Person A."""

    __tablename__ = "item_media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    media_type: Mapped[str] = mapped_column(String(16), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    # Perceptual hash for near-duplicate image detection (Phase 5).
    phash: Mapped[str | None] = mapped_column(String(64), index=True)
    local_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    item: Mapped[Item] = relationship(back_populates="media")

    __table_args__ = (
        CheckConstraint(_in_check("media_type", MEDIA_TYPES), name="ck_media_type"),
    )


class Classification(Base):
    """ML output. ``kind`` separates the text model from the image model so both
    can be stored against the same item without extra tables."""

    __tablename__ = "classifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # Exact model + version that produced this, so results.md stays reproducible.
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    item: Mapped[Item] = relationship(back_populates="classifications")

    __table_args__ = (
        UniqueConstraint("item_id", "kind", "model", name="uq_classification_item_kind_model"),
        CheckConstraint(_in_check("kind", CLASSIFICATION_KINDS), name="ck_classification_kind"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_classification_conf"),
    )


class TrustResult(Base):
    """Person A's verdict. We only store it - we never compute it."""

    __tablename__ = "trust_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    trust_score: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    # True while Person A's real engine is not wired up yet.
    is_stub: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    item: Mapped[Item] = relationship(back_populates="trust_result")

    __table_args__ = (
        CheckConstraint(_in_check("verdict", TRUST_VERDICTS), name="ck_trust_verdict"),
        CheckConstraint("trust_score >= 0 AND trust_score <= 100", name="ck_trust_score"),
    )


# --------------------------------------------------------------------------
# Incidents (my output to the fusion layer and dashboard)
# --------------------------------------------------------------------------


class Incident(Base):
    """An aggregated real-world event with a confidence score (Phase 6)."""

    __tablename__ = "incidents"

    incident_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district: Mapped[str | None] = mapped_column(String(120))
    centroid_lat: Mapped[float | None] = mapped_column(Float)
    centroid_lon: Mapped[float | None] = mapped_column(Float)
    geom = mapped_column(Geometry("POINT", srid=SRID), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, server_default="0")

    # Contract's evidence object. JSONB because Phase 6 will add signals and we
    # do not want a migration per new evidence field.
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")

    # Any incident built even partly from replayed/mock data must say so.
    is_replay: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    is_mock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        CheckConstraint(_in_check("type", INCIDENT_TYPES), name="ck_incident_type"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_incident_conf"),
        Index("ix_incidents_state_updated", "state", "last_updated"),
    )


# --------------------------------------------------------------------------
# Operational tables (24/7 collection: archive, health, gaps)
# --------------------------------------------------------------------------


class RawArchive(Base):
    """Append-only archive of every response we fetch, with its fetch time.

    CAP/SACHET feeds only show recent items, so anything missed is lost forever.
    Nothing in the codebase may UPDATE or DELETE rows here; retention is handled
    by compressing bodies in place. See docs/decisions.md (D-006).
    """

    __tablename__ = "raw_archive"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    http_status: Mapped[int | None] = mapped_column(Integer)
    # Cache validators echoed back on the next request (SACHET requires this).
    etag: Mapped[str | None] = mapped_column(String(256))
    last_modified: Mapped[str | None] = mapped_column(String(128))
    content_type: Mapped[str | None] = mapped_column(String(128))

    # sha256 of the body: lets us spot "200 OK but identical content".
    content_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    byte_size: Mapped[int | None] = mapped_column(Integer)

    # Small bodies inline; large ones on the archive volume. Exactly one is set.
    body: Mapped[str | None] = mapped_column(Text)
    body_path: Mapped[str | None] = mapped_column(Text)
    is_compressed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    is_backfill: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    __table_args__ = (
        Index("ix_archive_source_fetched", "source_name", "fetched_at"),
    )


class SourceStatus(Base):
    """Current health of each source, shown on the dashboard status panel."""

    __tablename__ = "source_status"

    source_name: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_type: Mapped[str | None] = mapped_column(String(32))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="unknown", index=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    last_http_status: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(Text)

    # Cached validators for conditional GETs (mandatory for SACHET).
    etag: Mapped[str | None] = mapped_column(String(256))
    last_modified: Mapped[str | None] = mapped_column(String(128))

    # Fingerprint of the response shape (sorted top-level keys / XML tags). If
    # this changes, the source silently altered its format and the parser needs
    # looking at - the dashboard flags it rather than failing quietly.
    format_signature: Mapped[str | None] = mapped_column(String(256))

    items_ingested_total: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        CheckConstraint(_in_check("status", SOURCE_HEALTH), name="ck_source_status"),
    )


class FetchGap(Base):
    """Every failed or skipped fetch, so holes in the record are visible.

    A gap row is written on timeout, HTTP error, parse failure, or a scheduler
    run that was missed entirely - the point is that silence never looks like
    "no disasters happened".
    """

    __tablename__ = "fetch_gaps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    # The stretch of time we believe we have no data for.
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # e.g. "http_error", "timeout", "parse_error", "missed_schedule", "disabled"
    reason: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
