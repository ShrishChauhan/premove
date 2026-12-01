"""Canonical timezones.

Postgres 18 images lack legacy alias zones such as Asia/Calcutta. Rewrite every alias in
users.timezone to its canonical zone, and make the default Etc/UTC (UTC is an alias).

Revision ID: d8e5a3f17c42
Revises: c2f7a9d14e60
Create Date: 2026-12-01 12:00:00.000000

"""

from collections.abc import Sequence
from importlib.resources import files

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

# revision identifiers, used by Alembic.
revision: str = "d8e5a3f17c42"
down_revision: str | Sequence[str] | None = "c2f7a9d14e60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def zone_links() -> dict[str, str]:
    """Map each alias to its zone from the `L target alias` lines of tzdata.zi.

    Adds the four System V names that upstream tzdata 2024b made links. A local copy,
    not app code, so this migration stays fixed if the app changes.
    """
    text = files("tzdata").joinpath("zoneinfo", "tzdata.zi").read_text(encoding="utf-8")
    links = {
        "CST6CDT": "America/Chicago",
        "EST5EDT": "America/New_York",
        "MST7MDT": "America/Denver",
        "PST8PDT": "America/Los_Angeles",
    }
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] == "L":
            links[fields[2]] = fields[1]
    return links


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("users", "timezone", server_default="Etc/UTC")
    links = zone_links()
    op.get_bind().execute(
        sa.text(
            "UPDATE users SET timezone = m.target"
            " FROM unnest(:aliases, :targets) AS m(alias, target)"
            " WHERE users.timezone = m.alias"
        ).bindparams(
            sa.bindparam("aliases", list(links), type_=ARRAY(sa.Text())),
            sa.bindparam("targets", list(links.values()), type_=ARRAY(sa.Text())),
        )
    )


def downgrade() -> None:
    """Downgrade schema.

    Rows keep their canonical zones. The old alias names are lost, and the old code
    reads canonical zones.
    """
    op.alter_column("users", "timezone", server_default="UTC")
