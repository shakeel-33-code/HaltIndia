"""Enable PostGIS for NomadGrid-owned geospatial data.

Revision ID: 0001
Revises: None
"""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def downgrade() -> None:
    # PostGIS is an infrastructure capability and may be shared by future schemas.
    # Removing the revision is safe; dropping the extension is intentionally avoided.
    pass
