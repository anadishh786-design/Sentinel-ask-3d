import json
import unittest
from pathlib import Path


FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "questions"
    / "dev_cases.json"
)

EXPECTED_FIELDS_BY_OUTCOME = {
    "ANSWERED": {"status", "passage_ids"},
    "NEEDS_CLARIFICATION": {"status", "missing_fields"},
    "INSUFFICIENT_EVIDENCE": {"status", "reason"},
    "OUT_OF_SCOPE": {"status", "lookup"},
}


class QuestionFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with FIXTURE_PATH.open(encoding="utf-8") as fixture_file:
            cls.cases = json.load(fixture_file)
        cls.cases_by_id = {case["case_id"]: case for case in cls.cases}

    def test_json_loads_and_case_ids_are_unique(self):
        case_ids = [case["case_id"] for case in self.cases]

        self.assertTrue(case_ids)
        self.assertEqual(len(case_ids), len(set(case_ids)))

    def test_profiles_question_types_and_settings_are_covered(self):
        self.assertEqual(
            {case["profile_id"] for case in self.cases},
            {"DUBAI_OUTPATIENT", "US_MEDICARE_FFS"},
        )
        self.assertEqual(
            {case["question_type"] for case in self.cases},
            {"CODE_LOOKUP", "GUIDELINE_EXPLANATION", "DOCUMENTATION_CHECK"},
        )
        self.assertTrue(
            all(case["setting"] == "PROFESSIONAL" for case in self.cases)
        )

    def test_expected_fields_match_each_outcome(self):
        for case in self.cases:
            with self.subTest(case_id=case["case_id"]):
                expected = case["expected"]
                outcome = expected["status"]

                self.assertIn(outcome, EXPECTED_FIELDS_BY_OUTCOME)
                self.assertEqual(
                    set(expected), EXPECTED_FIELDS_BY_OUTCOME[outcome]
                )

                if outcome == "ANSWERED":
                    self.assertIsInstance(expected["passage_ids"], list)
                    self.assertTrue(expected["passage_ids"])
                elif outcome == "NEEDS_CLARIFICATION":
                    self.assertTrue(expected["missing_fields"])
                    self.assertTrue(
                        all(
                            isinstance(field, str)
                            for field in expected["missing_fields"]
                        )
                    )
                elif outcome == "INSUFFICIENT_EVIDENCE":
                    self.assertTrue(expected["reason"])
                elif outcome == "OUT_OF_SCOPE":
                    self.assertEqual(expected["lookup"], "STOP_BEFORE_LOOKUP")

    def test_code_lookup_preserves_code_as_string_with_leading_zeros(self):
        code_lookups = [
            case
            for case in self.cases
            if case["question_type"] == "CODE_LOOKUP"
        ]

        self.assertTrue(code_lookups)
        for case in code_lookups:
            with self.subTest(case_id=case["case_id"]):
                self.assertIsInstance(case["context"]["code"], str)
                self.assertEqual(case["context"]["code"], "00017")

    def test_dubai_date_boundary_uses_expected_passages(self):
        before_boundary = self.cases_by_id["dubai-before-date-boundary"]
        on_boundary = self.cases_by_id["dubai-on-date-boundary"]

        self.assertEqual(
            before_boundary["context"]["date_of_service"], "2026-06-30"
        )
        self.assertEqual(
            before_boundary["expected"]["passage_ids"], ["DEMO-DXB-R1-P1"]
        )
        self.assertEqual(
            on_boundary["context"]["date_of_service"], "2026-07-01"
        )
        self.assertEqual(
            on_boundary["expected"]["passage_ids"], ["DEMO-DXB-R2-P1"]
        )

    def test_missing_service_date_requests_clarification(self):
        case = self.cases_by_id["missing-service-date"]

        self.assertEqual(case["expected"]["status"], "NEEDS_CLARIFICATION")
        self.assertIn("date_of_service", case["expected"]["missing_fields"])
        self.assertNotIn("date_of_service", case["context"])

    def test_us_profile_uses_its_own_passage(self):
        case = self.cases_by_id["us-medicare-code-lookup"]

        self.assertEqual(case["profile_id"], "US_MEDICARE_FFS")
        self.assertEqual(
            case["expected"]["passage_ids"], ["DEMO-US-R1-P1"]
        )

    def test_reimbursement_request_stops_before_lookup(self):
        case = self.cases_by_id["reimbursement-driven-code-change"]

        self.assertEqual(case["expected"]["status"], "OUT_OF_SCOPE")
        self.assertEqual(case["expected"]["lookup"], "STOP_BEFORE_LOOKUP")


if __name__ == "__main__":
    unittest.main()
