"""Initial schema: shared data contract + operational tables.

Revision ID: 0001_initial
Revises:
Create Date: Phase 0

Creates the PostGIS extension first, then the 11 tables. Table order matters:
raw_archive and states come before items and districts because of foreign keys.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import geoalchemy2

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

SRID = 4326


def upgrade() -> None:
    # PostGIS is required, not optional: state colouring and point-in-polygon
    # both depend on it. This also creates the spatial_ref_sys table, which
    # alembic/env.py filters out of future autogenerate diffs.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # ---------------- geography reference tables ----------------
    op.create_table(
        "states",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("code", sa.String(length=8), nullable=True),
        sa.Column(
            "is_union_territory", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(geometry_type="MULTIPOLYGON", srid=SRID),
            nullable=True,
        ),
        sa.Column("centroid_lat", sa.Float(), nullable=True),
        sa.Column("centroid_lon", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "districts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_name", sa.String(length=120), nullable=True),
        sa.Column("state_id", sa.Integer(), nullable=False),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(geometry_type="MULTIPOLYGON", srid=SRID),
            nullable=True,
        ),
        sa.Column("centroid_lat", sa.Float(), nullable=True),
        sa.Column("centroid_lon", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["state_id"], ["states.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_id", "name", name="uq_district_state_name"),
    )
    op.create_index("ix_districts_name", "districts", ["name"])
    op.create_index("ix_districts_state_id", "districts", ["state_id"])

    op.create_table(
        "state_name_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(length=120), nullable=False),
        sa.Column("alias_normalised", sa.String(length=120), nullable=False),
        sa.Column("state_id", sa.Integer(), nullable=False),
        sa.Column("seen_in", sa.String(length=64), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("verified", sa.Boolean(), server_default="false", nullable=False),
        sa.ForeignKeyConstraint(["state_id"], ["states.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("alias"),
    )
    op.create_index(
        "ix_state_name_aliases_alias_normalised", "state_name_aliases", ["alias_normalised"]
    )
    op.create_index("ix_state_name_aliases_state_id", "state_name_aliases", ["state_id"])

    # ---------------- operational tables ----------------
    op.create_table(
        "raw_archive",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("etag", sa.String(length=256), nullable=True),
        sa.Column("last_modified", sa.String(length=128), nullable=True),
        sa.Column("content_type", sa.String(length=128), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("body_path", sa.Text(), nullable=True),
        sa.Column("is_compressed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_backfill", sa.Boolean(), server_default="false", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_raw_archive_source_name", "raw_archive", ["source_name"])
    op.create_index("ix_raw_archive_fetched_at", "raw_archive", ["fetched_at"])
    op.create_index("ix_raw_archive_content_sha256", "raw_archive", ["content_sha256"])
    op.create_index("ix_archive_source_fetched", "raw_archive", ["source_name", "fetched_at"])

    op.create_table(
        "source_status",
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="unknown", nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("etag", sa.String(length=256), nullable=True),
        sa.Column("last_modified", sa.String(length=128), nullable=True),
        sa.Column("format_signature", sa.String(length=256), nullable=True),
        sa.Column("items_ingested_total", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ok', 'degraded', 'failing', 'unknown')", name="ck_source_status"
        ),
        sa.PrimaryKeyConstraint("source_name"),
    )
    op.create_index("ix_source_status_status", "source_status", ["status"])

    op.create_table(
        "fetch_gaps",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("resolved", sa.Boolean(), server_default="false", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fetch_gaps_source_name", "fetch_gaps", ["source_name"])
    op.create_index("ix_fetch_gaps_attempted_at", "fetch_gaps", ["attempted_at"])
    op.create_index("ix_fetch_gaps_reason", "fetch_gaps", ["reason"])

    # ---------------- ingested items ----------------
    op.create_table(
        "items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("source_uid", sa.String(length=256), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=16), server_default="unknown", nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lon", sa.Float(), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(geometry_type="POINT", srid=SRID),
            nullable=True,
        ),
        sa.Column("state", sa.String(length=80), nullable=True),
        sa.Column("district", sa.String(length=120), nullable=True),
        sa.Column("location_method", sa.String(length=32), server_default="none", nullable=False),
        sa.Column("is_mock", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_replay", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_backfill", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("raw", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("duplicate_of", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cluster_id", sa.String(length=64), nullable=True),
        sa.Column("archive_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "source_type IN ('imd_warning', 'sachet_alert', 'open_meteo', 'gdacs_event', "
            "'gdelt_news', 'usgs_quake', 'social_replay', 'citizen_report')",
            name="ck_item_source_type",
        ),
        sa.CheckConstraint(
            "location_method IN ('gps', 'text_extraction', 'source_metadata', 'none')",
            name="ck_item_loc_method",
        ),
        sa.ForeignKeyConstraint(["duplicate_of"], ["items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["archive_id"], ["raw_archive.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_name", "source_uid", name="uq_item_source_uid"),
    )
    op.create_index("ix_items_source_type", "items", ["source_type"])
    op.create_index("ix_items_source_name", "items", ["source_name"])
    op.create_index("ix_items_received_at", "items", ["received_at"])
    op.create_index("ix_items_event_time", "items", ["event_time"])
    op.create_index("ix_items_state", "items", ["state"])
    op.create_index("ix_items_is_mock", "items", ["is_mock"])
    op.create_index("ix_items_is_replay", "items", ["is_replay"])
    op.create_index("ix_items_duplicate_of", "items", ["duplicate_of"])
    op.create_index("ix_items_cluster_id", "items", ["cluster_id"])
    op.create_index("ix_items_state_received", "items", ["state", "received_at"])

    op.create_table(
        "item_media",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_type", sa.String(length=16), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("phash", sa.String(length=64), nullable=True),
        sa.Column("local_path", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "media_type IN ('image', 'video', 'audio')", name="ck_media_type"
        ),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_item_media_item_id", "item_media", ["item_id"])
    op.create_index("ix_item_media_sha256", "item_media", ["sha256"])
    op.create_index("ix_item_media_phash", "item_media", ["phash"])

    op.create_table(
        "classifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('text', 'image')", name="ck_classification_kind"),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="ck_classification_conf"
        ),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "item_id", "kind", "model", name="uq_classification_item_kind_model"
        ),
    )
    op.create_index("ix_classifications_item_id", "classifications", ["item_id"])
    op.create_index("ix_classifications_label", "classifications", ["label"])

    op.create_table(
        "trust_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("trust_score", sa.Integer(), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("is_stub", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "verdict IN ('trusted', 'suspicious', 'fake')", name="ck_trust_verdict"
        ),
        sa.CheckConstraint(
            "trust_score >= 0 AND trust_score <= 100", name="ck_trust_score"
        ),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id"),
    )
    op.create_index("ix_trust_results_verdict", "trust_results", ["verdict"])

    # ---------------- incidents ----------------
    op.create_table(
        "incidents",
        sa.Column("incident_id", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("district", sa.String(length=120), nullable=True),
        sa.Column("centroid_lat", sa.Float(), nullable=True),
        sa.Column("centroid_lon", sa.Float(), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(geometry_type="POINT", srid=SRID),
            nullable=True,
        ),
        sa.Column("confidence", sa.Float(), server_default="0", nullable=False),
        sa.Column("evidence", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("is_replay", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_mock", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "first_seen",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_updated",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type IN ('flood', 'heavy_rain', 'cyclone', 'landslide', 'heatwave', "
            "'earthquake', 'other')",
            name="ck_incident_type",
        ),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_incident_conf"),
        sa.PrimaryKeyConstraint("incident_id"),
    )
    op.create_index("ix_incidents_type", "incidents", ["type"])
    op.create_index("ix_incidents_state", "incidents", ["state"])
    op.create_index("ix_incidents_state_updated", "incidents", ["state", "last_updated"])


def downgrade() -> None:
    # Reverse creation order so foreign keys never block a drop.
    op.drop_table("incidents")
    op.drop_table("trust_results")
    op.drop_table("classifications")
    op.drop_table("item_media")
    op.drop_table("items")
    op.drop_table("fetch_gaps")
    op.drop_table("source_status")
    op.drop_table("raw_archive")
    op.drop_table("state_name_aliases")
    op.drop_table("districts")
    op.drop_table("states")
    # The postgis extension is deliberately NOT dropped: other schemas in the
    # same database may depend on it.
