"""The review queue: questions for a person, and what happens when they answer."""

from datetime import datetime

from psycopg import Connection

from app.cleaning import clean_row
from app.imports import TIME_ZONE, VALUE_COLUMNS, lock_trusted_data, recheck
from app.matching import match_key
from app.reconcile import as_text

# Address and city are part of the house's key, so they are changed by _move instead.
SIMPLE_FIELDS = set(VALUE_COLUMNS) - {"address", "city", "state"}


class NotFound(LookupError):
    pass


class DecisionRefused(ValueError):
    """The answer can't be used. The message is shown to the reviewer."""


class AlreadyDecided(RuntimeError):
    pass


# --- Reading -----------------------------------------------------------------


def list_open(conn: Connection) -> list[dict]:
    """Open questions, most urgent first."""
    return conn.execute(
        "SELECT r.id, r.property_id, r.field, r.problem, r.message, r.blocks_export,"
        " r.candidates, r.suggested_value, r.suggestion_strength, r.suggestion_reason,"
        " p.address, p.city, p.state, to_jsonb(p) ->> r.field AS current_value"
        " FROM review_items r JOIN properties p ON p.id = r.property_id"
        " WHERE r.status = 'open'"
        " ORDER BY r.blocks_export DESC,"
        " array_position(ARRAY['strong', 'weak', 'none'], r.suggestion_strength),"
        " r.field, p.address, r.id"
    ).fetchall()


def get_property(conn: Connection, property_id: int) -> dict:
    found = conn.execute(
        "SELECT p.*, s.export_status FROM properties p"
        " LEFT JOIN property_status s ON s.property_id = p.id WHERE p.id = %s", (property_id,),
    ).fetchone()
    if found is None:
        raise NotFound("This house doesn't exist.")
    if found["merged_into"]:
        return get_property(conn, found["merged_into"])
    records = conn.execute(
        "SELECT r.id, r.import_id, r.row_number, r.source, r.data, i.filename"
        " FROM raw_rows r JOIN imports i ON i.id = r.import_id"
        " WHERE r.property_id = %s ORDER BY r.import_id DESC, r.row_number", (property_id,),
    ).fetchall()
    history = conn.execute(
        "SELECT h.id, h.field, h.old_value, h.new_value, h.actor_type, h.actor, h.reason,"
        " h.created_at, h.import_id FROM change_history h JOIN properties p ON p.id = h.property_id"
        " WHERE p.id = %s OR p.merged_into = %s ORDER BY h.id DESC", (property_id, property_id),
    ).fetchall()
    questions = conn.execute(
        "SELECT id, field, problem, message, status, decided_value, decided_by, decided_at"
        " FROM review_items WHERE property_id = %s AND status <> 'resolved' ORDER BY id DESC",
        (property_id,),
    ).fetchall()
    return {
        "id": found["id"],
        "export_status": found["export_status"],
        "human_fields": found["human_fields"],
        "values": {name: as_text(found[name]) for name in VALUE_COLUMNS},
        "records": records,
        "history": history,
        "questions": questions,
    }


# --- Deciding ----------------------------------------------------------------


def decide(
    conn: Connection, item_id: int, value: str | None, reviewer: str, note: str = ""
) -> dict:
    """Save a person's answer. A value of None means none of the options is right.

    The property, the question and the history change together or not at all.
    """
    reviewer, note = " ".join(reviewer.split()), note.strip()
    if not reviewer:
        raise DecisionRefused("Add your name, so the history shows who decided.")
    lock_trusted_data(conn)
    item = _get_item(conn, item_id)
    if item["status"] != "open":
        who = item["decided_by"] or "someone else"
        raise AlreadyDecided(f"This question was already answered by {who}.")
    house = conn.execute(
        "SELECT * FROM properties WHERE id = %s", (item["property_id"],)
    ).fetchone()

    name, old = item["field"], as_text(house[item["field"]])
    if value is None:
        status, new = "rejected", old
        default_reason = "Left blank: no option was right." if old is None else (
            "Kept the current value: no other option was right."
        )
    else:
        new = check_value(name, value, house)
        approved = new == as_text(item["suggested_value"])
        status = "approved" if approved else "edited"
        default_reason = "Approved the suggestion." if approved else "Chose this value."

    conn.execute(
        "UPDATE review_items SET status = %s, decided_value = %s, decided_by = %s,"
        " decided_at = now(), note = %s WHERE id = %s",
        (status, new, reviewer, note or None, item_id),
    )
    # Remembered even when nothing changed, so the same data isn't asked about again.
    conn.execute(
        "UPDATE properties SET human_fields = array_append(array_remove(human_fields, %s), %s),"
        " updated_at = now() WHERE id = %s", (name, name, house["id"]),
    )
    conn.execute(
        "INSERT INTO change_history (property_id, review_item_id, field, old_value, new_value,"
        " actor_type, actor, reason) VALUES (%s, %s, %s, %s, %s, 'person', %s, %s)",
        (house["id"], item_id, name, old, new, reviewer, note or default_reason),
    )
    property_id = house["id"]
    if new != old:
        if name in ("address", "city"):
            property_id = _move(conn, house, name, new, reviewer)
        else:
            _set_value(conn, property_id, name, new)
    return {"property_id": property_id, "status": status, "value": new}


def reopen(conn: Connection, item_id: int) -> int:
    """Ask an answered question again. The first answer stays in the history."""
    lock_trusted_data(conn)
    item = _get_item(conn, item_id)
    if item["status"] == "resolved":
        raise DecisionRefused("A later file answered this question, so there's nothing to reopen.")
    created = conn.execute(
        "INSERT INTO review_items (property_id, import_id, field, problem, message, blocks_export,"
        " candidates, suggested_value, suggestion_strength, suggestion_reason)"
        " SELECT property_id, import_id, field, problem, message, blocks_export, candidates,"
        " suggested_value, suggestion_strength, suggestion_reason"
        " FROM review_items WHERE id = %s"
        " ON CONFLICT (property_id, field) WHERE status = 'open' DO NOTHING RETURNING id",
        (item_id,),
    ).fetchone()
    if created is None:
        raise AlreadyDecided("This question is already open.")
    return created["id"]


def check_value(name: str, text: str, house: dict) -> str:
    """Hold a typed value to the same rules as an imported one."""
    raw = {"address": house["address"], "city": house["city"], "state": house["state"],
           "zip": house["zip"] or "", "source": "", name: text}
    row = clean_row(1, raw, {}, datetime.now(TIME_ZONE).date())
    value = row.values.get(name)
    if row.reject_reason or value is None:
        reasons = [f.message for f in row.findings if f.field == name]
        raise DecisionRefused(reasons[0] if reasons else row.reject_reason or "Enter a value.")
    return as_text(value)


def _get_item(conn: Connection, item_id: int) -> dict:
    item = conn.execute(
        "SELECT * FROM review_items WHERE id = %s FOR UPDATE", (item_id,)
    ).fetchone()
    if item is None:
        raise NotFound("This question doesn't exist.")
    return item


def _set_value(conn: Connection, property_id: int, name: str, value: str) -> None:
    assert name in SIMPLE_FIELDS  # the name goes into the SQL text, so it must be a known column
    conn.execute(
        f"UPDATE properties p SET {name} ="
        f" (jsonb_populate_record(p, jsonb_build_object(%s::text, %s::text))).{name} WHERE id = %s",
        (name, value, property_id),
    )


def _move(conn: Connection, house: dict, name: str, value: str, reviewer: str) -> int:
    """Correct an address or city, joining the house already there, if any."""
    assert name in ("address", "city")  # the name goes into the SQL text
    new_key = match_key(house | {name: value})
    old_keys = [house["match_key"], *house["other_keys"]]
    other = conn.execute(
        "SELECT id FROM properties WHERE match_key = %s AND merged_into IS NULL AND id <> %s",
        (new_key, house["id"]),
    ).fetchone()
    if other is None:
        conn.execute(
            f"UPDATE properties SET {name} = %s, match_key = %s, other_keys = %s WHERE id = %s",
            (value, new_key, [key for key in old_keys if key != new_key], house["id"]),
        )
        return house["id"]

    target = conn.execute("SELECT * FROM properties WHERE id = %s", (other["id"],)).fetchone()
    join_houses(
        conn, house, target, reviewer,
        f"Joined with a record of the same house whose {name} was wrong.",
    )
    return target["id"]


def join_houses(conn: Connection, extra: dict, target: dict, reviewer: str, reason: str) -> None:
    """Make two houses one. The extra house is kept, but points to the target."""
    conn.execute(
        "UPDATE review_items SET status = 'resolved', decided_by = %s, decided_at = now()"
        " WHERE property_id = %s AND status = 'open'", (reviewer, extra["id"]),
    )
    conn.execute(
        "UPDATE raw_rows SET property_id = %s WHERE property_id = %s", (target["id"], extra["id"])
    )
    conn.execute(
        "UPDATE properties SET merged_into = %s WHERE id = %s OR merged_into = %s",
        (target["id"], extra["id"], extra["id"]),
    )
    # Frees the key, in case the target later turns out to belong at that address.
    conn.execute(
        "UPDATE properties SET match_key = match_key || '|merged ' || id WHERE id = %s",
        (extra["id"],),
    )
    conn.execute(
        "UPDATE properties SET other_keys = other_keys || %s WHERE id = %s",
        ([extra["match_key"], *extra["other_keys"]], target["id"]),
    )
    conn.execute(
        "INSERT INTO change_history (property_id, field, old_value, new_value, actor_type, actor,"
        " reason) VALUES (%s, 'record', %s, %s, 'person', %s, %s)",
        (target["id"], f"{extra['address']}, {extra['city']}",
         f"{target['address']}, {target['city']}", reviewer, reason),
    )
    recheck(conn, target["id"])
