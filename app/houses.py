"""The list of trusted houses, and the clean file made from it."""

import csv
import io

from psycopg import Connection

from app.matching import CORE_FIELDS
from app.reconcile import as_text
from app.reference import LABELS

PAGE_SIZE = 50
# Same names and order as the reference file, then what the reader should know.
EXPORT_COLUMNS = (
    "id", "address", "city", "state", "zip", "property_type", "beds", "baths", "sqft",
    "year_built", "lot_sqft", "list_price", "arv_estimate", "repair_estimate",
    "rent_estimate_monthly", "days_listed", "status", "listed_date", "source", "warnings",
)


def list_houses(conn: Connection, status: str = "", search: str = "", page: int = 1) -> dict:
    counts = {"ready": 0, "warning": 0, "blocked": 0}
    for row in conn.execute(
        "SELECT export_status, count(*) AS n FROM property_status GROUP BY export_status"
    ):
        counts[row["export_status"]] = row["n"]
    # Typed % and _ should be found as written, not act as wildcards.
    text = search.replace("\0", "").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    where = (
        " FROM properties p JOIN property_status s ON s.property_id = p.id"
        " WHERE (%(status)s = '' OR s.export_status = %(status)s)"
        " AND concat_ws(' ', p.address, p.city, p.state, p.zip) ILIKE %(search)s"
    )
    values = {"status": status, "search": f"%{text}%"}
    total = conn.execute(f"SELECT count(*) AS n{where}", values).fetchone()["n"]
    houses = conn.execute(
        "SELECT p.id, p.address, p.city, p.state, p.zip, p.beds, p.baths, p.sqft, p.list_price,"
        f" s.export_status{where} ORDER BY p.city, p.address, p.id"
        " LIMIT %(limit)s OFFSET %(offset)s",
        values | {"limit": PAGE_SIZE, "offset": (page - 1) * PAGE_SIZE},
    ).fetchall()
    for house in houses:
        for name in ("baths", "list_price"):
            house[name] = as_text(house[name])
    files = conn.execute(
        "SELECT count(*) AS n FROM imports WHERE status = 'committed'"
    ).fetchone()["n"]
    return {"files": files, "counts": counts, "total": total, "page_size": PAGE_SIZE, "houses": houses}


def export_csv(conn: Connection, include_gaps: bool = True) -> str:
    """Every house we'd stand behind. Houses without a settled price are left out."""
    statuses = ["ready", "warning"] if include_gaps else ["ready"]
    rows = conn.execute(
        "SELECT p.*,"
        " (SELECT string_agg(DISTINCT r.source, '; ' ORDER BY r.source)"
        "  FROM raw_rows r WHERE r.property_id = p.id) AS source,"
        " (SELECT array_agg(q.field ORDER BY q.field) FROM review_items q"
        "  WHERE q.property_id = p.id AND q.status = 'open') AS open_fields"
        " FROM properties p JOIN property_status s ON s.property_id = p.id"
        " WHERE s.export_status = ANY(%s) ORDER BY p.city, p.address, p.id",
        (statuses,),
    ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(EXPORT_COLUMNS)
    for row in rows:
        row["warnings"] = "; ".join(_warnings(row))
        writer.writerow([_cell(row[name]) for name in EXPORT_COLUMNS])
    return output.getvalue()


def _warnings(row: dict) -> list[str]:
    names = dict.fromkeys([*CORE_FIELDS, *(row["open_fields"] or [])])
    warnings = []
    for name in names:
        label = LABELS.get(name, name.replace("_", " "))
        if row[name] is None:
            warnings.append(f"{label} missing")
        elif name in (row["open_fields"] or []):
            warnings.append(f"{label} waiting for review")
    return warnings


def _cell(value: object) -> str:
    text = as_text(value) or ""
    # A spreadsheet would run text that starts like a formula.
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text
