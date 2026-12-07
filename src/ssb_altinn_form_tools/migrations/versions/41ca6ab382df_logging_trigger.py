"""logging_trigger

Revision ID: 41ca6ab382df
Revises: a9ce8e4ed391
Create Date: 2026-12-07 15:12:02.349522

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '41ca6ab382df'
down_revision: Union[str, Sequence[str], None] = 'a9ce8e4ed391'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Opprett logg-tabellen med VARIANT-kolonne
    op.execute(sa.text("""
        CREATE TABLE skjemadata_logg (
            logg_tid TIMESTAMP DEFAULT current_timestamp,
            operasjon VARCHAR,
            post_id INTEGER,
            endringer VARIANT
        );
    """))

    # 2. INSERT TRIGGER: gammel verdi er NULL, ny har raden pakket som VARIANT
    # MERK: Bytt ut 't' med den spesifikke tabellen du ønsker å logge (f.eks. 'enheter')
    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_innsetting
        AFTER INSERT ON skjemadata
        REFERENCING NEW TABLE AS ny
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (operasjon, post_id, endringer)
        SELECT
            'INSERT',
            ny.id,
            CAST(struct_pack(gammel := NULL, ny := ny) AS VARIANT)
        FROM ny;
    """))

    # 3. UPDATE TRIGGER: både gammel og ny rad pakkes inn i en felles VARIANT
    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_oppdatering
        AFTER UPDATE ON skjemadata
        REFERENCING OLD TABLE AS gammel NEW TABLE AS ny
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (operasjon, post_id, endringer)
        SELECT
            'UPDATE',
            ny.id,
            CAST(struct_pack(gammel := gammel, ny := ny) AS VARIANT)
        FROM gammel JOIN ny ON gammel.id = ny.id;
    """))

    # 4. DELETE TRIGGER: gammel rad logges som VARIANT, ny verdi er NULL
    op.execute(sa.text("""
        CREATE TRIGGER trg_etter_sletting
        AFTER DELETE ON skjemadata
        REFERENCING OLD TABLE AS gammel
        FOR EACH STATEMENT
        INSERT INTO skjemadata_logg (operasjon, post_id, endringer)
        SELECT
            'DELETE',
            gammel.id,
            CAST(struct_pack(gammel := gammel, ny := NULL) AS VARIANT)
        FROM gammel;
    """))


def downgrade() -> None:
    """Downgrade schema."""
    # Slett triggerne først (erstatt 't' med din tabell)
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_sletting ON t;"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_oppdatering ON t;"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_etter_innsetting ON t;"))
    
    # Slett logg-tabellen
    op.execute(sa.text("DROP TABLE IF EXISTS logg;"))
