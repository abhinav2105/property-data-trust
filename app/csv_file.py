"""Read an uploaded CSV, or explain why the whole file can't be used."""

import csv
import io

REQUIRED_COLUMNS = (
    "address", "city", "state", "zip", "beds", "baths", "sqft", "list_price", "source",
)


class FileRejected(ValueError):
    """The file can't be imported. The message is shown to the user."""


def read_csv(content: bytes) -> list[dict]:
    """Return one dict per row. Nothing is cleaned here."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # common in Excel exports
    if not text.strip():
        raise FileRejected("The file is empty.")
    if "\0" in text:
        raise FileRejected("This doesn't look like a CSV file.")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        lines = [line for line in reader if any(cell.strip() for cell in line)]
    except csv.Error as error:
        raise FileRejected(f"The file isn't a valid CSV: {error}.") from error

    header = [name.strip().lower() for name in lines[0]]
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise FileRejected(f"Missing required columns: {', '.join(missing)}.")
    repeated = sorted({name for name in header if header.count(name) > 1})
    if repeated:
        raise FileRejected(f"Column names appear more than once: {', '.join(repeated)}.")
    if len(lines) == 1:
        raise FileRejected("The file has column names but no rows.")

    rows = []
    for line in lines[1:]:
        row = dict(zip(header, line))
        if len(line) != len(header):
            # Values may have shifted into the wrong column, so the cleaning
            # step rejects this row. The cells are kept so nothing is lost.
            row["_cells"] = line
        rows.append(row)
    return rows
