from pathlib import Path

from ssb_altinn_form_tools.default_form_processor import extract_xml_to_dict


def test_xml_convert_to_dict_checkbox() -> None:
    checkbox_xml = Path("tests/testdata/xml_patterns/checkbox.xml")
    res = extract_xml_to_dict(checkbox_xml)

    assert res == {"Checkbox": {"hvilkeFylker": "56,03,15,50,31"}}


def test_xml_convert_to_dict_list() -> None:
    list_xml = Path("tests/testdata/xml_patterns/list.xml")
    res = extract_xml_to_dict(list_xml)

    assert res == {
        "List": {
            "SkjemaData": {
                "driftStatus": "1",
                "RepGruppe": [
                    {"ubruktKodeGnuPrefill": "G", "ubruktKodeBasPrisPrefill": "391.48"},
                    {"ubruktKodeGnuPrefill": "G", "komplNeiSolgtForrPerJaNei": "0"},
                    {"ubruktKodeGnuPrefill": "G", "ubruktKodeBasPrisPrefill": "293.7"},
                ],
            }
        }
    }


def test_xml_convert_to_dict_single_list() -> None:
    single_list_xml = Path("tests/testdata/xml_patterns/list_single.xml")
    res = extract_xml_to_dict(single_list_xml, array_fields=["RepGruppe"])
    assert res == {
        "List": {
            "SkjemaData": {
                "driftStatus": "1",
                "RepGruppe": [
                    {"ubruktKodeGnuPrefill": "G", "ubruktKodeBasPrisPrefill": "391.48"},
                ],
            }
        }
    }

    res = extract_xml_to_dict(single_list_xml, array_fields=[])
    assert res == {
        "List": {
            "SkjemaData": {
                "driftStatus": "1",
                "RepGruppe": {
                    "ubruktKodeGnuPrefill": "G",
                    "ubruktKodeBasPrisPrefill": "391.48",
                },
            }
        }
    }


def test_xml_convert_to_dict_nested_list() -> None:
    nested_list_xml = Path("tests/testdata/xml_patterns/nested_list.xml")
    res = extract_xml_to_dict(nested_list_xml)
    assert res == {
        "NestedList": {
            "SkjemaData": {
                "NyEngHusdyrGjodsGroup": [
                    {
                        "NyEngHusdyrGjodsNavn": "Gris, fastgjødsel",
                        "NyEngHusdyrAntallGjods": "2",
                        "NyEngHusdyrGjodslinger": [
                            {
                                "NyEngHGjodslingAarstid": "0",
                                "NyEngHGjodslingMengde": "3333",
                            },
                            {
                                "NyEngHGjodslingAreal": "32",
                                "NyEngHGjodslingMengde": "32",
                            },
                        ],
                    },
                    {
                        "NyEngHusdyrGjodsID": "080",
                        "NyEngHusdyrGjodsNavn": "Gris, talle",
                        "NyEngHusdyrGjodslinger": {
                            "NyEngHGjodslingAarstid": "1",
                            "NyEngHGjodslingAreal": "32",
                        },
                    },
                ]
            }
        }
    }


def test_xml_convert_to_dict_regular_field() -> None:
    regular_fields_xml = Path("tests/testdata/xml_patterns/regular_fields.xml")
    res = extract_xml_to_dict(regular_fields_xml)
    assert res == {
        "Regular": {
            "SkjemaData": {
                "omsForrigePerPrefill": "4545",
                "omsVirksomhetPerioden": "6661",
                "ikkeEksisterende": None,
            }
        }
    }


def test_map_alias_frozen() -> None:
    import datetime

    from ssb_altinn_form_tools.default_form_processor import DefaultFormProcessor
    from ssb_altinn_form_tools.models import ContactInfo
    from ssb_altinn_form_tools.models import ExtractedForm
    from ssb_altinn_form_tools.models import FormData
    from ssb_altinn_form_tools.models import FormReception
    from ssb_altinn_form_tools.models import Unit

    reception = FormReception(
        start_dato=datetime.datetime(2026, 1, 1),
        slutt_dato=datetime.datetime(2026, 12, 31),
        iso_periode="2026",
        skjema="RA-1234",
        ident="123456789",
        refnr="ref-123",
        dato_mottatt=datetime.datetime(2026, 12, 1),
        kommentar="",
        aktiv=True,
    )
    contact_info = ContactInfo(
        iso_periode="2026",
        skjema="RA-1234",
        ident="123456789",
        refnr="ref-123",
    )
    unit = Unit(
        iso_periode="2026",
        ident="123456789",
        skjema="RA-1234",
    )
    form_data = [
        FormData(
            feltsti="path.to.field",
            feltnavn="field_name",
            verdi="some_value",
            iso_periode="2026",
            skjema="RA-1234",
            ident="123456789",
            refnr="ref-123",
        )
    ]
    extracted_form = ExtractedForm(
        reception=reception,
        contact_info=contact_info,
        unit=unit,
        unit_info=[],
        form_data=form_data,
    )

    from unittest.mock import MagicMock

    processor = DefaultFormProcessor(
        form_name="dummy",
        form_base_path="dummy",
        extractor=MagicMock(),
        connector=MagicMock(),
    )

    processor._map_alias({"field_name": "alias_name"}, extracted_form)
    assert extracted_form.form_data[0].alias == "alias_name"
