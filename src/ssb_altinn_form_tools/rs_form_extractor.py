import logging

from .default_form_extractor import DefaultFormExtractor
from .meta_form_extractor import InputFormType
from .models import ContactInfo
from .models import FormJsonData
from .models import FormReception

logger = logging.getLogger(__name__)


class RSFormExtractor(DefaultFormExtractor):
    """Extractor for RS-forms.

    RS-forms share the structure of RA-forms, but differ in ways that make
    `DefaultFormExtractor` fail:

    - ``InternInfo`` has no ``enhetsIdent``. The unit is identified by
      ``enhetsOrgNr`` instead.
    - ``Kontakt`` may be empty.
    """

    def extract_form_reception(
        self, form_dict_data: InputFormType, json_data: FormJsonData
    ) -> FormReception:
        """Extracts reception metadata, using ``enhetsOrgNr`` as the unit ident.

        Args:
            form_dict_data: Raw form content containing an ``InternInfo`` dictionary.
            json_data: Supplementary form metadata received from JSON.

        Returns:
            FormReception: Reception metadata for the form.

        Raises:
            TypeError: If ``InternInfo`` is not a dict.
        """
        intern_info = form_dict_data["InternInfo"]
        if not isinstance(intern_info, dict):
            raise TypeError(
                f"InternInfo must be type dict. Is type '{type(intern_info)}'"
            )

        if "enhetsIdent" in intern_info:
            return super().extract_form_reception(form_dict_data, json_data)

        # Copy so the ident is not picked up as an extra unit info row.
        patched = {
            **form_dict_data,
            "InternInfo": {
                **intern_info,
                "enhetsIdent": intern_info.get("enhetsOrgNr"),
            },
        }
        return super().extract_form_reception(patched, json_data)

    def extract_contact_info(
        self,
        form_dict_data: InputFormType,
        form: str,
        ident: str,
        refnr: str,
        iso_periode: str,
    ) -> ContactInfo:
        """Extracts contact info, allowing an empty ``Kontakt`` section.

        Args:
            form_dict_data: XML-data in list or dict form.
            form: The name of the form (RS-number).
            ident: The id of the unit.
            refnr: The id number of the form.
            iso_periode: Registered iso_periode.

        Returns:
            ContactInfo: Contact info, with only identifying fields set if
            ``Kontakt`` is empty.
        """
        if not form_dict_data.get("Kontakt"):
            return ContactInfo(
                skjema=form, ident=ident, refnr=refnr, iso_periode=iso_periode
            )
        return super().extract_contact_info(
            form_dict_data, form, ident, refnr, iso_periode
        )
