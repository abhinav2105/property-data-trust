"""Stage a file, preview what it would do, then commit or discard it."""

import hashlib
from collections import Counter, defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo

from psycopg import Connection
from psycopg.types.json import Jsonb

from app.cleaning import CleanRow, clean_row, clean_rows, detect_date_orders
from app.csv_file import read_csv
from app.matching import CORE_FIELDS, House, build_houses, match_key, source_scores
from app.reconcile import UPDATED_FIELDS, Change, Plan, Trusted, as_text, plan_update
from app.reference import REVIEWED_FIELDS

TIME_ZONE = ZoneInfo("America/New_York")
VALUE_COLUMNS = ("address", "city", "state", *UPDATED_FIELDS)
# Column types for sending many properties in one statement.
_TYPES = {
    "baths": "numeric", "list_price": "numeric", "arv_estimate": "numeric",
    "repair_estimate": "numeric", "rent_estimate_monthly": "numeric", "beds": "int",
    "sqft": "int", "year_built": "int", "lot_sqft": "int", "days_listed": "int",
    "listed_date": "date",
}
FORMAT_PROBLEMS = {
    "text_format", "number_format", "date_format", "zip_format", "city_misspelled",
}
_RECORD = ", ".join(f"{name} {_TYPES.get(name, 'text')}" for name in VALUE_COLUMNS)


class ImportNotFound(LookupError):
    pass


class ImportAlreadyHandled(RuntimeError):
    pass


# --- Stage -------------------------------------------------------------------


def stage(conn: Connection, filename: str, content: bytes) -> int:
    """Save and check a file. Trusted data isn't touched."""
    raw = read_csv(content)
    today = datetime.now(TIME_ZONE).date()
    rows = clean_rows(raw, today)
    scores = source_scores(rows)
    houses = build_houses(rows, today)
    summary = {
        "imported_on": today.isoformat(),
        "date_orders": detect_date_orders(row.get("listed_date", "") for row in raw),
        "report": _report(rows, houses, scores),
    }
    import_id = conn.execute(
        "INSERT INTO imports (filename, file_hash, summary) VALUES (%s, %s, %s) RETURNING id",
        (filename, hashlib.sha256(content).hexdigest(), Jsonb(summary)),
    ).fetchone()["id"]
    saved = conn.execute(
        "INSERT INTO raw_rows (import_id, row_number, source, data, reject_reason)"
        " SELECT %s, r.* FROM jsonb_to_recordset(%s)"
        " AS r(row_number int, source text, data jsonb, reject_reason text)"
        " RETURNING id, row_number",
        (
            import_id,
            Jsonb([
                {"row_number": row.row_number, "source": row.source, "data": row.raw,
                 "reject_reason": row.reject_reason}
                for row in rows
            ]),
        ),
    ).fetchall()
    row_ids = {row["row_number"]: row["id"] for row in saved}
    conn.execute(
        "INSERT INTO findings"
        " (import_id, raw_row_id, problem, field, action, old_value, new_value, message)"
        " SELECT %s, f.* FROM jsonb_to_recordset(%s) AS f(raw_row_id bigint, problem text,"
        " field text, action text, old_value text, new_value text, message text)",
        (
            import_id,
            Jsonb([
                {"raw_row_id": row_ids[row.row_number], **vars(finding)}
                for row in rows for finding in row.findings
            ]),
        ),
    )
    return import_id


def _report(rows: list[CleanRow], houses: list[House], scores: dict[str, float]) -> dict:
    problems: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        for finding in row.findings:
            problems[finding.problem][finding.action] += 1
    for house in houses:
        for question in house.questions:
            if question.problem.startswith("conflict_"):
                problems[question.problem]["flagged"] += 1
    row_counts = Counter(row.source for row in rows)
    used = [row for row in rows if not row.reject_reason]
    gaps = sum(row.values[name] is None for row in used for name in CORE_FIELDS)
    usable = len(used) * len(CORE_FIELDS) - gaps
    status = Counter(house.export_status for house in houses)
    return {
        "rows": len(rows),
        "houses": len(houses),
        "rejected": sum(row.reject_reason is not None for row in rows),
        "duplicates": problems["duplicate"]["fixed"],
        "status": {name: status[name] for name in ("ready", "warning", "blocked")},
        "questions": sum(len(house.questions) for house in houses),
        "usable_on_arrival": usable / (len(rows) * len(CORE_FIELDS)),
        "before_after": {
            "city_spellings": [
                len({row.raw["city"] for row in used}), len({h.values["city"] for h in houses}),
            ],
            "badly_formatted": [
                sum(any(f.problem in FORMAT_PROBLEMS for f in row.findings) for row in used), 0,
            ],
            "gaps": [
                gaps,
                sum(not q.problem.startswith("conflict_") and q.field in CORE_FIELDS
                    for h in houses for q in h.questions),
            ],
        },
        "problems": [
            {"problem": name, **{a: counts[a] for a in ("fixed", "flagged", "noted", "rejected")}}
            for name, counts in problems.items() if counts
        ],
        "sources": [
            {"source": source, "rows": row_counts[source], "score": score}
            for source, score in sorted(scores.items(), key=lambda item: -item[1])
        ],
    }


# --- Preview and commit ------------------------------------------------------


def get_report(conn: Connection, import_id: int) -> dict:
    item = _get_import(conn, import_id)
    summary = item.pop("summary")
    report = summary["report"]
    previous = _previous_scores(conn, import_id)
    for source in report["sources"]:
        source["previous_score"] = previous.get(source["source"])
    item["report"] = report
    item["result"] = summary.get("result")
    if item["status"] == "staged":
        planned = _plan(conn, import_id, summary)
        item["preview"] = _result(planned)
        item["preview"]["value_changes"] = [
            {"address": house.values["address"], "city": house.values["city"],
             "field": change.field, "old": as_text(change.old), "new": as_text(change.new),
             "reason": change.reason}
            for house, property_id, plan in planned if property_id
            for change in plan.changes
        ][:100]
        same = conn.execute(
            "SELECT id FROM imports WHERE file_hash = %s AND status = 'committed' LIMIT 1",
            (item["file_hash"],),
        ).fetchone()
        item["same_file_as"] = same["id"] if same else None
    del item["file_hash"]
    return item


def list_imports(conn: Connection) -> list[dict]:
    return conn.execute(
        "SELECT id, filename, status, created_at, (summary->'report'->>'rows')::int AS rows,"
        " (summary->'report'->>'houses')::int AS houses,"
        " (summary->'report'->>'usable_on_arrival')::float AS usable_on_arrival"
        " FROM imports ORDER BY id DESC LIMIT 100"
    ).fetchall()


def discard(conn: Connection, import_id: int) -> None:
    _require_staged(_get_import(conn, import_id, lock=True))
    conn.execute("UPDATE imports SET status = 'discarded' WHERE id = %s", (import_id,))


def commit(conn: Connection, import_id: int) -> None:
    """Apply a staged import. The caller's transaction makes it all or nothing."""
    lock_trusted_data(conn)
    item = _get_import(conn, import_id, lock=True)
    _require_staged(item)
    planned = _plan(conn, import_id, item["summary"])
    raw_ids = {
        row["row_number"]: row["id"]
        for row in conn.execute(
            "SELECT id, row_number FROM raw_rows WHERE import_id = %s", (import_id,)
        )
    }
    _apply(conn, import_id, planned, raw_ids)
    conn.execute(
        "UPDATE imports SET status = 'committed', committed_at = now(),"
        " summary = summary || %s WHERE id = %s",
        (Jsonb({"result": _result(planned)}), import_id),
    )


def _apply(conn: Connection, import_id: int, planned: "Planned", raw_ids: dict[int, int]) -> None:
    new_ids = _insert_properties(conn, [house for house, known, _ in planned if not known])
    history, questions, links, updates = [], [], [], []
    for house, known, plan in planned:
        property_id = known or new_ids[house.match_key]
        arrived = [row for row in house.rows if row.import_id == import_id]
        links += [
            {"id": raw_ids[row.row_number], "property_id": property_id}
            for row in arrived if raw_ids
        ]
        if known:
            history += [_change_entry(property_id, change) for change in plan.changes]
            if plan.changes:
                updates.append(
                    {"id": property_id, **{c.field: _plain(c.new) for c in plan.changes}}
                )
            _close_answered(conn, property_id, plan.answered, import_id)
        else:
            history += _creation_entries(property_id, house, raw_ids)
        questions += [
            {
                "property_id": property_id, "field": q.field, "problem": q.problem,
                "message": q.message, "blocks_export": q.blocks_export,
                "candidates": list(q.candidates), "suggested_value": as_text(q.suggestion.value),
                "suggestion_strength": q.suggestion.strength,
                "suggestion_reason": q.suggestion.reason,
            }
            for q in plan.questions
        ]
    _update_properties(conn, updates)
    _save_questions(conn, import_id, questions)
    _save_history(conn, import_id, history)
    conn.execute(
        "UPDATE raw_rows SET property_id = l.property_id"
        " FROM jsonb_to_recordset(%s) AS l(id bigint, property_id bigint) WHERE raw_rows.id = l.id",
        (Jsonb(links),),
    )


def lock_trusted_data(conn: Connection) -> None:
    """One writer at a time, so two people can't change the same house at once."""
    conn.execute("SELECT pg_advisory_xact_lock(726002)")


def recheck(conn: Connection, property_id: int) -> None:
    """Work a house out again from the latest record of every source."""
    known = conn.execute("SELECT * FROM properties WHERE id = %s", (property_id,)).fetchall()
    rows = _latest_rows_per_source(conn, [property_id])
    other_keys = {key: known[0]["match_key"] for key in known[0]["other_keys"]}
    trusted = _load_trusted(conn, known)
    planned = [
        (house, property_id, plan_update(house, trusted[house.match_key][1]))
        for house in build_houses(rows, datetime.now(TIME_ZONE).date(), other_keys)
    ]
    _apply(conn, max(row.import_id for row in rows), planned, {})


Planned = list[tuple[House, int | None, Plan]]


def _plan(conn: Connection, import_id: int, summary: dict) -> Planned:
    """Work out every change without making any."""
    today = date.fromisoformat(summary["imported_on"])
    rows = _load_rows(
        conn.execute(
            "SELECT import_id, row_number, data FROM raw_rows WHERE import_id = %s"
            " ORDER BY row_number", (import_id,),
        ).fetchall(),
        {import_id: summary},
    )
    keys = {match_key(row.values) for row in rows if not row.reject_reason}
    known = conn.execute(
        "SELECT * FROM properties WHERE merged_into IS NULL"
        " AND (match_key = ANY(%s) OR other_keys && %s)",
        (list(keys), list(keys)),
    ).fetchall()
    other_keys = {key: p["match_key"] for p in known for key in p["other_keys"]}
    earlier = _latest_rows_per_source(conn, [p["id"] for p in known])
    # A source's newest record replaces its older one.
    arriving = {
        (other_keys.get(key, key), row.source)
        for row in rows if not row.reject_reason for key in (match_key(row.values),)
    }
    kept = [
        row for row in earlier if not row.reject_reason
        and (other_keys.get(match_key(row.values), match_key(row.values)), row.source)
        not in arriving
    ]
    trusted = _load_trusted(conn, known)
    planned = []
    for house in build_houses(kept + rows, today, other_keys):
        property_id, facts = trusted.get(house.match_key, (None, None))
        plan = plan_update(house, facts) if facts else Plan(questions=house.questions)
        planned.append((house, property_id, plan))
    return planned


def _load_rows(records: list[dict], summaries: dict[int, dict]) -> list[CleanRow]:
    """Clean stored raw rows with the settings of the file they came from."""
    rows = []
    for record in records:
        summary = summaries[record["import_id"]]
        row = clean_row(
            record["row_number"], record["data"], summary["date_orders"],
            date.fromisoformat(summary["imported_on"]),
        )
        row.import_id = record["import_id"]
        rows.append(row)
    return rows


def _latest_rows_per_source(conn: Connection, property_ids: list[int]) -> list[CleanRow]:
    records = conn.execute(
        "SELECT import_id, row_number, data FROM ("
        " SELECT r.*, max(import_id) OVER (PARTITION BY property_id, source) AS latest"
        " FROM raw_rows r WHERE property_id = ANY(%s)) r"
        " WHERE import_id = latest ORDER BY import_id, row_number", (property_ids,),
    ).fetchall()
    summaries = {
        item["id"]: item["summary"]
        for item in conn.execute(
            "SELECT id, summary FROM imports WHERE id = ANY(%s)",
            (list({r["import_id"] for r in records}),),
        )
    }
    return _load_rows(records, summaries)


def _load_trusted(conn: Connection, known: list[dict]) -> dict[str, tuple[int, Trusted]]:
    by_id = {
        p["id"]: Trusted({n: p[n] for n in VALUE_COLUMNS}, frozenset(p["human_fields"]))
        for p in known
    }
    for item in conn.execute(
        "SELECT property_id, field, problem, status, candidates, decided_value"
        " FROM review_items WHERE property_id = ANY(%s) AND status <> 'resolved'", (list(by_id),),
    ):
        facts = by_id[item["property_id"]]
        if item["status"] == "open":
            facts.open_problems[item["field"]] = item["problem"]
        else:
            seen = facts.considered.setdefault(item["field"], set())
            seen.update(as_text(c["value"]) for c in item["candidates"])
            seen.add(as_text(item["decided_value"]))
    return {p["match_key"]: (p["id"], by_id[p["id"]]) for p in known}


def _result(planned: Planned) -> dict:
    return {
        "new_houses": sum(known is None for _, known, _ in planned),
        "updated_houses": sum(bool(known and plan.changes) for _, known, plan in planned),
        "changed_values": sum(len(plan.changes) for _, known, plan in planned if known),
        "unchanged_houses": sum(bool(known and not plan.changes) for _, known, plan in planned),
        "questions": sum(len(plan.questions) for _, _, plan in planned),
    }


# --- Writing -----------------------------------------------------------------


def _plain(value: object) -> object:
    return value if value is None or isinstance(value, int) else str(value)


def _insert_properties(conn: Connection, houses: list[House]) -> dict[str, int]:
    names = ", ".join(VALUE_COLUMNS)
    rows = conn.execute(
        f"INSERT INTO properties (match_key, {names})"
        f" SELECT match_key, {names} FROM jsonb_to_recordset(%s) AS p(match_key text, {_RECORD})"
        " RETURNING id, match_key",
        (
            Jsonb([
                {"match_key": h.match_key, **{n: _plain(h.values.get(n)) for n in VALUE_COLUMNS}}
                for h in houses
            ]),
        ),
    ).fetchall()
    return {row["match_key"]: row["id"] for row in rows}


def _update_properties(conn: Connection, updates: list[dict]) -> None:
    # A blank never replaces a value, so "no change" can safely be sent as null.
    sets = ", ".join(f"{n} = coalesce(u.{n}, p.{n})" for n in UPDATED_FIELDS)
    conn.execute(
        f"UPDATE properties p SET {sets}, updated_at = now()"
        f" FROM jsonb_to_recordset(%s) AS u(id bigint, {_RECORD}) WHERE p.id = u.id",
        (Jsonb(updates),),
    )


def _close_answered(conn: Connection, property_id: int, names: list[str], import_id: int) -> None:
    if names:
        conn.execute(
            "UPDATE review_items SET status = 'resolved', decided_at = now(), decided_by = %s"
            " WHERE property_id = %s AND field = ANY(%s) AND status = 'open'",
            (f"Import {import_id}", property_id, names),
        )


def _save_questions(conn: Connection, import_id: int, questions: list[dict]) -> None:
    # A question that is already open is refreshed instead of asked twice.
    conn.execute(
        "INSERT INTO review_items (import_id, property_id, field, problem, message,"
        " blocks_export, candidates, suggested_value, suggestion_strength, suggestion_reason)"
        " SELECT %s, q.* FROM jsonb_to_recordset(%s) AS q(property_id bigint, field text,"
        " problem text, message text, blocks_export boolean, candidates jsonb,"
        " suggested_value text, suggestion_strength text, suggestion_reason text)"
        " ON CONFLICT (property_id, field) WHERE status = 'open' DO UPDATE SET"
        " problem = excluded.problem, message = excluded.message,"
        " candidates = excluded.candidates, suggested_value = excluded.suggested_value,"
        " suggestion_strength = excluded.suggestion_strength,"
        " suggestion_reason = excluded.suggestion_reason",
        (import_id, Jsonb(questions)),
    )


def _change_entry(property_id: int, change: Change) -> dict:
    return {
        "property_id": property_id, "field": change.field, "old_value": as_text(change.old),
        "new_value": as_text(change.new), "actor": "newer_import", "reason": change.reason,
    }


def _creation_entries(property_id: int, house: House, raw_ids: dict[int, int]) -> list[dict]:
    origins = "; ".join(f"{row.source}, row {row.row_number}" for row in house.rows)
    count = f"{len(house.rows)} records" if len(house.rows) > 1 else "1 record"
    entries = [{
        "property_id": property_id, "field": "record", "new_value": house.values["address"],
        "actor": "match_by_address", "reason": f"Created from {count}: {origins}.",
    }]
    entries += [
        {
            "property_id": property_id, "raw_row_id": raw_ids[row.row_number],
            "field": finding.field, "old_value": finding.old_value,
            "new_value": finding.new_value, "actor": finding.problem,
            "reason": f"{row.source}, row {row.row_number}: {finding.message}",
        }
        for row in house.rows for finding in row.findings
        if finding.field and finding.action == "fixed"
    ]
    # An impossible value was removed and nothing could replace it.
    entries += [
        {
            "property_id": property_id, "raw_row_id": raw_ids[row.row_number],
            "field": finding.field, "old_value": finding.old_value, "new_value": None,
            "actor": finding.problem,
            "reason": f"{row.source}, row {row.row_number}: {finding.message} Left blank.",
        }
        for row in house.rows for finding in row.findings
        if finding.action != "fixed" and finding.old_value and finding.field in REVIEWED_FIELDS
        and row.values.get(finding.field) is None
    ]
    return entries


def _save_history(conn: Connection, import_id: int, entries: list[dict]) -> None:
    conn.execute(
        "INSERT INTO change_history (import_id, actor_type, property_id, raw_row_id, field,"
        " old_value, new_value, actor, reason)"
        " SELECT %s, 'rule', h.* FROM jsonb_to_recordset(%s) AS h(property_id bigint,"
        " raw_row_id bigint, field text, old_value text, new_value text, actor text, reason text)",
        (import_id, Jsonb(entries)),
    )


# --- Helpers -----------------------------------------------------------------


def _get_import(conn: Connection, import_id: int, lock: bool = False) -> dict:
    item = conn.execute(
        "SELECT id, filename, file_hash, status, summary, created_at, committed_at"
        f" FROM imports WHERE id = %s{' FOR UPDATE' if lock else ''}", (import_id,),
    ).fetchone()
    if item is None:
        raise ImportNotFound("This import doesn't exist.")
    return item


def _require_staged(item: dict) -> None:
    if item["status"] != "staged":
        raise ImportAlreadyHandled(f"This import was already {item['status']}.")


def _previous_scores(conn: Connection, import_id: int) -> dict[str, float]:
    """Each source's score the last time a file from it was committed."""
    scores: dict[str, float] = {}
    for item in conn.execute(
        "SELECT summary->'report'->'sources' AS sources FROM imports"
        " WHERE status = 'committed' AND id < %s ORDER BY id DESC LIMIT 50", (import_id,),
    ):
        for source in item["sources"]:
            scores.setdefault(source["source"], source["score"])
    return scores
