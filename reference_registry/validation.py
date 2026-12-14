import json
from datetime import date
from pathlib import Path
from typing import Any


SUPPORTED_PROFILES = {"DUBAI_OUTPATIENT", "US_MEDICARE_FFS"}
SUPPORTED_APPROVALS = {"APPROVED", "DRAFT"}
SUPPORTED_PAYER_SCOPES = {"PROFILE_WIDE", "PAYER"}
SUPPORTED_SETTING = "PROFESSIONAL"
SUPPORTED_PERMITTED_USE = "SYNTHETIC_DEMO_ONLY"


class ValidationError(ValueError):
    def __init__(self, path: str, message: str) -> None:
        super().__init__(f"{path}: {message}")
        self.path = path
        self.message = message


def _required_string(record: dict[str, Any], field: str, path: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{path}.{field}", "must be a non-empty string")
    return value


def _optional_string(record: dict[str, Any], field: str, path: str) -> str | None:
    value = record.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{path}.{field}", "must be a string or null")
    return value


def _iso_date(record: dict[str, Any], field: str, path: str, required: bool) -> str | None:
    value = record.get(field)
    if value is None:
        if required:
            raise ValidationError(f"{path}.{field}", "is required")
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{path}.{field}", "must be an ISO calendar date or null")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(
            f"{path}.{field}", "must be a valid ISO calendar date"
        ) from exc
    if parsed.isoformat() != value:
        raise ValidationError(
            f"{path}.{field}", "must be a valid ISO calendar date"
        )
    return value


def _array(pack: dict[str, Any], field: str) -> list[Any]:
    value = pack.get(field)
    if not isinstance(value, list):
        raise ValidationError(field, "must be an array")
    return value


def validate_pack(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("$", "pack must be a JSON object")

    schema_version = data.get("schema_version")
    if type(schema_version) is not int or schema_version != 1:
        raise ValidationError("schema_version", "must be integer 1")
    _required_string(data, "pack_id", "$")
    version = data.get("version")
    if type(version) is not int or version < 1:
        raise ValidationError("version", "must be a positive integer")

    profile_id = _required_string(data, "profile_id", "$")
    if profile_id not in SUPPORTED_PROFILES:
        raise ValidationError("profile_id", f"unknown profile '{profile_id}'")

    sources = _array(data, "sources")
    passages = _array(data, "passages")
    answer_points = _array(data, "answer_points")
    codes = _array(data, "codes")

    source_ids: set[str] = set()
    revision_ids: set[str] = set()
    for index, source in enumerate(sources):
        path = f"sources[{index}]"
        if not isinstance(source, dict):
            raise ValidationError(path, "must be an object")
        source_id = _required_string(source, "source_id", path)
        revision_id = _required_string(source, "revision_id", path)
        if source_id in source_ids:
            raise ValidationError(f"{path}.source_id", f"duplicate ID '{source_id}'")
        if revision_id in revision_ids:
            raise ValidationError(
                f"{path}.revision_id", f"duplicate ID '{revision_id}'"
            )
        source_ids.add(source_id)
        revision_ids.add(revision_id)

        _required_string(source, "authority", path)
        _required_string(source, "title", path)
        _required_string(source, "edition", path)
        setting = _required_string(source, "setting", path)
        if setting != SUPPORTED_SETTING:
            raise ValidationError(
                f"{path}.setting", f"must be '{SUPPORTED_SETTING}'"
            )
        approval = _required_string(source, "approval", path)
        if approval not in SUPPORTED_APPROVALS:
            raise ValidationError(
                f"{path}.approval",
                "must be one of APPROVED or DRAFT",
            )
        permitted_use = _required_string(source, "permitted_use", path)
        if permitted_use != SUPPORTED_PERMITTED_USE:
            raise ValidationError(
                f"{path}.permitted_use",
                f"must be '{SUPPORTED_PERMITTED_USE}'",
            )
        payer_scope = _required_string(source, "payer_scope", path)
        if payer_scope not in SUPPORTED_PAYER_SCOPES:
            raise ValidationError(
                f"{path}.payer_scope",
                "must be PROFILE_WIDE or PAYER",
            )
        payer_id = _optional_string(source, "payer_id", path)
        if payer_scope == "PAYER" and (
            not isinstance(payer_id, str) or not payer_id
        ):
            raise ValidationError(
                f"{path}.payer_id", "is required for PAYER scope"
            )
        if payer_scope == "PROFILE_WIDE" and payer_id not in (None, ""):
            raise ValidationError(
                f"{path}.payer_id",
                "must be empty for PROFILE_WIDE scope",
            )

        effective_from = _iso_date(source, "effective_from", path, True)
        if "effective_to" not in source:
            raise ValidationError(f"{path}.effective_to", "is required")
        effective_to = _iso_date(source, "effective_to", path, False)
        if effective_from and effective_to and effective_from >= effective_to:
            raise ValidationError(
                f"{path}.effective_from",
                "must be earlier than effective_to",
            )
        _optional_string(source, "source_url", path)

    passage_ids: set[str] = set()
    for index, passage in enumerate(passages):
        path = f"passages[{index}]"
        if not isinstance(passage, dict):
            raise ValidationError(path, "must be an object")
        passage_id = _required_string(passage, "passage_id", path)
        if passage_id in passage_ids:
            raise ValidationError(
                f"{path}.passage_id", f"duplicate ID '{passage_id}'"
            )
        passage_ids.add(passage_id)
        revision_id = _required_string(passage, "revision_id", path)
        if revision_id not in revision_ids:
            raise ValidationError(
                f"{path}.revision_id",
                f"dangling reference '{revision_id}'",
            )
        _required_string(passage, "rule_key", path)
        _required_string(passage, "locator", path)
        _required_string(passage, "text", path)

    answer_ids: set[str] = set()
    for index, answer in enumerate(answer_points):
        path = f"answer_points[{index}]"
        if not isinstance(answer, dict):
            raise ValidationError(path, "must be an object")
        answer_id = _required_string(answer, "answer_id", path)
        if answer_id in answer_ids:
            raise ValidationError(
                f"{path}.answer_id", f"duplicate ID '{answer_id}'"
            )
        answer_ids.add(answer_id)
        passage_id = _required_string(answer, "passage_id", path)
        if passage_id not in passage_ids:
            raise ValidationError(
                f"{path}.passage_id",
                f"dangling reference '{passage_id}'",
            )
        _required_string(answer, "text", path)

    code_rows: set[tuple[str, str, str, str]] = set()
    for index, code in enumerate(codes):
        path = f"codes[{index}]"
        if not isinstance(code, dict):
            raise ValidationError(path, "must be an object")
        code_system = _required_string(code, "code_system", path)
        code_set_version = _required_string(code, "code_set_version", path)
        code_value = code.get("code")
        if not isinstance(code_value, str):
            raise ValidationError(
                f"{path}.code", "must be a string; numeric codes are not allowed"
            )
        if not code_value:
            raise ValidationError(f"{path}.code", "must be a non-empty string")
        _required_string(code, "label", path)
        passage_id = _required_string(code, "passage_id", path)
        if passage_id not in passage_ids:
            raise ValidationError(
                f"{path}.passage_id",
                f"dangling reference '{passage_id}'",
            )
        key = (code_system, code_set_version, code_value, passage_id)
        if key in code_rows:
            raise ValidationError(
                f"{path}.code",
                f"duplicate code row '{code_value}'",
            )
        code_rows.add(key)

    return data


def load_pack(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as pack_file:
            data = json.load(pack_file)
    except UnicodeDecodeError as exc:
        raise ValidationError("$", "file must be valid UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(
            "$", f"invalid JSON at line {exc.lineno}, column {exc.colno}"
        ) from exc
    return validate_pack(data)
