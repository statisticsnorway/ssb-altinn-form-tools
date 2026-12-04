import datetime
import logging
import re
from collections.abc import Sequence
from typing import Any
from typing import override

from sqlalchemy import Connection, UniqueConstraint
from sqlalchemy import Dialect
from sqlalchemy import Engine
from sqlalchemy import Insert
from sqlalchemy import event
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema
from sqlalchemy.sql._typing import _DMLTableArgument

from .meta_storage_connector import MetaStorageConnector
from .models import ContactInfo
from .models import FormData
from .models import FormReception
from .models import OptionMetadataModel
from .models import OptionNodes
from .models import Unit
from .models import UnitInfo
from .schema import Base
from .schema import Enheter
from .schema import EnhetsInfo
from .schema import KontaktInfo
from .schema import OptionNodes as OrmOptionNodes
from .schema import OptionsLists
from .schema import Skjemadata
from .schema import SkjemadataUnedited
from .schema import SkjemaMottak

logger = logging.getLogger(__name__)


def _inline_duckdb_params(
    conn: Any,
    cursor: Any,
    statement: str,
    parameters: Any,
    context: Any,
    executemany: bool,
) -> tuple[str, Any]:
    if parameters and not executemany:

        def replace_param(match: re.Match[str]) -> str:
            idx = int(match.group(1)) - 1
            val = parameters[idx]
            if val is None:
                return "NULL"
            if isinstance(val, str):
                escaped = val.replace("'", "''")
                return f"'{escaped}'"
            if isinstance(val, (datetime.datetime, datetime.date)):
                return f"'{val.isoformat()}'"
            if isinstance(val, bool):
                return "TRUE" if val else "FALSE"
            return str(val)

        statement = re.sub(r"\$(\d+)", replace_param, statement)
        parameters = None
    return statement, parameters


def _do_duckdb_commit(dbapi_connection: Any) -> None:
    try:
        dbapi_connection.execute("COMMIT")
    except Exception as e:
        if "no transaction is active" not in str(e):
            raise


class SqlAlchemyStorageConnector(MetaStorageConnector):
    """SQLAlchemy-based storage connector implementing MetaStorageConnector.

    This connector manages a SQLAlchemy engine and session to perform transactional
    inserts of form sections (contact info, unit, unit info, form data, reception)
    and to enforce idempotency by checking whether a form reference already exists.
    """

    def __init__(self, engine: Engine, kortnavn: str) -> None:
        """Initializes the connector with a SQLAlchemy engine.

        Args:
            engine: A configured SQLAlchemy engine instance.
            kortnavn: Schema name for the statistical product.

        Notes:
            The session is created on demand when a transaction is started via
            ``begin_transaction``.
        """
        self._kortnavn = kortnavn
        if engine.dialect.name == "duckdb":
            # When DuckDB is connected to a remote Quack server (`CONNECT remote`),
            # calling the C-API `con.commit()` only commits locally and does not forward
            # `COMMIT` to the remote server. Executing `"COMMIT"` as SQL ensures the
            # transaction is committed on the remote Quack server as well.
            engine.dialect.do_commit = _do_duckdb_commit  # type: ignore[method-assign]
            # Quack's `CONNECT` mode does not support parameterized prepared statements
            # (e.g. `$1`, `$2`). By inlining parameter values in `before_cursor_execute`,
            # SQLAlchemy can compile statements normally (preserving `schema_translate_map`
            # for dynamic `kortnavn` schemas) before sending plain SQL text to DuckDB.
            if not event.contains(
                engine, "before_cursor_execute", _inline_duckdb_params
            ):
                event.listen(
                    engine,
                    "before_cursor_execute",
                    _inline_duckdb_params,
                    retval=True,
                )

        with engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {self._kortnavn}"))

        self._engine: Engine = engine.execution_options(
            schema_translate_map={None: self._kortnavn}
        )

        self._session: Session | None = None

    @override
    def begin_transaction(self) -> None:
        """Starts a new transactional session.

        Creates a new SQLAlchemy ``Session`` bound to the configured engine and
        begins a transaction context.
        """
        if self._session is not None:
            logger.warning(
                "Overwriting an existing session an discarding the transacation."
            )
            self._session.close()
        self._session = Session(bind=self._engine)

    def _get_session(self) -> Session:
        """Returns the active session or raises if not started.

        Returns:
            Session: The active SQLAlchemy session.

        Raises:
            RuntimeError: If a transaction has not been started (session is None).
        """
        if self._session is None:
            self._session = Session(bind=self._engine)
        return self._session

    @override
    def rollback(self) -> None:
        """Rolls back the current transaction."""
        session = self._get_session()
        session.rollback()
        session.close()
        self._session = None

    @override
    def commit(self) -> None:
        """Commits the current transaction."""
        session = self._get_session()
        session.commit()
        session.close()
        self._session = None

    @override
    def create_tables_if_not_exists(self) -> None:
        """Creates all mapped tables if they do not already exist.

        Notes:
            Uses SQLAlchemy metadata reflection to create tables defined in
            ``.schema.Base``. This operation is idempotent.
        """
        # Base.metadata.create_all(self._engine)
        self._run_migrations(self._engine)

    def _run_migrations(self, engine: Engine):
        from pathlib import Path

        from alembic import command
        from alembic.config import Config

        # Locate your bundled alembic.ini
        package_dir = Path(__file__).parent.parent.parent
        alembic_cfg_path = package_dir / "alembic.ini"
        alembic_cfg = Config(str(alembic_cfg_path))

        migrations_dir = package_dir / "src/ssb_altinn_form_tools/migrations"
        alembic_cfg.set_main_option("script_location", str(migrations_dir))

        # Inject your existing SQLAlchemy engine instance into Alembic's config attributes
        with engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {self._kortnavn}"))
            conn.execute(text(f"USE {self._kortnavn}"))
            alembic_cfg.attributes["connection"] = conn
            alembic_cfg.attributes["schema"] = self._kortnavn

            # Run the upgrade to head
            try:
                command.upgrade(alembic_cfg, "head")
                logger.debug("Alembic completed migrations sucessfully")
            except Exception as e:
                logger.error(f"Migrations encountered an error: {e}")
                raise e

    @override
    def validate_form_is_new(self, form_reference: str) -> bool:
        """Checks if a form reference is not already present.

        Args:
            form_reference: The Altinn/reference number identifying the form.

        Returns:
            bool: ``True`` if no existing row for the reference is found, else ``False``.

        Notes:
            Executes a ``SELECT`` against the ``skjemamottak`` table and returns
            whether any row exists with the same reference number.
        """
        stmt = select(SkjemaMottak).filter(SkjemaMottak.refnr == form_reference)
        result = self._get_session().execute(stmt).first()
        return result is None

    @override
    def validate_options_exists(self, skjema: str, iso_periode: str | None) -> bool:
        """Method to check if options have already been inserted for the period."""
        stmt = select(OrmOptionNodes).filter(OrmOptionNodes.skjema == skjema)
        if iso_periode:
            stmt = stmt.filter(OrmOptionNodes.iso_periode == iso_periode)

        result = self._get_session().execute(stmt).first()
        return result is not None

    def _exec_insert(
        self,
        model: _DMLTableArgument,
        data: Sequence[Any] | dict[str, Any],
        dialect: Dialect,
        session: Session,
    ):

        stmt = insert(model).values(data).on_conflict_do_nothing()
        session.execute(stmt)

    @override
    def insert_contact_info(self, contact_info: list[ContactInfo]) -> None:
        """Inserts contact information for a form.

        Args:
            contact_info: Contact metadata extracted from the form.

        Side Effects:
            Adds a new ``kontaktinfo`` ORM instance to the current session.
        """
        session = self._get_session()
        engine = session.get_bind()
        for form in contact_info:
            model = KontaktInfo(
                iso_periode=form.iso_periode,
                skjema=form.skjema,
                ident=form.ident,
                refnr=form.refnr,
                kontaktperson=form.kontaktperson,
                epost=form.epost,
                telefon=form.telefon,
                bekreftet_kontaktinfo=form.bekreftet_kontaktinfo,
                kommentar_kontaktinfo=form.kommentar_kontaktinfo,
                kommentar_krevende=form.kommentar_krevende,
            )
            self._exec_insert(KontaktInfo, model.to_dict(), engine.dialect, session)
        session.flush()

    @override
    def insert_form_data(self, form_data: list[FormData]) -> None:
        """Inserts all field-level form data entries.

        Args:
            form_data: A list of form data items to persist.

        Side Effects:
            Adds multiple ``skjemadata`` ORM instances to the current session.
        """
        session = self._get_session()
        engine = session.get_bind()
        for node in form_data:
            node_data = Skjemadata(
                iso_periode=node.iso_periode,
                skjema=node.skjema,
                ident=node.ident,
                refnr=node.refnr,
                feltsti=node.feltsti,
                feltnavn=node.feltnavn,
                verdi=node.verdi,
                dybde=node.dybde,
                indeks=node.indeks,
                alias=node.alias,
            )
            self._exec_insert(Skjemadata, node_data.to_dict(), engine.dialect, session)

        session.flush()

    @override
    def insert_form_data_unedited(self, form_data: list[FormData]) -> None:
        """Same as skjemadata, but should not be edited."""
        session = self._get_session()
        engine = session.get_bind()
        for node in form_data:
            node_data = SkjemadataUnedited(
                iso_periode=node.iso_periode,
                skjema=node.skjema,
                ident=node.ident,
                refnr=node.refnr,
                feltsti=node.feltsti,
                feltnavn=node.feltnavn,
                verdi=node.verdi,
                dybde=node.dybde,
                indeks=node.indeks,
                alias=node.alias,
            )
            self._exec_insert(
                SkjemadataUnedited, node_data.to_dict(), engine.dialect, session
            )

        session.flush()

    @override
    def insert_form_reception(self, form_reciept: list[FormReception]) -> None:
        """Inserts metadata describing the reception of a form.

        Args:
            form_reciept: Reception model (date received, active flag,
                edit status, comments, etc.).

        Side Effects:
            Adds a new ``skjemamottak`` ORM instance to the current session.
        """
        session = self._get_session()
        engine = session.get_bind()
        for form in form_reciept:
            model = SkjemaMottak(
                iso_periode=form.iso_periode,
                start_dato=form.start_dato,
                slutt_dato=form.slutt_dato,
                skjema=form.skjema,
                skjema_versjon=form.skjema_versjon,
                ident=form.ident,
                refnr=form.refnr,
                kommentar=form.kommentar,
                dato_mottatt=form.dato_mottatt,
                status=form.status,
                aktiv=form.aktiv,
            )

            self._exec_insert(SkjemaMottak, model.to_dict(), engine.dialect, session)

        session.flush()

    @override
    def insert_unit(self, unit: list[Unit]) -> None:
        """Inserts unit-level metadata.

        Args:
            unit: Reporting unit model to persist.

        Side Effects:
            Adds a new ``enheter`` ORM instance to the current session.
        """
        session = self._get_session()

        engine = session.get_bind()
        for form in unit:
            model = Enheter(
                iso_periode=form.iso_periode,
                ident=form.ident,
                skjema=form.skjema,
            )

            self._exec_insert(Enheter, model.to_dict(), engine.dialect, session)

        session.flush()

    @override
    def insert_unit_info(self, units: list[UnitInfo]) -> None:
        """Inserts additional key-value attributes for a unit.

        Args:
            units: Collection of unit info entries to persist.

        Side Effects:
            Adds multiple ``enhetsinfo`` ORM instances to the current session.
        """
        session = self._get_session()
        engine = session.get_bind()

        for item in units:
            model = EnhetsInfo(
                iso_periode=item.iso_periode,
                ident=item.ident,
                variabel=item.variabel,
                verdi=item.verdi,
            )
            self._exec_insert(EnhetsInfo, model.to_dict(), engine.dialect, session)

        session.flush()

    @override
    def insert_option_list(self, models: list[OptionMetadataModel]) -> None:
        """Method for inserting options lists into the table."""
        # models_to_insert: list[OptionsLists] = []
        session = self._get_session()
        engine = session.get_bind()
        for model in models:
            for option in model.options:
                orm_model = OptionsLists(
                    iso_periode=model.iso_periode,
                    skjema=model.skjema,
                    svaralternativ_id=model.options_id,
                    visningsnavn=option.label,
                    verdi=option.value,
                )
                # models_to_insert.append(orm_model)
                self._exec_insert(
                    OptionsLists, orm_model.to_dict(), engine.dialect, session
                )
        # session = self._get_session()
        # session.add_all(models_to_insert)
        session.flush()

    @override
    def insert_option_node(self, models: list[OptionNodes]) -> None:
        """Method for inserting options node into the table."""
        # models_to_insert: list[OrmOptionNodes] = []
        session = self._get_session()
        engine = session.get_bind()
        for model in models:
            for node in model.node_list:
                orm_model = OrmOptionNodes(
                    svaralternativ_id=model.option_id,
                    node_navn=node,
                    iso_periode=model.iso_periode,
                    skjema=model.skjema,
                )
                self._exec_insert(
                    OrmOptionNodes, orm_model.to_dict(), engine.dialect, session
                )
                # models_to_insert.append(orm_model)
        # session = self._get_session()
        # session.add_all(models_to_insert)
        session.flush()
