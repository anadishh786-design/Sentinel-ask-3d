import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .db import initialize_database
from .validation import ValidationError, validate_pack


class PublishError(RuntimeError):
    pass


def _source_snapshot(source: dict) -> tuple:
    return (
        source["source_id"], source["revision_id"], source["authority"],
        source["title"], source["edition"], source["setting"],
        source["approval"], source["permitted_use"], source["payer_scope"],
        source.get("payer_id"), source["effective_from"],
        source.get("effective_to"), source.get("source_url"),
    )


def _validate_historical_snapshot(connection: sqlite3.Connection, pack: dict) -> None:
    profile_id = pack["profile_id"]
    pack_id = pack["pack_id"]
    prior = connection.execute(
        """
        SELECT id FROM pack_versions
        WHERE profile_id = ? AND pack_id = ?
        """,
        (profile_id, pack_id),
    ).fetchall()
    if not prior:
        return

    ids = [row["id"] for row in prior]
    placeholders = ",".join("?" for _ in ids)

    old_sources = connection.execute(
        f"SELECT * FROM sources WHERE pack_version_id IN ({placeholders})",
        ids,
    ).fetchall()
    old_passages = connection.execute(
        f"SELECT * FROM passages WHERE pack_version_id IN ({placeholders})",
        ids,
    ).fetchall()
    old_answers = connection.execute(
        f"SELECT * FROM answer_points WHERE pack_version_id IN ({placeholders})",
        ids,
    ).fetchall()
    old_codes = connection.execute(
        f"SELECT * FROM codes WHERE pack_version_id IN ({placeholders})",
        ids,
    ).fetchall()

    new_sources = {row["revision_id"]: row for row in [
        {
            "revision_id": source["revision_id"],
            "_source": source,
        } for source in pack["sources"]
    ]}
    new_passages = {row["passage_id"]: row for row in pack["passages"]}
    new_answers = {row["answer_id"]: row for row in pack["answer_points"]}

    for old in old_sources:
        revision_id = old["revision_id"]
        if revision_id not in new_sources:
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: source revision '{revision_id}' is missing"
            )
        new_source = new_sources[revision_id]["_source"]
        if tuple(old[key] for key in (
            "source_id", "revision_id", "authority", "title", "edition",
            "setting", "approval", "permitted_use", "payer_scope",
            "payer_id", "effective_from", "effective_to", "source_url",
        )) != _source_snapshot(new_source):
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: source revision '{revision_id}' changed"
            )

    old_passage_fields = ("passage_id", "revision_id", "rule_key", "locator", "text")
    for old in old_passages:
        passage = new_passages.get(old["passage_id"])
        if passage is None:
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: passage '{old['passage_id']}' is missing"
            )
        if tuple(old[field] for field in old_passage_fields) != tuple(passage[field] for field in old_passage_fields):
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: passage '{old['passage_id']}' changed"
            )

    answer_fields = ("answer_id", "passage_id", "text")
    for old in old_answers:
        answer = new_answers.get(old["answer_id"])
        if answer is None:
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: answer point '{old['answer_id']}' is missing"
            )
        if tuple(old[field] for field in answer_fields) != tuple(answer[field] for field in answer_fields):
            raise PublishError(
                f"HISTORICAL_SNAPSHOT: answer point '{old['answer_id']}' changed"
            )

    code_fields = ("code_system", "code_set_version", "code", "label", "passage_id")
    old_code_keys = {
        tuple(old[field] for field in code_fields) for old in old_codes
    }
    new_code_keys = {
        tuple(code[field] for field in code_fields) for code in pack["codes"]
    }
    missing_codes = old_code_keys - new_code_keys
    if missing_codes:
        raise PublishError("HISTORICAL_SNAPSHOT: a previously published code is missing")


def _intervals_overlap(left_from: str, left_to: str | None,
                       right_from: str, right_to: str | None) -> bool:
    if left_to is not None and right_from >= left_to:
        return False
    if right_to is not None and left_from >= right_to:
        return False
    return True


def _payer_scopes_overlap(left_scope: str, left_payer: str | None,
                          right_scope: str, right_payer: str | None) -> bool:
    if left_scope == "PROFILE_WIDE" or right_scope == "PROFILE_WIDE":
        return True
    return left_payer == right_payer


def _validate_no_publication_conflicts(pack: dict) -> None:
    passages = {row["passage_id"]: row for row in pack["passages"]}
    sources = {row["revision_id"]: row for row in pack["sources"]}
    candidates = []
    for passage in pack["passages"]:
        source = sources[passage["revision_id"]]
        if source["approval"] == "APPROVED":
            candidates.append({
                "revision_id": source["revision_id"],
                "locator": passage["locator"],
                "passage_id": passage["passage_id"],
                "rule_key": passage["rule_key"],
                "payer_scope": source["payer_scope"],
                "payer_id": source.get("payer_id"),
                "effective_from": source["effective_from"],
                "effective_to": source.get("effective_to"),
            })

    conflicts = []
    for index, left in enumerate(candidates):
        for right in candidates[index + 1:]:
            if left["rule_key"] != right["rule_key"]:
                continue
            if not _payer_scopes_overlap(
                left["payer_scope"], left["payer_id"],
                right["payer_scope"], right["payer_id"],
            ):
                continue
            if not _intervals_overlap(
                left["effective_from"], left["effective_to"],
                right["effective_from"], right["effective_to"],
            ):
                continue
            conflicts.append({
                "rule_key": left["rule_key"],
                "sources": [
                    {
                        "revision_id": left["revision_id"],
                        "locator": left["locator"],
                        "passage_id": left["passage_id"],
                    },
                    {
                        "revision_id": right["revision_id"],
                        "locator": right["locator"],
                        "passage_id": right["passage_id"],
                    },
                ],
            })
    if conflicts:
        detail = "; ".join(
            f"{item['sources'][0]['revision_id']} at {item['sources'][0]['locator']} "
            f"<-> {item['sources'][1]['revision_id']} at {item['sources'][1]['locator']}"
            for item in conflicts
        )
        raise PublishError(f"OVERLAP_CONFLICT: {detail}")


def publish_pack(db_path: str | Path, file_path: str | Path) -> str:
    file_path = Path(file_path)
    try:
        original = file_path.read_bytes()
    except OSError as exc:
        raise PublishError(f"FILE_ERROR: {exc}") from exc
    try:
        data = json.loads(original.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ValidationError("$", "file must be valid UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(
            "$", f"invalid JSON at line {exc.lineno}, column {exc.colno}"
        ) from exc
    pack = validate_pack(data)
    digest = hashlib.sha256(original).hexdigest()

    connection = initialize_database(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")

        profile_id = pack["profile_id"]
        pack_id = pack["pack_id"]
        version = pack["version"]

        identity_rows = connection.execute(
            """
            SELECT id, version, digest
            FROM pack_versions
            WHERE profile_id = ? AND pack_id = ?
            ORDER BY version
            """,
            (profile_id, pack_id),
        ).fetchall()
        replay = connection.execute(
            """
            SELECT id, version FROM pack_versions
            WHERE profile_id = ? AND pack_id = ? AND digest = ?
            """,
            (profile_id, pack_id, digest),
        ).fetchone()
        if replay is not None:
            connection.commit()
            return f"ALREADY_IMPORTED profile={profile_id} version={replay['version']}"

        other_series = connection.execute(
            """
            SELECT DISTINCT pack_id
            FROM pack_versions
            WHERE profile_id = ?
              AND pack_id <> ?
            """,
            (profile_id, pack_id),
        ).fetchone()
        if other_series is not None:
            raise PublishError(
                f"PACK_SERIES_CONFLICT: profile '{profile_id}' already uses "
                f"pack '{other_series['pack_id']}'"
            )

        if identity_rows:
            max_version = max(row["version"] for row in identity_rows)
            if version != max_version + 1:
                raise PublishError(
                    f"VERSION_COLLISION: expected next version "
                    f"{max_version + 1}, received {version}"
                )
        elif version != 1:
            raise PublishError(
                f"VERSION_COLLISION: first version must be 1, received {version}"
            )

        _validate_historical_snapshot(connection, pack)
        _validate_no_publication_conflicts(pack)

        cursor = connection.execute(
            """
            INSERT INTO pack_versions
                (schema_version, pack_id, version, profile_id, digest)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                pack["schema_version"], pack_id, version,
                profile_id, digest,
            ),
        )
        pack_version_id = cursor.lastrowid

        for source in pack["sources"]:
            connection.execute(
                """
                INSERT INTO sources (
                    pack_version_id, source_id, revision_id, authority, title,
                    edition, setting, approval, permitted_use, payer_scope,
                    payer_id, effective_from, effective_to, source_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pack_version_id, source["source_id"],
                    source["revision_id"], source["authority"], source["title"],
                    source["edition"], source["setting"], source["approval"],
                    source["permitted_use"], source["payer_scope"],
                    source.get("payer_id"), source["effective_from"],
                    source.get("effective_to"), source.get("source_url"),
                ),
            )

        for passage in pack["passages"]:
            connection.execute(
                """
                INSERT INTO passages (
                    pack_version_id, passage_id, revision_id,
                    rule_key, locator, text
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    pack_version_id, passage["passage_id"],
                    passage["revision_id"], passage["rule_key"],
                    passage["locator"], passage["text"],
                ),
            )

        for answer in pack["answer_points"]:
            connection.execute(
                """
                INSERT INTO answer_points (
                    pack_version_id, answer_id, passage_id, text
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    pack_version_id, answer["answer_id"],
                    answer["passage_id"], answer["text"],
                ),
            )

        for code in pack["codes"]:
            connection.execute(
                """
                INSERT INTO codes (
                    pack_version_id, code_system, code_set_version,
                    code, label, passage_id
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    pack_version_id, code["code_system"],
                    code["code_set_version"], code["code"],
                    code["label"], code["passage_id"],
                ),
            )

        connection.execute(
            """
            INSERT INTO active_packs (profile_id, pack_version_id)
            VALUES (?, ?)
            ON CONFLICT(profile_id) DO UPDATE
            SET pack_version_id = excluded.pack_version_id
            """,
            (profile_id, pack_version_id),
        )
        connection.commit()
        return f"PUBLISHED profile={profile_id} version={version}"
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


import_pack = publish_pack
