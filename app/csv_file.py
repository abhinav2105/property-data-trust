"""Read an uploaded CSV, or explain why the whole file can't be used."""

import csv
import io

REQUIRED_COLUMNS = (
    "address", "city", "state", "zip", "beds", "baths", "sqft", "list_price", "source",
)


# More rows than this would make the import and review pages slow.
MAX_ROWS = 5_000


class FileRejected(ValueError):
    """The file can't be imported. The message is shown to the user."""


def read_csv(content: bytes) -> list[dict]:
    """Return one dict per row. Nothing is cleaned here."""
    text = _decode(content)
    if not text.strip():
        raise FileRejected("The file is empty.")
    if "\0" in text:
        raise FileRejected("This doesn't look like a CSV file.")

    reader = csv.reader(
        io.StringIO(text, newline=""), delimiter=_find_delimiter(text), strict=True
    )
    try:
        lines = [line for line in reader if any(cell.strip() for cell in line)]
    except csv.Error as error:
        raise FileRejected(f"The file isn't a valid CSV: {error}.") from error

    # "List Price" and "list_price" are the same column.
    header = ["_".join(name.lower().replace("_", " ").split()) for name in lines[0]]
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise FileRejected(f"Missing required columns: {', '.join(missing)}.")
    repeated = sorted({name for name in header if header.count(name) > 1})
    if repeated:
        raise FileRejected(f"Column names appear more than once: {', '.join(repeated)}.")
    if len(lines) == 1:
        raise FileRejected("The file has column names but no rows.")
    if len(lines) - 1 > MAX_ROWS:
        raise FileRejected(
            f"The file has {len(lines) - 1:,} rows. Split it into files of {MAX_ROWS:,} or fewer."
        )

    rows = []
    for line in lines[1:]:
        row = dict(zip(header, line))
        if len(line) != len(header):
            # Values may have shifted into the wrong column, so the cleaning
            # step rejects this row. The cells are kept so nothing is lost.
            row["_cells"] = line
        rows.append(row)
    return rows


def _decode(content: bytes) -> str:
    # Excel's "Unicode Text" export is UTF-16 and starts with one of these marks.
    encoding = "utf-16" if content[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        return content.decode(encoding)
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")  # common in older Excel exports


def _find_delimiter(text: str) -> str:
    """Excel uses semicolons in some countries, and tabs in text exports."""
    header = text.lstrip().splitlines()[0]
    return max(",;\t", key=header.count)
