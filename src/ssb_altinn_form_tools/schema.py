from datetime import datetime
from typing import Any

from sqlalchemy import BOOLEAN
from sqlalchemy import JSON
from sqlalchemy import TIMESTAMP
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKeyConstraint
from sqlalchemy import Integer
from sqlalchemy import Sequence
from sqlalchemy import String
from sqlalchemy import UniqueConstraint
from sqlalchemy import func
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import declarative_mixin
from sqlalchemy.orm import declared_attr
from sqlalchemy.orm import mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy ORM base class."""
    __table_args__ = {"schema": None}
    @declared_attr
    def id(cls) -> Mapped[int]:
        seq = Sequence(
            f"{cls.__tablename__}_id_seq",
            metadata=cls.metadata,
            schema=cls.metadata.schema,
        )
        return mapped_column(
            Integer,
            seq,
            primary_key=True,
            server_default=seq.next_value(),
        )

    def to_dict(self) -> dict[str, Any]:
        """Method for concerting a model to a dictionary."""
        return {
            key: value
            for key, value in self.__dict__.items()
            if not key.startswith("_")
        }


class Enheter(Base):
    """Represents a reporting unit submitting a form.

    Attributes:
        id: Auto-incrementing primary key.
        iso_periode: Iso period of the form.
        ident: Unique identifier of the reporting unit.
        skjema: Form code or identifier.
    """

    __tablename__: str = "enheter"
    iso_periode: Column[str] = Column(String)
    ident: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    __table_args__ = (
        UniqueConstraint("ident", "iso_periode", name="uq_enheter_ident_iso_periode"),
    )


class SkjemaMottak(Base):
    """Represents reception metadata for a submitted form.

    Stores information about the reporting period, form, reporting unit,
    form version, reception timestamp, status, and associated comments.

    Attributes:
        id: Auto-incrementing primary key.
        iso_periode: ISO period associated with the form.
        start_dato: Start date of the reporting period.
        slutt_dato: End date of the reporting period.
        skjema: Form code or identifier.
        skjema_versjon: Version of the submitted form, if available.
        ident: Identifier of the reporting unit.
        refnr: Reference number for the form submission.
        kommentar: Free-text comment associated with the reception.
        dato_mottatt: Timestamp when the form was received.
        status: Marker indicating whether the form has been edited.
        aktiv: Indicates whether the reception entry is active.
    """

    __tablename__: str = "skjemamottak"
    iso_periode: Column[str] = Column(String)
    start_dato: Column[datetime] = Column(TIMESTAMP)
    slutt_dato: Column[datetime] = Column(TIMESTAMP)
    skjema: Column[str] = Column(String)
    skjema_versjon: Column[str] = Column(String, nullable=True)
    ident: Column[str] = Column(String)
    refnr: Column[str] = Column(String)
    kommentar: Column[str] = Column(String)
    dato_mottatt: Column[datetime] = Column(TIMESTAMP)
    status: Column[str] = Column(String)
    aktiv: Column[bool] = Column(BOOLEAN)

    __table_args__ = (
        UniqueConstraint("refnr", name="uq_skjemamottak_refnr"),
        ForeignKeyConstraint(
            ["ident", "iso_periode"],
            ["enheter.ident", "enheter.iso_periode"],
            name="fk_skjemamottak_ident_iso_periode",
        ),
    )


class KontaktInfo(Base):
    """Represents contact information associated with a submitted form.

    Stores details about the person responsible for submitting or verifying
    the form, including contact details, validation status, and comments.

    Attributes:
        id: Auto-incrementing primary key.
        iso_periode: ISO period associated with the form.
        skjema: Code or identifier of the form.
        ident: Identifier of the reporting unit.
        refnr: Reference number of the submitted form.
        kontaktperson: Name of the contact person.
        epost: Email address associated with the contact.
        telefon: Phone number for the contact person.
        bekreftet_kontaktinfo: Marker indicating whether contact information
            has been confirmed.
        kommentar_kontaktinfo: Free-text comment regarding contact information.
        kommentar_krevende: Notes regarding challenging communication cases.
    """

    __tablename__: str = "kontaktinfo"
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    ident: Column[str] = Column(String)
    refnr: Column[str] = Column(String)
    kontaktperson: Column[str] = Column(String)
    epost: Column[str] = Column(String)
    telefon: Column[str] = Column(String)
    bekreftet_kontaktinfo: Column[str] = Column(String)
    kommentar_kontaktinfo: Column[str] = Column(String)
    kommentar_krevende: Column[str] = Column(String)

    __table_args__ = (
        ForeignKeyConstraint(
            ["refnr"], ["skjemamottak.refnr"], name="fk_kontaktinfo_refnr"
        ),
    )


class EnhetsInfo(Base):
    """Represents additional metadata associated with a reporting unit.

    Stores key-value attributes describing properties of the unit.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        ident (str): Identifier of the reporting unit.
        variabel (str): Name of the metadata variabel.
        verdi (str): Value of the metadata variabel.
    """

    __tablename__: str = "enhetsinfo"
    iso_periode: Column[str] = Column(String)
    ident: Column[str] = Column(String)
    variabel: Column[str] = Column(String)
    verdi: Column[str] = Column(String)

    __table_args__ = (
        ForeignKeyConstraint(
            ["ident", "iso_periode"],
            ["enheter.ident", "enheter.iso_periode"],
            name="fk_enhetsinfo_ident_iso_periode",
        ),
    )


class Kontroller(Base):
    """Represents a control rule applied to a form.

    Each record defines a validation or consistency check that may be applied
    during form processing.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        skjema (str): Form code or identifier.
        kontrollid (str): Unique identifier for the control rule.
        kontrolltype (str): Type or category of the control.
        beskrivelse (str): Description of the control logic.
        sorting_var (str): variable used for sorting control rules.
        sorting_order (str): Order key used for deterministic sorting.
    """

    __tablename__: str = "kontroller"
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    kontrollid: Column[str] = Column(String)
    kontrolltype: Column[str] = Column(String)
    beskrivelse: Column[str] = Column(String)
    sorting_var: Column[str] = Column(String)
    sorting_order: Column[str] = Column(String)

    __table_args__ = (
        UniqueConstraint(
            "skjema",
            "iso_periode",
            name="uq_kontroller",
        ),
    )


class KontrollUtslag(Base):
    """Represents the result of a control rule evaluation for a specific form.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        skjema (str): Form code or identifier.
        kontrollid (str): Identifier of the applied control rule.
        ident (str): Identifier of the reporting unit.
        refnr (str): Reference number of the evaluated form.
        utslag (bool): Whether the control rule triggered (True/False).
        verdi (int): Value associated with the control evaluation result.
    """

    __tablename__: str = "kontrollutslag"
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    kontrollid: Column[str] = Column(String)
    ident: Column[str] = Column(String)
    refnr: Column[str] = Column(String)
    utslag: Column[bool] = Column(BOOLEAN)
    verdi: Column[int] = Column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(
            ["refnr"],
            ["skjemamottak.refnr"],
            name="fk_kontrollutslag_refnr",
        ),
        ForeignKeyConstraint(
            ["skjema", "iso_periode"],
            ["kontroller.skjema", "kontroller.iso_periode"],
            name="fk_kontrollutslag_iso_periode_skjema",
        ),
    )


@declarative_mixin
class SkjemadataBase(Base):
    """Represents a single extracted data field from a submitted form.

    Each row corresponds to an XML node in the parsed form.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        skjema (str): Form code or identifier.
        ident (str): Identifier of the reporting unit.
        refnr (str): Reference number of the submitted form.
        feltsti (str): Full XML path of the field.
        feltnavn (str): Name of the field/variable.
        verdi (str): Value extracted from the field.
        alias (str): Optional alias for reporting/interpretation.
        dybde (int): Nesting depth of the XML field.
        indeks (int): Index for repeated structures (arrays/lists).
    """

    __abstract__: bool = True
    iso_periode: Mapped[str] = mapped_column(String)
    skjema: Mapped[str] = mapped_column(String)
    ident: Mapped[str] = mapped_column(String)
    refnr: Mapped[str] = mapped_column(String)
    feltsti: Mapped[str] = mapped_column(String, nullable=True)
    feltnavn: Mapped[str] = mapped_column(String)
    verdi: Mapped[str] = mapped_column(String, nullable=True)
    alias: Mapped[str] = mapped_column(String, nullable=True)
    dybde: Mapped[int] = mapped_column(Integer, nullable=True)
    indeks: Mapped[int] = mapped_column(Integer, nullable=True)


class Skjemadata(SkjemadataBase):
    """Table for skjema data."""

    __tablename__: str = "skjemadata"
    editeringskode: Mapped[str] = mapped_column(String, nullable=False, default="0")
    aarsak_editering: Mapped[str] = mapped_column(String, nullable=True)
    endret_av: Mapped[str] = mapped_column(String, nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["refnr"],
            ["skjemamottak.refnr"],
            name="fk_skjemadata_refnr",
        ),
    )


class SkjemadataUnedited(SkjemadataBase):
    """Same table as skjemadata, but should not be edited."""

    __tablename__: str = "skjemadata_ueditert"

    __table_args__ = (
        ForeignKeyConstraint(
            ["refnr"],
            ["skjemamottak.refnr"],
            name="fk_skjemadata_unedited_refnr",
        ),
    )


class OptionNodes(Base):
    """Represents a single extracted data field from a submitted form.

    Each row corresponds to an XML node in the parsed form.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        skjema (str): Form code or identifier.
        node_navn (str): Name of the node in the form
        svaralternativ_id (str): Id for the option list
    """

    __tablename__: str = "optionnodes"
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    node_navn: Column[str] = Column(String)
    svaralternativ_id: Column[str] = Column(String)

    __table_args__ = (
        UniqueConstraint(
            "iso_periode",
            "skjema",
            "svaralternativ_id",
            name="uq_optionnodes_skjema_iso_periode_svaralternativ_id",
        ),
    )


class OptionsLists(Base):
    """Represents a single extracted data field from a submitted form.

    Each row corresponds to an XML node in the parsed form.

    Attributes:
        id (int): Auto-incrementing primary key.
        iso_periode (str): Iso period of the form.
        skjema (str): Form code or identifier.
        svaralternativ_id (str): Id for the option list
        visningsnavn (str): Label in the form
        verdi (str): Value in the form
    """

    __tablename__: str = "optionslists"
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    svaralternativ_id: Column[str] = Column(String)
    visningsnavn: Column[str] = Column(String)
    verdi: Column[str] = Column(String)

    __table_args__ = (
        ForeignKeyConstraint(
            ["iso_periode", "skjema", "svaralternativ_id"],
            ["optionnodes.iso_periode", "optionnodes.skjema", "optionnodes.svaralternativ_id"],
            name="fk_optionslist_svaralternativ_id_skjema_iso_periode",
        ),
    )


class EditeringsHistorikk(Base):
    """Represents a table for the editing history.

    Attributes:
        id (int): Auto-incrementing primary key.
        row_id (int): Id of the changed row.
        operation (str): The operation performed.
        old_data (dict | None): The old row if a DELETE or UPDATE.
        new_data (dict | None): The new row if an UPDATE or INSERT.
        table (str): Name of the affected table.
        changed_at (datetime): Timestamp for the change.
    """

    __tablename__: str = "editerings_historikk"
    rad_id: Column[int] = Column(Integer, nullable=False)
    operasjon: Column[str] = Column(String, nullable=False)
    gammel_data: Column[dict | None] = Column(JSON, nullable=True)
    ny_data: Column[dict | None] = Column(JSON, nullable=True)
    tabell: Column[str] = Column(String, nullable=False)
    endret: Column[datetime] = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )
    iso_periode: Column[str] = Column(String)
    skjema: Column[str] = Column(String)
    svaralternativ_id: Column[str] = Column(String)
    visningsnavn: Column[str] = Column(String)
    verdi: Column[str] = Column(String)
