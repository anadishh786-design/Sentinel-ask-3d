import json
import tempfile
import unittest
from pathlib import Path

from reference_registry import (
    ValidationError,
    initialize_database,
    validate_pack,
)


def valid_pack():
    return {
        "schema_version": 1,
        "pack_id": "test-demo",
        "version": 1,
        "profile_id": "DUBAI_OUTPATIENT",
        "sources": [{
            "source_id": "DEMO-SOURCE",
            "revision_id": "DEMO-SOURCE-R1",
            "authority": "SBN synthetic fixture",
            "title": "Demonstration guide",
            "edition": "1",
            "setting": "PROFESSIONAL",
            "approval": "APPROVED",
            "permitted_use": "SYNTHETIC_DEMO_ONLY",
            "payer_scope": "PROFILE_WIDE",
            "effective_from": "2026-01-01",
            "effective_to": None,
        }],
        "passages": [{
            "passage_id": "DEMO-P1",
            "revision_id": "DEMO-SOURCE-R1",
            "rule_key": "DEMO-RULE",
            "locator": "Synthetic section 1",
            "text": "Synthetic text.",
        }],
        "answer_points": [{
            "answer_id": "DEMO-A1",
            "passage_id": "DEMO-P1",
            "text": "Synthetic answer.",
        }],
        "codes": [{
            "code_system": "DEMO_PROCEDURE",
            "code_set_version": "1",
            "code": "00017",
            "label": "Synthetic procedure",
            "passage_id": "DEMO-P1",
        }],
    }


class ReferenceRegistryTests(unittest.TestCase):
    def test_valid_metadata_loads(self):
        self.assertEqual(validate_pack(valid_pack())["pack_id"], "test-demo")

    def test_unknown_profile_has_clear_error(self):
        pack = valid_pack()
        pack["profile_id"] = "OTHER"
        with self.assertRaisesRegex(ValidationError, "profile_id: unknown profile"):
            validate_pack(pack)

    def test_invalid_and_reversed_dates_are_rejected(self):
        pack = valid_pack()
        pack["sources"][0]["effective_from"] = "2026-02-30"
        with self.assertRaisesRegex(ValidationError, "sources\\[0\\]\\.effective_from"):
            validate_pack(pack)

        pack = valid_pack()
        pack["sources"][0]["effective_from"] = "2026-07-02"
        pack["sources"][0]["effective_to"] = "2026-07-01"
        with self.assertRaisesRegex(ValidationError, "effective_from"):
            validate_pack(pack)

    def test_missing_locator_is_rejected(self):
        pack = valid_pack()
        del pack["passages"][0]["locator"]
        with self.assertRaisesRegex(ValidationError, "passages\\[0\\]\\.locator"):
            validate_pack(pack)

    def test_missing_effective_to_is_rejected_but_null_is_allowed(self):
        pack = valid_pack()
        del pack["sources"][0]["effective_to"]
        with self.assertRaisesRegex(
            ValidationError, "sources\\[0\\]\\.effective_to"
        ):
            validate_pack(pack)

        pack = valid_pack()
        pack["sources"][0]["effective_to"] = None
        self.assertIsNone(validate_pack(pack)["sources"][0]["effective_to"])

    def test_payer_scope_rules_are_validated(self):
        pack = valid_pack()
        pack["sources"][0]["payer_scope"] = "PAYER"
        with self.assertRaisesRegex(
            ValidationError, "sources\\[0\\]\\.payer_id"
        ):
            validate_pack(pack)

        pack = valid_pack()
        pack["sources"][0]["payer_scope"] = "PAYER"
        pack["sources"][0]["payer_id"] = "PAYER-1"
        self.assertEqual(
            validate_pack(pack)["sources"][0]["payer_id"], "PAYER-1"
        )

        pack = valid_pack()
        pack["sources"][0]["payer_id"] = "PAYER-1"
        with self.assertRaisesRegex(
            ValidationError, "sources\\[0\\]\\.payer_id"
        ):
            validate_pack(pack)

    def test_numeric_code_and_dangling_reference_are_rejected(self):
        pack = valid_pack()
        pack["codes"][0]["code"] = 17
        with self.assertRaisesRegex(ValidationError, "codes\\[0\\]\\.code"):
            validate_pack(pack)

        pack = valid_pack()
        pack["answer_points"][0]["passage_id"] = "MISSING-PASSAGE"
        with self.assertRaisesRegex(ValidationError, "dangling reference"):
            validate_pack(pack)

    def test_database_initializes_registry_tables(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            connection = initialize_database(db_path)
            names = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            self.assertEqual(
                {
                    "pack_versions",
                    "active_packs",
                    "sources",
                    "passages",
                    "answer_points",
                    "codes",
                }.issubset(names),
                True,
            )
            self.assertEqual(
                connection.execute("PRAGMA foreign_keys").fetchone()[0], 1
            )
            connection.close()


if __name__ == "__main__":
    unittest.main()
