import glob
import logging
import shutil
from pathlib import Path
from typing import Any

import xmltodict
from pydantic import BaseModel

from ssb_altinn_form_tools.meta_form_extractor import MetaFormExtractor
from ssb_altinn_form_tools.meta_form_processor import MetaFormProcessor
from ssb_altinn_form_tools.meta_storage_connector import MetaStorageConnector
from ssb_altinn_form_tools.models import ExtractedForm
from ssb_altinn_form_tools.models import FormJsonData
from ssb_altinn_form_tools.models import OptionMetadataModel
from ssb_altinn_form_tools.models import OptionModel
from ssb_altinn_form_tools.models import OptionNodes
from ssb_altinn_form_tools.utils.form_metadata import FormMetadata

logger = logging.getLogger(__name__)

# {
#    "options_id": "test_id",
#    "options": [{"label": "label", "value": "value"}],
#    "node_name": ["node_1", "node_2"],
# }


class ManualOptionMapping(BaseModel):
    """Data model for manually register options."""

    options_id: str
    options: list[OptionModel]
    node_names: list[str]


def extract_xml_to_dict(
    xml_path: Path, array_fields: list[str] | None = None
) -> dict[str, Any]:
    """Function for reading an xml file and transforming it to a dictionary.

    Function is separated to enable testing.
    """
    xml_string = xml_path.read_text(encoding="utf-8")
    dictionary: dict[str, Any] = xmltodict.parse(
        xml_string, force_list=array_fields, xml_attribs=False, encoding="utf-8"
    )
    if not all(isinstance(key, str) for key in dictionary):
        raise TypeError("Not all keys are of type 'str'.")
    return dictionary


class DefaultFormProcessor(MetaFormProcessor):
    """Default processor for scanning, extracting, and persisting forms.

    This processor locates XML form files on disk, parses them into dictionaries,
    extracts structured models via a `MetaFormExtractor`, optionally applies
    alias and checkbox mapping, and persists the results through a
    `MetaStorageConnector` using transactional semantics.
    """

    def __init__(
        self,
        form_name: str,
        form_base_path: str,
        extractor: MetaFormExtractor,
        connector: MetaStorageConnector,
        alias_mapping: dict[str, str] | None = None,
        checkbox_mapping: (
            list[ManualOptionMapping] | list[dict[str, Any]] | None
        ) = None,
        ra_version: int | None = None,
        alternative_glob_path: str | None = None,
        move_processed: bool = False
    ) -> None:
        """Initializes the default form processor.

        Example checkbox_mapping:
            >>> mapping = {
            >>>   "options_id": "test_id",
            >>>   "options": [{"label": "label", "value": "value"}],
            >>>   "node_names": ["node_1", "node_2"],
            >>> }

        Args:
            form_name: Canonical form name used to build the top-level XML key.
            form_base_path: Base directory where XML form files reside.
            extractor: Extractor that converts parsed XML
                dictionaries to domain models.
            connector: Storage connector for validating and
                inserting extracted data.
            alias_mapping: Optional mapping from field
                names (``feltnavn``) to user-friendly aliases to be set on each
                corresponding `FormData` entry.
            checkbox_mapping: Optional mapping for manually adding
                multi-select fields whose values are encoded as comma-separated strings.
            ra_version: An optional argument denoting which data-version
                of the form to use. This is automatically set to 1 if no argument is
                provided.
            alternative_glob_path: Globbable path to all forms. Eg. '/**/*.xml'.
                We try to automatically discover forms based on the standard directory structure
                provided by team suv. If you another directory structure, this argument can be set.
            move_processed: If true, will move processed folders to a _processed folder at det form root.
                This improves globbing times. Will default to true at one point.
        """
        self._extractor = extractor
        self._connector = connector
        self._form_base_path = form_base_path
        self._form_data_key = f"A3_{form_name}_M"
        self._form_name = form_name
        self._alias_mapping = alias_mapping
        self._ra_version = ra_version
        self._move_processed = move_processed
        self._glob_path = (
            alternative_glob_path
            if alternative_glob_path
            else f"{self._form_base_path}/**/**/**/**/*.xml"
        )

        self._metadata_helper = FormMetadata(form_name, ra_version)
        if checkbox_mapping:
            self._checkbox_mapping = [
                ManualOptionMapping.model_validate(mapping)
                for mapping in checkbox_mapping
            ]
        else:
            self._checkbox_mapping = []

    def _find_forms(self) -> list[str]:
        """Finds XML forms recursively under the configured base path.

        Returns:
            list[str]: A list of file paths to XML form files discovered
            within the base directory (searched recursively).
        """
        all_files = glob.glob(self._glob_path)
        return [
            f
            for f in all_files
            if not any(part.endswith("_processed") for part in Path(f).parts)
        ]

    def _map_alias(
        self, mapping: dict[str, str], extracted_form: ExtractedForm
    ) -> None:
        """Applies alias mapping to `ExtractedForm.form_data` in place.

        Each `FormData` entry whose ``feltnavn`` matches a key in `mapping` will
        have its `alias` set to the corresponding mapped string.

        Args:
            mapping: Mapping from original field names to aliases.
            extracted_form: The extracted form whose `form_data`
                list will be updated.

        Side Effects:
            Mutates `extracted_form.form_data` by setting the `alias` field where
            applicable.
        """
        for idx, item in enumerate(extracted_form.form_data):
            if item.feltnavn in mapping:
                alias = mapping.get(item.feltnavn)
                if alias:
                    assert isinstance(alias, str)
                    extracted_form.form_data[idx] = item.model_copy(
                        update={"alias": alias}
                    )

    def _process_form(
        self, xml_path: Path, json_data: FormJsonData
    ) -> ExtractedForm | None:
        """Parses, extracts, transforms, and persists a single form if it is new.

        The method checks if a form (by `altinn_reference`) is new via the
        connector. If new, it:
          1. Reads and parses the XML.
          2. Extracts domain models using the configured extractor.
          3. Applies alias and checkbox mappings, if configured.
          4. Inserts data using a transaction (contact info, form data, reception,
             unit, unit info). On failure, the transaction is rolled back.

        Args:
            xml_path: Path to the XML form file.
            json_data: Supplemental JSON metadata for the form.

        Returns:
            ExtractedForm | None: The extracted form if it was processed and
            inserted; otherwise `None` when the form is not new.

        Logging:
            - Logs an info message when the form is inserted or skipped.
            - Logs debug details of the extracted data upon successful commit.
            - Logs errors and emits a rollback notice if an exception occurs.
        """
        is_new = self._connector.validate_form_is_new(json_data.altinn_reference)

        if is_new:
            dictionary = extract_xml_to_dict(xml_path, array_fields=self.array_fields)[
                self._form_data_key
            ]
            extracted_form = self._extractor.extract_form(dictionary, json_data)

            if self._alias_mapping:
                self._map_alias(self._alias_mapping, extracted_form)
            return extracted_form

        else:
            logger.info(
                f"Skipped inserting form with refernce {json_data.altinn_reference} since it already exists"
            )
        return None

    def _move_folder_to_processed(self, folder: Path) -> Path:
        """Moves a directory to a sibling directory ending with '_processed' or under a separate processed root, cleaning up empty parent folders."""
        if not folder.exists():
            return folder

        base_path_obj = Path(self._form_base_path)
        try:
            relative_path = folder.relative_to(base_path_obj)
            processed_base = Path(f"{self._form_base_path}_processed")
            processed_folder = processed_base / relative_path
        except ValueError:
            # Fallback to sibling with _processed if folder is not under self._form_base_path
            processed_folder = folder.with_name(f"{folder.name}_processed")

        # Ensure target parent directories exist
        processed_folder.parent.mkdir(parents=True, exist_ok=True)

        if processed_folder.exists():
            if processed_folder.is_dir():
                shutil.rmtree(processed_folder)
            else:
                processed_folder.unlink()

        shutil.move(str(folder), str(processed_folder))

        # Clean up empty parent directories of the source folder recursively
        parent = folder.parent
        while parent != base_path_obj and parent.exists():
            try:
                # Check if parent is a directory and is empty
                if parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
                    parent = parent.parent
                else:
                    break
            except OSError:
                break

        return processed_folder

    def _process_forms(self, forms: list[str]) -> None:
        """Processes a collection of form file paths.

        For each XML path, this method derives the corresponding JSON metadata
        file (by replacing suffixes), validates the JSON, and then processes
        the form via `_process_form`.

        Args:
            forms: List of XML file paths to process.
        """
        new_forms: list[ExtractedForm] = []
        new_form_folders: set[Path] = set()
        skipped_folders: set[Path] = set()

        for form in forms:
            file_path = Path(form)

            json_name = file_path.name.replace("xml", "json").replace("form", "meta")
            json_path = file_path.with_name(json_name)
            if json_path.exists() is False:
                continue
            json_data = FormJsonData.model_validate_json(json_path.read_text())
            extracted_form = self._process_form(file_path, json_data)
            if extracted_form:
                new_forms.append(extracted_form)
                new_form_folders.add(file_path.parent)
            else:
                skipped_folders.add(file_path.parent)

        # Deduplicate folders: if a folder has both new and skipped forms, handle it as new
        skipped_folders = skipped_folders - new_form_folders

        self._connector.begin_transaction()
        try:
            form_data = []
            unit_info = []
            periods = []
            for form_to_insert in new_forms:
                form_data.extend(form_to_insert.form_data)
                unit_info.extend(form_to_insert.unit_info)
                periods.append(form_to_insert.reception.iso_periode)

            self._connector.insert_unit(
                list(set([form_to_insert.unit for form_to_insert in new_forms]))
            )

            self._connector.insert_unit_info(list(set(unit_info)))

            self._connector.insert_form_reception(
                [form_to_insert.reception for form_to_insert in new_forms]
            )

            self._connector.insert_contact_info(
                [form.contact_info for form in new_forms]
            )

            self._connector.insert_form_data(form_data)

            self._connector.insert_form_data_unedited(form_data)

            for period in set(periods):
                options_exists = self._connector.validate_options_exists(
                    self._form_name, period
                )
                if options_exists is False:
                    options_list = self._metadata_helper.extract_options_list(
                        self._form_name, period, self._ra_version
                    )

                    option_nodes = self._metadata_helper.extract_options_nodes(
                        self._form_name, period, self._ra_version
                    )

                    for mapping in self._checkbox_mapping:
                        option_nodes.append(
                            OptionNodes(
                                iso_periode=period,
                                skjema=self._form_name,
                                option_id=mapping.options_id,
                                node_list=set(mapping.node_names),
                            )
                        )
                        options_list.append(
                            OptionMetadataModel(
                                iso_periode=period,
                                skjema=self._form_name,
                                options_id=mapping.options_id,
                                options=mapping.options,
                                node_name="",
                            )
                        )
                    self._connector.insert_option_node(option_nodes)
                    self._connector.insert_option_list(options_list)

        except Exception as e:
            self._connector.rollback()
            logger.exception(e)
            logger.error("Due to the previous error the insert was rolled back")
        else:
            self._connector.commit()
            inserted_form_ids = [
                form_to_insert.reception.refnr for form_to_insert in new_forms
            ]
            logger.info(f"Form {inserted_form_ids} was inserted into the database")

            # Move successfully processed new form folders
            if self._move_processed:
                for folder in new_form_folders:
                    try:
                        self._move_folder_to_processed(folder)
                    except Exception as move_err:
                        logger.exception(f"Failed to move folder {folder}: {move_err}")

                # Move skipped form folders
                for folder in skipped_folders:
                    try:
                        self._move_folder_to_processed(folder)
                    except Exception as move_err:
                        logger.exception(f"Failed to move skipped folder {folder}: {move_err}")

    def process_new_forms(self) -> None:
        """Finds and processes all new forms discovered under the base path.

        Workflow:
          1. Logs the start of processing for the configured form key.
          2. Finds all XML forms recursively.
          3. Ensures storage tables exist (idempotent).
          4. Processes each form and persists new entries.

        Side Effects:
            - Creates storage tables if they do not already exist.
            - Writes log messages at debug/info/warning levels.

        Logging:
            - Debug: start of processing and possibly downstream details.
            - Warning: if no forms are found.
        """
        logger.debug(f"Begin processing {self._form_data_key} forms")
        self.array_fields = self._metadata_helper.get_array_fields()
        forms = self._find_forms()
        if not forms:
            logger.warning(f"No forms found for glob path: {self._glob_path}")
        self._connector.begin_transaction()
        try:
            self._connector.create_tables_if_not_exists()
        except Exception as e:
            self._connector.rollback()
            logger.error("Create table was rolled back due to an error")
            raise e
        self._connector.commit()
        self._process_forms(forms)
