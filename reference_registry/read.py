import sqlite3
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
