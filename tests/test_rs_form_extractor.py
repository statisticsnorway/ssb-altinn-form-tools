from pathlib import Path

import pytest
from pydantic import ValidationError

from ssb_altinn_form_tools.default_form_extractor import DefaultFormExtractor
from ssb_altinn_form_tools.default_form_processor import extract_xml_to_dict
from ssb_altinn_form_tools.meta_form_extractor import InputFormType
from ssb_altinn_form_tools.models import FormJsonData
from ssb_altinn_form_tools.rs_form_extractor import RSFormExtractor

from .utils import Form
from .utils import load_expected_data

RS_FORMS = [form for form in load_expected_data() if form.extractor == "rs"]


def _load_form(form: Form, xml_path: Path) -> tuple[InputFormType, FormJsonData]:
    json_path = xml_path.with_name(
        xml_path.name.replace("xml", "json").replace("form", "meta")
    )
    json_data = FormJsonData.model_validate_json(json_path.read_text())
    form_dict = extract_xml_to_dict(xml_path, array_fields=form.forced_array)[
        form.form_info.form_name_a3_format
    ]
    return form_dict, json_data


def test_rs_forms_exist() -> None:
    assert len(RS_FORMS) != 0


@pytest.mark.parametrize("form", RS_FORMS, ids=lambda form: form.form_name)
def test_default_extractor_fails_on_rs_forms(form: Form) -> None:
    for xml_path in form.form_info.xml_paths:
        form_dict, json_data = _load_form(form, xml_path)
        try:
            DefaultFormExtractor().extract_form(form_dict, json_data)
        except ValidationError:
            continue
        pytest.fail(
            f"DefaultFormExtractor processed {xml_path}. "
            "RSFormExtractor may be redundant for RS-forms."
        )


@pytest.mark.parametrize("form", RS_FORMS, ids=lambda form: form.form_name)
def test_rs_extractor(form: Form) -> None:
    for xml_path in form.form_info.xml_paths:
        form_dict, json_data = _load_form(form, xml_path)
        intern_info = form_dict["InternInfo"]
        assert isinstance(intern_info, dict)

        extracted = RSFormExtractor().extract_form(form_dict, json_data)

        assert extracted.reception.ident == intern_info["enhetsOrgNr"]
        assert "enhetsIdent" not in intern_info
        assert "enhetsIdent" not in [info.variabel for info in extracted.unit_info]
        assert all(
            info.ident == intern_info["enhetsOrgNr"] for info in extracted.unit_info
        )


def test_rs_extractor_empty_contact_info() -> None:
    contact = RSFormExtractor().extract_contact_info(
        {"Kontakt": None},
        form="RS-0788",
        ident="964965226",
        refnr="08a2613f2743",
        iso_periode="2023-06",
    )

    assert contact.ident == "964965226"
    assert contact.kontaktperson is None
    assert contact.epost is None
    assert contact.telefon is None
    assert contact.bekreftet_kontaktinfo is False
