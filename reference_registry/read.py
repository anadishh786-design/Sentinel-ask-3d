import sqlite3
from datetime import date
from typing import Iterable


def get_pack_version(
    connection: sqlite3.Connection, profile_id: str
) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT pv.*
        FROM active_packs ap
        JOIN pack_versions pv ON pv.id = ap.pack_version_id
        WHERE ap.profile_id = ?
        """,
        (profile_id,),
    ).fetchone()


def trace_answer_point(
    connection: sqlite3.Connection,
    profile_id: str,
    answer_id: str,
) -> sqlite3.Row | None:
    pack = get_pack_version(connection, profile_id)
    if pack is None:
        return None
    return connection.execute(
        """
        SELECT ap.answer_id, ap.text AS answer_text,
               p.passage_id, p.rule_key, p.locator, p.text AS passage_text,
               s.revision_id, s.source_id, s.title, s.edition
        FROM answer_points ap
        JOIN passages p
          ON p.pack_version_id = ap.pack_version_id
         AND p.passage_id = ap.passage_id
        JOIN sources s
          ON s.pack_version_id = p.pack_version_id
         AND s.revision_id = p.revision_id
        WHERE ap.pack_version_id = ? AND ap.answer_id = ?
        """,
        (pack["id"], answer_id),
    ).fetchone()


def lookup_code(
    connection: sqlite3.Connection,
    profile_id: str,
    code_system: str,
    code_set_version: str,
    code: str,
) -> Iterable[sqlite3.Row]:
    pack = get_pack_version(connection, profile_id)
    if pack is None:
        return []
    return connection.execute(
        """
        SELECT c.code, c.code_system, c.code_set_version, c.label,
               c.passage_id, p.locator, p.rule_key,
               s.source_id, s.revision_id, s.title, s.edition
        FROM codes c
        JOIN passages p
          ON p.pack_version_id = c.pack_version_id
         AND p.passage_id = c.passage_id
        JOIN sources s
          ON s.pack_version_id = p.pack_version_id
         AND s.revision_id = p.revision_id
        WHERE c.pack_version_id = ?
          AND c.code_system = ?
          AND c.code_set_version = ?
          AND c.code = ?
        ORDER BY c.passage_id
        """,
        (pack["id"], code_system, code_set_version, code),
    ).fetchall()


class CandidateRead(list):
    """List of candidate rows plus review context for payer and overlaps."""

    def __init__(
        self,
        rows: Iterable[sqlite3.Row] = (),
        *,
        payer_context_required: bool = False,
        conflicts: list[dict[str, object]] | None = None,
    ) -> None:
        super().__init__(rows)
        self.payer_context_required = payer_context_required
        self.conflicts = conflicts or []


def _valid_date(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("service_date must be an ISO calendar date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("service_date must be a valid ISO calendar date") from exc
    if parsed.isoformat() != value:
        raise ValueError("service_date must be a valid ISO calendar date")
    return value


def _intervals_overlap(
    left_from: str,
    left_to: str | None,
    right_from: str,
    right_to: str | None,
) -> bool:
    if left_to is not None and right_from >= left_to:
        return False
    if right_to is not None and left_from >= right_to:
        return False
    return True


def _payer_scopes_overlap(
    left_scope: str,
    left_payer: str | None,
    right_scope: str,
    right_payer: str | None,
) -> bool:
    if left_scope == "PROFILE_WIDE" or right_scope == "PROFILE_WIDE":
        return True
    return left_payer == right_payer


def find_conflicts(
    connection: sqlite3.Connection,
    profile_id: str,
    *,
    setting: str = "PROFESSIONAL",
    service_date: str | None = None,
    payer_id: str | None = None,
    rule_key: str | None = None,
) -> list[dict[str, object]]:
    pack = get_pack_version(connection, profile_id)
    if pack is None:
        return []

    if service_date is not None:
        service_date = _valid_date(service_date)

    candidates = connection.execute(
        """
        SELECT DISTINCT s.revision_id, s.payer_scope, s.payer_id,
               s.effective_from, s.effective_to, s.approval,
               p.passage_id, p.rule_key, p.locator
        FROM sources s
        JOIN passages p
          ON p.pack_version_id = s.pack_version_id
         AND p.revision_id = s.revision_id
        WHERE s.pack_version_id = ? AND s.setting = ?
        """,
        (pack["id"], setting),
    ).fetchall()

    conflicts: list[dict[str, object]] = []
    for left_index, left in enumerate(candidates):
        if left["approval"] != "APPROVED":
            continue
        if rule_key is not None and left["rule_key"] != rule_key:
            continue
        if service_date is not None:
            if left["effective_from"] > service_date:
                continue
            if left["effective_to"] is not None and service_date >= left["effective_to"]:
                continue
        if payer_id is not None and left["payer_scope"] == "PAYER" and left["payer_id"] != payer_id:
            continue

        for right in candidates[left_index + 1 :]:
            if right["approval"] != "APPROVED":
                continue
            if left["rule_key"] != right["rule_key"]:
                continue
            if rule_key is not None and right["rule_key"] != rule_key:
                continue
            if service_date is not None:
                if right["effective_from"] > service_date:
                    continue
                if right["effective_to"] is not None and service_date >= right["effective_to"]:
                    continue
            if payer_id is not None and right["payer_scope"] == "PAYER" and right["payer_id"] != payer_id:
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
    return conflicts


def read_candidates(
    connection: sqlite3.Connection,
    profile_id: str,
    service_date: str,
    *,
    setting: str = "PROFESSIONAL",
    payer_id: str | None = None,
    rule_key: str | None = None,
) -> CandidateRead:
    service_date = _valid_date(service_date)
    pack = get_pack_version(connection, profile_id)
    if pack is None:
        return CandidateRead()

    rows = connection.execute(
        """
        SELECT p.passage_id, p.rule_key, p.locator, p.text AS passage_text,
               s.revision_id, s.source_id, s.title, s.edition,
               s.setting, s.approval, s.permitted_use,
               s.payer_scope, s.payer_id,
               s.effective_from, s.effective_to,
               (SELECT ap.answer_id FROM answer_points ap
                 WHERE ap.pack_version_id = p.pack_version_id
                   AND ap.passage_id = p.passage_id
                 ORDER BY ap.answer_id LIMIT 1) AS answer_id,
               (SELECT ap.text FROM answer_points ap
                 WHERE ap.pack_version_id = p.pack_version_id
                   AND ap.passage_id = p.passage_id
                 ORDER BY ap.answer_id LIMIT 1) AS answer_text
        FROM sources s
        JOIN passages p
          ON p.pack_version_id = s.pack_version_id
         AND p.revision_id = s.revision_id
        WHERE s.pack_version_id = ?
          AND s.setting = ?
          AND s.approval = 'APPROVED'
          AND s.permitted_use = 'SYNTHETIC_DEMO_ONLY'
          AND s.effective_from <= ?
          AND (s.effective_to IS NULL OR s.effective_to > ?)
          AND (s.payer_scope = 'PROFILE_WIDE'
               OR (? IS NOT NULL AND s.payer_id = ?))
        ORDER BY s.revision_id, p.passage_id
        """,
        (
            pack["id"], setting, service_date, service_date,
            payer_id, payer_id,
        ),
    ).fetchall()

    if rule_key is not None:
        rows = [row for row in rows if row["rule_key"] == rule_key]

    payer_context_required = False
    if payer_id is None:
        payer_context_required = connection.execute(
            """
            SELECT 1
            FROM sources s
            WHERE s.pack_version_id = ?
              AND s.setting = ?
              AND s.approval = 'APPROVED'
              AND s.permitted_use = 'SYNTHETIC_DEMO_ONLY'
              AND s.payer_scope = 'PAYER'
              AND s.effective_from <= ?
              AND (s.effective_to IS NULL OR s.effective_to > ?)
              AND (
                    ? IS NULL
                    OR EXISTS (
                        SELECT 1
                        FROM passages p
                        WHERE p.pack_version_id = s.pack_version_id
                          AND p.revision_id = s.revision_id
                          AND p.rule_key = ?
                    )
              )
            LIMIT 1
            """,
            (
                pack["id"], setting, service_date, service_date,
                rule_key, rule_key,
            ),
        ).fetchone() is not None

    conflicts = find_conflicts(
        connection,
        profile_id,
        setting=setting,
        service_date=service_date,
        payer_id=payer_id,
        rule_key=rule_key,
    )
    return CandidateRead(
        rows,
        payer_context_required=payer_context_required,
        conflicts=conflicts,
    )


scoped_read = read_candidates
