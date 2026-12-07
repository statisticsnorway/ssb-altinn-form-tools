from logging.config import fileConfig

from alembic import context
from alembic.ddl.impl import DefaultImpl
from sqlalchemy import engine_from_config, text
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.engine import Engine

import datetime
import re
from sqlalchemy import event

def _inline_duckdb_params(conn, cursor, statement, parameters, context, executemany):
    if parameters and not executemany and isinstance(parameters, (list, tuple)):
        def replace_param(match):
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

class AlembicDuckDBImpl(DefaultImpl):
    """Alembic implementation for DuckDB."""

    __dialect__ = "duckdb"


VERSION_TABLE = "form_tools_schema_version_alembic"
# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
from ssb_altinn_form_tools.schema import Base

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table=VERSION_TABLE,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    # Safely extract and type-hint the object from attributes
    # It could be an Engine, a Connection, or None
    connectable: Engine | Connection | None = context.config.attributes.get(
        "connection"
    )

    # Fall back if no engine/connection was provided programmatically
    if connectable is None:
        connectable = engine_from_config(
            config.get_section(config.config_ini_section, {}),
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )

    target_engine = connectable.engine if isinstance(connectable, Connection) else connectable
    event.listen(target_engine, "before_cursor_execute", _inline_duckdb_params, retval=True)
    schema: str | None = context.config.attributes.get("schema")

    if hasattr(target_engine.dialect, "get_collations"):
        target_engine.dialect.get_collations = lambda connection, **kw: []

    # Cast or narrow the type cleanly for the context configuration step
    if isinstance(connectable, Connection):
        if target_engine.dialect.name == "duckdb":
            # WORKAROUND: DuckDB lacks PostgreSQL's native `REGCLASS` system type.
            # Since `duckdb-engine` inherits from SQLAlchemy's `PGDialect`, constraint
            # reflection queries use `CAST('pg_catalog.pg_constraint' AS REGCLASS)`.
            # Registering `REGCLASS` as an alias for `VARCHAR` prevents DuckDB's parser 
            # from throwing a fatal "Type with name REGCLASS does not exist!" Catalog Error.
            #try:
            #    connectable.execute(text("CREATE TYPE REGCLASS AS VARCHAR"))
            #except Exception:
                pass
        context.configure(
            connection=connectable,
            target_metadata=target_metadata,
            version_table=VERSION_TABLE,
            version_table_schema=schema,
            render_as_batch=True,
        )
        context.run_migrations()
    elif isinstance(connectable, Engine):
        with connectable.begin() as connection:
            if target_engine.dialect.name == "duckdb":
                # WORKAROUND: DuckDB lacks PostgreSQL's native `REGCLASS` system type.
                # Since `duckdb-engine` inherits from SQLAlchemy's `PGDialect`, constraint
                # reflection queries use `CAST('pg_catalog.pg_constraint' AS REGCLASS)`.
                # Registering `REGCLASS` as an alias for `VARCHAR` prevents DuckDB's parser 
                # from throwing a fatal "Type with name REGCLASS does not exist!" Catalog Error.
                #try:
                #    connection.execute(text("CREATE TYPE REGCLASS AS VARCHAR"))
                #except Exception:
                    pass
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                version_table=VERSION_TABLE,
                version_table_schema=schema,
                render_as_batch=True,
            )
            context.run_migrations()
    else:
        # At this point, the type checker accurately narrows 'connectable' to Connection
        if target_engine.dialect.name == "duckdb":
            # WORKAROUND: DuckDB lacks PostgreSQL's native `REGCLASS` system type.
            # Since `duckdb-engine` inherits from SQLAlchemy's `PGDialect`, constraint
            # reflection queries use `CAST('pg_catalog.pg_constraint' AS REGCLASS)`.
            # Registering `REGCLASS` as an alias for `VARCHAR` prevents DuckDB's parser 
            # from throwing a fatal "Type with name REGCLASS does not exist!" Catalog Error.
            try:
                connectable.execute(text("CREATE TYPE REGCLASS AS VARCHAR"))
            except Exception:
                pass
        context.configure(
            connection=connectable,
            target_metadata=target_metadata,
            version_table=VERSION_TABLE,
            version_table_schema=schema,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
