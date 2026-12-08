import datetime
import socket
from collections.abc import Iterator
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine
from sqlalchemy import StaticPool
from sqlalchemy import create_engine
from sqlalchemy import select

from ssb_altinn_form_tools.models import ContactInfo
from ssb_altinn_form_tools.models import FormData
from ssb_altinn_form_tools.models import FormReception
from ssb_altinn_form_tools.models import OptionMetadataModel
from ssb_altinn_form_tools.models import OptionModel
from ssb_altinn_form_tools.models import OptionNodes
from ssb_altinn_form_tools.models import Unit
from ssb_altinn_form_tools.models import UnitInfo
from ssb_altinn_form_tools.schema import Enheter
from ssb_altinn_form_tools.schema import EnhetsInfo
from ssb_altinn_form_tools.schema import KontaktInfo
from ssb_altinn_form_tools.schema import OptionNodes as OrmOptionNodes
from ssb_altinn_form_tools.schema import OptionsLists
from ssb_altinn_form_tools.schema import Skjemadata
from ssb_altinn_form_tools.schema import SkjemadataUnedited
from ssb_altinn_form_tools.schema import SkjemaMottak
from ssb_altinn_form_tools.sqlalchemy_storage_connector import (
    SqlAlchemyStorageConnector,
)

UNIT_INFO = UnitInfo(iso_periode="2026", ident="test", variabel="var", verdi="verd")
UNIT = Unit(iso_periode="2026", ident="test", skjema="testskjema")
CONTACT_INFO = ContactInfo(
    iso_periode="2026", ident="test", skjema="testskjema", refnr="test_ref"
)
FORM_RECEPTION = FormReception.model_validate(
    dict(
        iso_period="2026",
        ident="test",
        skjema="testskjema",
        refnr="test_ref",
        status="Under arbeid",
        kommentar="komm",
        aktiv=True,
        start_date=datetime.datetime(2026, 1, 1, tzinfo=ZoneInfo("Europe/Oslo")),
        end_date=datetime.datetime(2026, 12, 31, tzinfo=ZoneInfo("Europe/Oslo")),
        dato_mottatt=datetime.datetime(2026, 5, 1, tzinfo=ZoneInfo("Europe/Oslo")),
        periodeAAr=2026,
        periodeType="AAR",
        periodeNummer=1,
    )
)

FORM_DATA = FormData(
    iso_periode="2026",
    ident="test",
    skjema="testskjema",
    refnr="test_ref",
    feltsti="sti",
    feltnavn="navn",
)


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(name="quack_server")
def quack_server():
    """Starts an in-memory DuckDB Quack server on a free localhost port."""
    import duckdb
    import duckdb_core_ext_httpfs

    port = _get_free_port()
    uri = f"quack:localhost:{port}"
    token = "pytest_secret_token"

    server_con = duckdb.connect(
        ":memory:",
        config={"extension_directories": [duckdb_core_ext_httpfs.get_extensions_dir()]},
    )
    server_con.execute("INSTALL quack; LOAD quack;")
    server_con.execute(f"CALL quack_serve('{uri}', token = '{token}');")

    yield {
        "uri": uri,
        "token": token,
        "con": server_con,  # Useful for seeding tables directly on the server
    }

    server_con.execute(f"CALL quack_stop('{uri}');")
    server_con.close()


@pytest.fixture(
    params=["quack"],
    scope="function",
    name="quack",
)
def sqlite_session(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    quack_server,
) -> Iterator[Engine]:
    import duckdb
    import duckdb_core_ext_httpfs
    import duckdb_engine
    # import duckdb_core_ext_quack

    con = duckdb.connect(
        config={"extension_directories": [duckdb_core_ext_httpfs.get_extensions_dir()]}
    )
    con.execute("LOAD httpfs; LOAD quack")
    con.execute(
        f"ATTACH '{quack_server['uri']}' AS remote (TOKEN '{quack_server['token']}');"
    )
    con.execute("CONNECT remote;")
    # con.execute("USE remote;")
    # alch_conn = duckdb_engine.ConnectionWrapper(con)
    yield create_engine(
        "duckdb://",
        creator=lambda x: duckdb_engine.ConnectionWrapper(con),
        poolclass=StaticPool,
    )

    # con.execute("DISCONNECT;")
    con.close()


@pytest.fixture(scope="function")
def connector_with_schema(quack: Engine) -> SqlAlchemyStorageConnector:
    conn = SqlAlchemyStorageConnector(quack, "test")
    conn.begin_transaction()
    conn.create_tables_if_not_exists()
    conn.commit()
    return conn


def test_parquedit_conn(quack: Engine) -> None:
    conn = SqlAlchemyStorageConnector(quack, "test")
    conn.begin_transaction()
    conn.create_tables_if_not_exists()
    conn.commit()


def test_duckdb_conn(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    result = (
        connector_with_schema._get_session()
        .execute(
            select(Skjemadata),
            execution_options={"schema_translate_map": {None: "test"}},
        )
        .fetchall()
    )
    assert result is not None


def test_insert_unit_info(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    connector_with_schema.insert_unit_info([])
    res = connector_with_schema._get_session().execute(select(EnhetsInfo)).fetchall()
    assert len(res) == 0
    connector_with_schema.insert_unit([UNIT])
    connector_with_schema.insert_unit_info([UNIT_INFO])
    res = connector_with_schema._get_session().execute(select(EnhetsInfo)).fetchall()
    model: EnhetsInfo = res[0][0]

    assert len(res) == 1
    res_unit = UnitInfo.model_validate(model, from_attributes=True)

    assert res_unit == UNIT_INFO


def test_insert_unit(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    connector_with_schema.insert_unit([])
    res = connector_with_schema._get_session().execute(select(Enheter)).fetchall()
    assert len(res) == 0

    connector_with_schema.insert_unit([UNIT])
    res = connector_with_schema._get_session().execute(select(Enheter)).fetchall()
    model: Enheter = res[0][0]

    assert len(res) == 1
    res_unit = Unit.model_validate(model, from_attributes=True)

    assert res_unit == UNIT


def test_insert_contact_info(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    res = connector_with_schema._get_session().execute(select(KontaktInfo)).fetchall()

    assert len(res) == 0

    connector_with_schema.begin_transaction()
    connector_with_schema.insert_unit([UNIT])
    connector_with_schema.insert_form_reception([FORM_RECEPTION])
    connector_with_schema.commit()

    connector_with_schema.insert_contact_info([CONTACT_INFO])
    res = connector_with_schema._get_session().execute(select(KontaktInfo)).fetchall()

    model: KontaktInfo = res[0][0]

    assert len(res) == 1
    res_unit = ContactInfo.model_validate(model, from_attributes=True)

    assert res_unit == CONTACT_INFO


def test_insert_form_reception(
    connector_with_schema: SqlAlchemyStorageConnector,
) -> None:
    connector_with_schema.insert_form_reception([])
    res = connector_with_schema._get_session().execute(select(SkjemaMottak)).fetchall()
    assert len(res) == 0

    connector_with_schema.insert_unit([UNIT])

    connector_with_schema.insert_form_reception([FORM_RECEPTION])
    res = connector_with_schema._get_session().execute(select(SkjemaMottak)).fetchall()
    model: SkjemaMottak = res[0][0]

    assert len(res) == 1
    res_unit = FormReception.model_validate(model.__dict__)
    assert res_unit == FORM_RECEPTION


def test_insert_form_data(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    connector_with_schema.insert_form_data([])
    res = connector_with_schema._get_session().execute(select(Skjemadata)).fetchall()
    assert len(res) == 0

    connector_with_schema.insert_unit([UNIT])
    connector_with_schema.insert_form_reception([FORM_RECEPTION])

    connector_with_schema.insert_form_data([FORM_DATA])
    res = connector_with_schema._get_session().execute(select(Skjemadata)).fetchall()
    model: Skjemadata = res[0][0]

    assert len(res) == 1
    res_unit = FormData.model_validate(model, from_attributes=True)

    assert res_unit == FORM_DATA


def test_insert_form_data_unedited(
    connector_with_schema: SqlAlchemyStorageConnector,
) -> None:
    connector_with_schema.insert_form_data_unedited([])
    res = (
        connector_with_schema._get_session()
        .execute(select(SkjemadataUnedited))
        .fetchall()
    )
    assert len(res) == 0

    connector_with_schema.insert_unit([UNIT])
    connector_with_schema.insert_form_reception([FORM_RECEPTION])

    connector_with_schema.insert_form_data_unedited([FORM_DATA])
    res = (
        connector_with_schema._get_session()
        .execute(select(SkjemadataUnedited))
        .fetchall()
    )
    model: SkjemadataUnedited = res[0][0]

    assert len(res) == 1
    res_unit = FormData.model_validate(model, from_attributes=True)

    assert res_unit == FORM_DATA


def test_insert_option_list(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    connector_with_schema.insert_option_list([])
    res = connector_with_schema._get_session().execute(select(OptionsLists)).fetchall()
    assert len(res) == 0

    test_unit = OptionNodes(
        iso_periode="2026",
        skjema="testskjema",
        node_list=set(["node_1"]),
        option_id="opsjons_id",
    )

    connector_with_schema.insert_option_node([test_unit])
    connector_with_schema.commit()

    test_unit = OptionMetadataModel(
        iso_periode="2026",
        skjema="testskjema",
        options=[OptionModel(value="test_val", label="test_label")],
        options_id="opsjons_id",
        options_url=None,
        node_name="nodenavn",
    )

    connector_with_schema.insert_option_list([test_unit])
    connector_with_schema.commit()
    res = connector_with_schema._get_session().execute(select(OptionsLists)).fetchall()
    model: OptionsLists = res[0][0]

    assert len(res) == 1
    assert model.iso_periode == test_unit.iso_periode  # pyright: ignore
    assert model.skjema == test_unit.skjema  # pyright: ignore
    assert model.visningsnavn == next(iter(test_unit.options)).label  # pyright: ignore
    assert model.verdi == next(iter(test_unit.options)).value  # pyright: ignore
    assert model.svaralternativ_id == test_unit.options_id  # pyright: ignore


def test_insert_option_nodes(connector_with_schema: SqlAlchemyStorageConnector) -> None:
    connector_with_schema.insert_option_node([])
    res = (
        connector_with_schema._get_session().execute(select(OrmOptionNodes)).fetchall()
    )
    assert len(res) == 0

    connector_with_schema.begin_transaction()
    test_unit = OptionNodes(
        iso_periode="2026",
        skjema="testskjema",
        node_list=set(["node_1"]),
        option_id="opsjons_id",
    )

    connector_with_schema.insert_option_node([test_unit])
    connector_with_schema.commit()
    res = (
        connector_with_schema._get_session().execute(select(OrmOptionNodes)).fetchall()
    )

    model: OrmOptionNodes = res[0][0]

    assert len(res) == 1
    assert model.iso_periode == test_unit.iso_periode  # pyright: ignore
    assert model.skjema == test_unit.skjema  # pyright: ignore
    assert model.node_navn == next(iter(test_unit.node_list))  # pyright: ignore
    assert model.svaralternativ_id == test_unit.option_id  # pyright: ignore
