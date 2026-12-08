"""Phase 0 tests: the schema matches the shared data contract.

These run without a database - they inspect the SQLAlchemy metadata. The point
is that if someone edits the contract in CLAUDE.md and forgets the schema (or
vice versa), a test fails rather than a collector silently dropping a field.

Run:  .venv/Scripts/python -m pytest tests -q
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.models import (  # noqa: E402
    Base,
    Incident,
    Item,
    ItemMedia,
    SOURCE_TYPES,
    TrustResult,
)

EXPECTED_TABLES = {
    "states",
    "districts",
    "state_name_aliases",
    "items",
    "item_media",
    "classifications",
    "trust_results",
    "incidents",
    "raw_archive",
    "source_status",
    "fetch_gaps",
}


def test_all_expected_tables_exist():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_item_covers_ingested_item_contract():
    """Every field of the contract's ingested item is representable."""
    cols = set(Item.__table__.columns.keys())
    # "media" and "location" are the two nested objects: media is a child table,
    # location is flattened into lat/lon/state/district/location_method.
    required = {
        "id",
        "source_type",
        "source_name",
        "received_at",
        "event_time",
        "text",
        "language",
        "lat",
        "lon",
        "state",
        "district",
        "location_method",
        "is_mock",
        "is_replay",
        "raw",
        "duplicate_of",
        "cluster_id",
    }
    assert required <= cols, f"missing contract fields: {required - cols}"


def test_media_contract_fields():
    cols = set(ItemMedia.__table__.columns.keys())
    assert {"media_type", "url", "sha256"} <= cols


def test_trust_result_contract_fields():
    cols = set(TrustResult.__table__.columns.keys())
    assert {"item_id", "trust_score", "verdict", "reasons"} <= cols


def test_incident_contract_fields():
    cols = set(Incident.__table__.columns.keys())
    required = {
        "incident_id",
        "type",
        "state",
        "district",
        "centroid_lat",
        "centroid_lon",
        "confidence",
        "evidence",
        "first_seen",
        "last_updated",
    }
    assert required <= cols, f"missing contract fields: {required - cols}"


def test_source_types_match_contract():
    """The contract lists these source_type values; extras are ours to justify."""
    contract_types = {
        "imd_warning",
        "sachet_alert",
        "open_meteo",
        "gdelt_news",
        "social_replay",
        "citizen_report",
    }
    assert contract_types <= set(SOURCE_TYPES)


def test_provenance_flags_are_not_nullable():
    """A row must never be ambiguous about whether it is real, mock or replayed."""
    for name in ("is_mock", "is_replay"):
        assert Item.__table__.columns[name].nullable is False


@pytest.mark.parametrize("table", ["items", "incidents", "states", "districts"])
def test_geometry_columns_use_wgs84(table):
    """All sources emit WGS84 lat/lon; a mixed SRID would corrupt every join."""
    geom = Base.metadata.tables[table].columns["geom"]
    assert geom.type.srid == 4326


def test_only_one_spatial_index_per_geometry_column():
    """GeoAlchemy2 creates a GiST index automatically; declaring another as well
    silently doubles write cost on our highest-volume table."""
    for table in Base.metadata.tables.values():
        if "geom" not in table.columns:
            continue
        spatial = [ix for ix in table.indexes if "geom" in {c.name for c in ix.columns}]
        assert len(spatial) == 1, f"{table.name} has {len(spatial)} indexes on geom"
