import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from reference_registry import (
    ValidationError,
    initialize_database,
    load_pack,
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
    @staticmethod
    def _registry_snapshot(connection):
        table_counts = {
            table: connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in (
                "pack_versions",
                "active_packs",
                "sources",
                "passages",
                "answer_points",
                "codes",
            )
        }
        active_packs = {
            row["profile_id"]: row["pack_version_id"]
            for row in connection.execute(
                "SELECT profile_id, pack_version_id FROM active_packs"
            )
        }
        return table_counts, active_packs

    def test_starter_packs_validate_and_trace_children_to_sources(self):
        fixture_dir = Path(__file__).parents[1] / "fixtures" / "references"
        expected = {
            "dubai_v1.json": (
                "DUBAI_OUTPATIENT",
                "DEMO-DXB-GUIDE-R1",
                "DEMO-DXB-R1-P1",
                "Check for the blue marker.",
                "2026-07-01",
            ),
            "us_v1.json": (
                "US_MEDICARE_FFS",
                "US-DEMO-MEDICARE-GUIDE-R1",
                "DEMO-US-R1-P1",
                "Check for the green marker.",
                None,
            ),
        }

        for filename, (
            profile_id,
            revision_id,
            passage_id,
            answer_text,
            effective_to,
        ) in expected.items():
            with self.subTest(pack=filename):
                pack = load_pack(fixture_dir / filename)
                self.assertEqual(pack["profile_id"], profile_id)
                self.assertEqual(pack["sources"][0]["revision_id"], revision_id)
                self.assertEqual(pack["sources"][0]["effective_to"], effective_to)

                passage_by_id = {
                    passage["passage_id"]: passage for passage in pack["passages"]
                }
                source_by_revision = {
                    source["revision_id"]: source for source in pack["sources"]
                }
                for child in pack["answer_points"] + pack["codes"]:
                    passage = passage_by_id[child["passage_id"]]
                    source = source_by_revision[passage["revision_id"]]
                    self.assertEqual(passage["passage_id"], passage_id)
                    self.assertEqual(source["revision_id"], revision_id)
                    self.assertEqual(passage["locator"], "Synthetic section 1")
                self.assertEqual(pack["answer_points"][0]["text"], answer_text)
                self.assertEqual(pack["codes"][0]["code"], "00017")

    def test_answered_us_question_fixtures_resolve_against_us_pack(self):
        repository_root = Path(__file__).parents[1]
        pack = load_pack(
            repository_root / "fixtures" / "references" / "us_v1.json"
        )
        with (repository_root / "fixtures" / "questions" / "dev_cases.json").open(
            encoding="utf-8"
        ) as fixture_file:
            cases = json.load(fixture_file)

        us_cases = [
            case
            for case in cases
            if case["profile_id"] == "US_MEDICARE_FFS"
            and case["expected"]["status"] == "ANSWERED"
        ]
        self.assertEqual(
            {case["case_id"] for case in us_cases},
            {"us-medicare-code-lookup", "documentation-check"},
        )
        passage_ids = {passage["passage_id"] for passage in pack["passages"]}
        for case in us_cases:
            with self.subTest(case_id=case["case_id"]):
                expected_passage_ids = case["expected"]["passage_ids"]
                self.assertTrue(
                    set(expected_passage_ids).issubset(passage_ids)
                )

                if case["question_type"] == "CODE_LOOKUP":
                    matching_codes = [
                        entry
                        for entry in pack["codes"]
                        if entry["code"] == case["context"]["code"]
                        and entry["code_system"]
                        == case["context"]["code_system"]
                    ]
                    self.assertEqual(
                        [entry["passage_id"] for entry in matching_codes],
                        expected_passage_ids,
                    )
                elif case["question_type"] == "DOCUMENTATION_CHECK":
                    self.assertEqual(
                        [case["context"]["topic_or_reference"]],
                        expected_passage_ids,
                    )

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

    def test_whitespace_locator_is_rejected_and_exact_code_is_preserved(self):
        pack = valid_pack()
        pack["passages"][0]["locator"] = "   "
        with self.assertRaisesRegex(
            ValidationError,
            "passages\\[0\\]\\.locator: must be a non-empty string",
        ):
            validate_pack(pack)

        pack = valid_pack()
        validated = validate_pack(pack)
        self.assertEqual(validated["codes"][0]["code"], "00017")

    def test_multiple_revisions_of_same_source_are_allowed(self):
        pack = valid_pack()
        first = pack["sources"][0]
        second = {
            **first,
            "revision_id": "DEMO-SOURCE-R2",
            "edition": "2",
            "effective_from": "2026-07-01",
            "effective_to": None,
        }
        first["effective_to"] = "2026-07-01"
        pack["sources"].append(second)

        validated = validate_pack(pack)
        self.assertEqual(
            [source["revision_id"] for source in validated["sources"]],
            ["DEMO-SOURCE-R1", "DEMO-SOURCE-R2"],
        )

    def test_duplicate_revision_id_is_rejected(self):
        pack = valid_pack()
        duplicate = {**pack["sources"][0], "edition": "2"}
        pack["sources"].append(duplicate)
        with self.assertRaisesRegex(
            ValidationError,
            "sources\\[1\\]\\.revision_id: duplicate ID",
        ):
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

    def test_database_allows_revisions_but_rejects_duplicate_revision(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            connection = initialize_database(db_path)
            connection.execute(
                """
                INSERT INTO pack_versions
                    (schema_version, pack_id, version, profile_id, digest)
                VALUES (?, ?, ?, ?, ?)
                """,
                (1, "test-demo", 1, "DUBAI_OUTPATIENT", "digest"),
            )
            pack_version_id = connection.execute(
                "SELECT id FROM pack_versions"
            ).fetchone()["id"]
            source_columns = """
                pack_version_id, source_id, revision_id, authority, title,
                edition, setting, approval, permitted_use, payer_scope,
                payer_id, effective_from, effective_to, source_url
            """
            connection.execute(
                f"""
                INSERT INTO sources ({source_columns})
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pack_version_id, "DEMO-SOURCE", "DEMO-SOURCE-R1",
                    "Authority", "Title", "1", "PROFESSIONAL", "APPROVED",
                    "SYNTHETIC_DEMO_ONLY", "PROFILE_WIDE", None,
                    "2026-01-01", "2026-07-01", None,
                ),
            )
            connection.execute(
                f"""
                INSERT INTO sources ({source_columns})
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pack_version_id, "DEMO-SOURCE", "DEMO-SOURCE-R2",
                    "Authority", "Title", "2", "PROFESSIONAL", "APPROVED",
                    "SYNTHETIC_DEMO_ONLY", "PROFILE_WIDE", None,
                    "2026-07-01", None, None,
                ),
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    f"""
                    INSERT INTO sources ({source_columns})
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pack_version_id, "DEMO-SOURCE", "DEMO-SOURCE-R2",
                        "Authority", "Title", "3", "PROFESSIONAL", "APPROVED",
                        "SYNTHETIC_DEMO_ONLY", "PROFILE_WIDE", None,
                        "2026-07-02", None, None,
                    ),
                )
            connection.close()

    def test_database_rejects_active_pack_profile_mismatch(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            connection = initialize_database(db_path)
            connection.execute(
                """
                INSERT INTO pack_versions
                    (schema_version, pack_id, version, profile_id, digest)
                VALUES (1, 'us-pack', 1, 'US_MEDICARE_FFS', 'digest')
                """
            )
            us_pack_id = connection.execute(
                "SELECT id FROM pack_versions"
            ).fetchone()["id"]
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO active_packs (profile_id, pack_version_id)
                    VALUES ('DUBAI_OUTPATIENT', ?)
                    """,
                    (us_pack_id,),
                )
            connection.close()

    def test_publish_replay_exact_lookup_and_date_history(self):
        from reference_registry import lookup_code, publish_pack, read_candidates

        repository_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            dubai_v1 = repository_root / "fixtures/references/dubai_v1.json"
            dubai_v2 = repository_root / "fixtures/references/dubai_v2.json"
            us_v1 = repository_root / "fixtures/references/us_v1.json"

            self.assertIn("PUBLISHED", publish_pack(db_path, dubai_v1))
            self.assertIn("PUBLISHED", publish_pack(db_path, us_v1))
            self.assertIn("PUBLISHED", publish_pack(db_path, dubai_v2))
            replay = publish_pack(db_path, dubai_v1)
            self.assertIn("ALREADY_IMPORTED", replay)

            connection = initialize_database(db_path)
            rows = lookup_code(
                connection, "DUBAI_OUTPATIENT",
                "DEMO_PROCEDURE", "1", "00017",
            )
            self.assertEqual(
                {row["revision_id"] for row in rows},
                {"DEMO-DXB-GUIDE-R1", "DEMO-DXB-GUIDE-R2"},
            )
            short_rows = lookup_code(
                connection, "DUBAI_OUTPATIENT",
                "DEMO_PROCEDURE", "1", "17",
            )
            self.assertEqual(len(short_rows), 1)
            self.assertEqual(short_rows[0]["code"], "17")
            self.assertEqual(lookup_code(
                connection, "DUBAI_OUTPATIENT",
                "DEMO_PROCEDURE", "1", "UNKNOWN",
            ), [])

            before = read_candidates(
                connection, "DUBAI_OUTPATIENT", "2026-06-30",
            )
            on_date = read_candidates(
                connection, "DUBAI_OUTPATIENT", "2026-07-01",
            )
            us = read_candidates(
                connection, "US_MEDICARE_FFS", "2026-07-01",
            )
            self.assertEqual(before[0]["answer_id"], "DEMO-DXB-R1-A1")
            self.assertEqual(on_date[0]["answer_id"], "DEMO-DXB-R2-A1")
            self.assertEqual(us[0]["revision_id"], "US-DEMO-MEDICARE-GUIDE-R1")
            connection.close()

    def test_conflict_rejection_keeps_previous_active_snapshot(self):
        from reference_registry import PublishError, publish_pack

        repository_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            dubai_v1 = repository_root / "fixtures/references/dubai_v1.json"
            dubai_v2 = repository_root / "fixtures/references/dubai_v2.json"
            conflict = repository_root / "fixtures/references/dubai_conflict.json"

            publish_pack(db_path, dubai_v1)
            publish_pack(db_path, dubai_v2)
            with self.assertRaisesRegex(PublishError, "OVERLAP_CONFLICT"):
                publish_pack(db_path, conflict)

            connection = initialize_database(db_path)
            active = connection.execute(
                """
                SELECT pv.version
                FROM active_packs ap
                JOIN pack_versions pv ON pv.id = ap.pack_version_id
                WHERE ap.profile_id = 'DUBAI_OUTPATIENT'
                """
            ).fetchone()
            self.assertEqual(active["version"], 2)
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM pack_versions"
                ).fetchone()[0],
                2,
            )
            connection.close()

    def test_changed_bytes_at_imported_version_are_rejected_without_state_change(self):
        from reference_registry import PublishError, publish_pack

        repository_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            dubai_v1 = repository_root / "fixtures/references/dubai_v1.json"
            us_v1 = repository_root / "fixtures/references/us_v1.json"
            publish_pack(db_path, dubai_v1)
            publish_pack(db_path, us_v1)

            changed_pack = load_pack(dubai_v1)
            changed_pack["passages"][0]["text"] += " Changed bytes."
            self.assertEqual(changed_pack["version"], 1)
            changed_path = Path(temp_dir) / "changed-dubai-v1.json"
            changed_path.write_text(
                json.dumps(changed_pack), encoding="utf-8"
            )

            connection = initialize_database(db_path)
            before = self._registry_snapshot(connection)
            connection.close()

            with self.assertRaisesRegex(PublishError, "VERSION_COLLISION"):
                publish_pack(db_path, changed_path)

            connection = initialize_database(db_path)
            self.assertEqual(self._registry_snapshot(connection), before)
            connection.close()

    def test_write_failure_rolls_back_rows_and_active_pointers(self):
        from reference_registry import publish_pack

        repository_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "registry.sqlite"
            dubai_v1 = repository_root / "fixtures/references/dubai_v1.json"
            dubai_v2 = repository_root / "fixtures/references/dubai_v2.json"
            us_v1 = repository_root / "fixtures/references/us_v1.json"
            publish_pack(db_path, dubai_v1)
            publish_pack(db_path, us_v1)

            connection = initialize_database(db_path)
            connection.execute(
                """
                CREATE TRIGGER fail_passage_insert
                BEFORE INSERT ON passages
                WHEN EXISTS (
                    SELECT 1 FROM sources
                    WHERE pack_version_id = NEW.pack_version_id
                )
                BEGIN
                    SELECT RAISE(ABORT, 'forced write failure');
                END
                """
            )
            connection.commit()
            before = self._registry_snapshot(connection)
            connection.close()

            with self.assertRaisesRegex(
                sqlite3.IntegrityError, "forced write failure"
            ):
                publish_pack(db_path, dubai_v2)

            connection = initialize_database(db_path)
            self.assertEqual(self._registry_snapshot(connection), before)
            connection.close()

    def test_unrelated_payer_rule_does_not_require_payer_context(self):
        from reference_registry import publish_pack, read_candidates

        pack = valid_pack()
        pack["passages"][0]["rule_key"] = "DEMO-DOCUMENT-CHECK"
        pack["sources"].append({
            **pack["sources"][0],
            "source_id": "OTHER-SOURCE",
            "revision_id": "OTHER-SOURCE-R1",
            "payer_scope": "PAYER",
            "payer_id": "PAYER-1",
        })
        pack["passages"].append({
            "passage_id": "OTHER-RULE-P1",
            "revision_id": "OTHER-SOURCE-R1",
            "rule_key": "OTHER-RULE",
            "locator": "Synthetic section 2",
            "text": "Other rule synthetic text.",
        })

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_path = Path(temp_dir) / "payer-other-rule.json"
            pack_path.write_text(json.dumps(pack), encoding="utf-8")
            db_path = Path(temp_dir) / "registry.sqlite"
            publish_pack(db_path, pack_path)

            connection = initialize_database(db_path)
            result = read_candidates(
                connection,
                "DUBAI_OUTPATIENT",
                "2026-07-01",
                rule_key="DEMO-DOCUMENT-CHECK",
            )
            self.assertEqual(
                [row["passage_id"] for row in result], ["DEMO-P1"]
            )
            self.assertFalse(result.payer_context_required)
            connection.close()

    def test_requested_payer_rule_requires_missing_payer_context(self):
        from reference_registry import publish_pack, read_candidates

        pack = valid_pack()
        pack["passages"][0]["rule_key"] = "DEMO-DOCUMENT-CHECK"
        pack["sources"][0]["payer_scope"] = "PAYER"
        pack["sources"][0]["payer_id"] = "PAYER-1"

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_path = Path(temp_dir) / "payer-requested-rule.json"
            pack_path.write_text(json.dumps(pack), encoding="utf-8")
            db_path = Path(temp_dir) / "registry.sqlite"
            publish_pack(db_path, pack_path)

            connection = initialize_database(db_path)
            result = read_candidates(
                connection,
                "DUBAI_OUTPATIENT",
                "2026-07-01",
                rule_key="DEMO-DOCUMENT-CHECK",
            )
            self.assertEqual(result, [])
            self.assertTrue(result.payer_context_required)
            connection.close()


if __name__ == "__main__":
    unittest.main()
