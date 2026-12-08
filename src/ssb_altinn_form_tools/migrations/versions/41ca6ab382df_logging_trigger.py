"""logging_trigger

Revision ID: 41ca6ab382df
Revises: a9ce8e4ed391
Create Date: 2026-12-07 15:12:02.349522

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "41ca6ab382df"
down_revision: Union[str, Sequence[str], None] = "a9ce8e4ed391"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Opprett logg-tabellen med VARIANT-kolonne
    op.execute(
        sa.text(
            """
        CREATE TABLE skjemadata_logg (
            logg_tid TIMESTAMP DEFAULT current_timestamp,
            operasjon VARCHAR,
            rad_id INTEGER,
            gammel VARIANT,
            ny VARIANT
        );
    """
        )
    )

    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_innsetting
        AFTER INSERT ON skjemadata
        REFERENCING NEW TABLE AS ny
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (
            operasjon,
            rad_id,
            gammel,
            ny
        )
        SELECT
            'INSERT',
            ny.id,
            NULL,
            CAST(ny AS VARIANT)
        FROM ny;
    """))

    # UPDATE
    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_oppdatering
        AFTER UPDATE ON skjemadata
        REFERENCING OLD TABLE AS gammel NEW TABLE AS ny
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (
            operasjon,
            rad_id,
            gammel,
            ny
        )
        SELECT
            'UPDATE',
            ny.id,
            CAST(gammel AS VARIANT),
            CAST(ny AS VARIANT)
        FROM gammel
        JOIN ny ON gammel.id = ny.id;
    """))

    # DELETE
    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_sletting
        AFTER DELETE ON skjemadata
        REFERENCING OLD TABLE AS gammel
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (
            operasjon,
            rad_id,
            gammel,
            ny
        )
        SELECT
            'DELETE',
            gammel.id,
            CAST(gammel AS VARIANT),
            NULL
        FROM gammel;
    """))


def downgrade() -> None:
    """Downgrade schema."""
    # Slett triggerne først (erstatt 't' med din tabell)
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_sletting ON skjemadata;"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_oppdatering ON skjemadata;"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_innsetting ON skjemadata;"))

    # Slett logg-tabellen
    op.execute(sa.text("DROP TABLE IF EXISTS skjemadata_logg;"))
