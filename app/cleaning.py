"""Rules that clean one row at a time.

A rule fixes a value only when the row (or the file's own date pattern) proves
the answer. Otherwise it leaves the value empty and flags it. Nothing here
touches the database, so every rule can be tested on its own.
"""

import difflib
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app import reference as ref


@dataclass(frozen=True)
class Finding:
    problem: str
    field: str | None
    action: str  # fixed, flagged, noted or rejected
    old_value: str | None
    new_value: str | None
    message: str


@dataclass
class CleanRow:
    row_number: int
    raw: dict
    source: str = "Unknown"
    values: dict = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    reject_reason: str | None = None
    # The digits we did receive, used to check a full ZIP from another record.
    partial_zip: str | None = None
    import_id: int | None = None

    @property
    def origin(self) -> str:
        text = f"{self.source}, row {self.row_number}"
        return f"{text} of import {self.import_id}" if self.import_id else text

    def add(self, problem, name, action, message, old=None, new=None):
        self.findings.append(
            Finding(problem, name, action, old, None if new is None else str(new), message)
        )

    def reject(self, message):
        self.reject_reason = message
        self.add("rejected_row", None, "rejected", message)


def clean_rows(rows: list[dict], today: date) -> list[CleanRow]:
    date_orders = detect_date_orders(row.get("listed_date", "") for row in rows)
    return [clean_row(n, row, date_orders, today) for n, row in enumerate(rows, start=1)]


def clean_row(row_number: int, raw: dict, date_orders: dict, today: date) -> CleanRow:
    row = CleanRow(row_number, raw)
    row.source = clean_source(raw.get("source", ""))
    if "_cells" in raw:
        row.reject("This row has the wrong number of columns, so its values may be mixed up.")
        return row

    _clean_location(row)
    if row.reject_reason:
        return row
    _clean_zip(row)
    for name in ref.LIMITS:
        if name in raw:
            _clean_number(row, name)
    for name in ("property_type", "status"):
        if name in raw:
            row.values[name] = _tidy(raw[name]).title() or None
            _note_text_fix(row, name)
    if "listed_date" in raw:
        _clean_date(row, date_orders, today)
    return row


# --- Text and location -------------------------------------------------------


def _tidy(text: str) -> str:
    return " ".join(text.split())


def _capitalize_words(text: str) -> str:
    return " ".join(word[:1].upper() + word[1:].lower() for word in text.split())


def _note_text_fix(row: CleanRow, name: str) -> None:
    old, new = row.raw[name], row.values[name]
    if new is not None and old != new:
        row.add("text_format", name, "fixed", "Tidied spacing, capitals or wording.", old, new)


def clean_source(text: str) -> str:
    name = _tidy(text.replace("_", " ")).lower()
    return ref.SOURCE_NAMES.get(name, name.title()) or "Unknown"


def clean_address(text: str) -> str | None:
    """Return a standard street address, or None if it isn't usable."""
    words = _capitalize_words(re.sub(r"[.,]", " ", text)).split()
    if len(words) < 2 or not re.match(r"\d", words[0]):
        return None
    if not any(re.search(r"[A-Za-z]", word) for word in words[1:]):
        return None
    # The street ending is the last word before any unit number.
    end = len(words)
    for i, word in enumerate(words):
        if i > 1 and (word.lower() in ref.UNIT_WORDS or word.startswith("#")):
            end = i
            break
    if end > 2:
        words[end - 1] = ref.STREET_ENDINGS.get(words[end - 1].lower(), words[end - 1])
    return " ".join(words)


def clean_state(text: str) -> str | None:
    text = _tidy(text.replace(".", ""))
    state = ref.STATE_NAMES.get(text.lower(), text.upper())
    return state if state in ref.STATES else None


def _clean_location(row: CleanRow) -> None:
    address = clean_address(row.raw["address"])
    if address is None:
        row.reject("There's no usable street address, so we can't tell which house this is.")
        return
    city = _capitalize_words(row.raw["city"])
    if not city:
        row.reject("The city is missing, so we can't tell which house this is.")
        return
    state = clean_state(row.raw["state"])
    if state is None:
        row.reject("The state is missing or not a US state, so we can't tell which house this is.")
        return

    row.values.update(address=address, state=state)
    _note_text_fix(row, "address")
    _note_text_fix(row, "state")

    corrected = ref.CITY_CORRECTIONS.get(city.lower())
    row.values["city"] = corrected or city
    if corrected:
        row.add("city_misspelled", "city", "fixed", "Known misspelling.", row.raw["city"], corrected)
        return
    _note_text_fix(row, "city")
    if city not in ref.KNOWN_CITIES:
        close = difflib.get_close_matches(city, ref.KNOWN_CITIES, n=1, cutoff=0.8)
        if close:
            row.add(
                "city_unclear", "city", "flagged",
                f"This may be a misspelling of {close[0]}.", row.raw["city"], close[0],
            )
        else:
            row.add(
                "city_new", "city", "noted",
                "We haven't seen this city before.", row.raw["city"],
            )


def _clean_zip(row: CleanRow) -> None:
    old = row.raw["zip"]
    text = re.sub(r"\.0$", "", old.strip())  # spreadsheets can turn 75236 into 75236.0
    state = row.values["state"]
    row.values["zip"] = None

    if not text:
        row.add("missing_zip", "zip", "flagged", "The ZIP code is missing.")
    elif re.fullmatch(r"\d{3,4}", text):
        row.partial_zip = text
        row.add(
            "short_zip", "zip", "flagged",
            f"The ZIP code has only {len(text)} digits. Adding a digit would be a guess.", old,
        )
    elif not re.fullmatch(r"\d{5}(-?\d{4})?", text):
        row.add("invalid_zip", "zip", "flagged", "This isn't a ZIP code.", old)
    elif state not in ref.STATES_BY_ZIP_DIGIT[text[0]].split():
        row.add("invalid_zip", "zip", "flagged", f"This ZIP code isn't in {state}.", old)
    else:
        row.values["zip"] = text[:5]
        if old != text[:5]:
            row.add("zip_format", "zip", "fixed", "Kept the main 5 digits.", old, text[:5])


# --- Numbers -----------------------------------------------------------------


def parse_number(text: str) -> Decimal | None:
    """Read '$144,000.0' or '2,630 sqft'. Return None if it isn't clearly a number."""
    match = re.fullmatch(
        r"\$?\s*(-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?)\s*(?:sq\.?\s*ft\.?|sf)?",
        text.strip(), re.IGNORECASE,
    )
    return Decimal(match[1].replace(",", "")) if match else None


def _clean_number(row: CleanRow, name: str) -> None:
    old, label = row.raw[name], ref.LABELS[name]
    action = "flagged" if name in ref.REVIEWED_FIELDS else "noted"
    row.values[name] = None

    if not old.strip():
        row.add(f"missing_{name}", name, action, f"The {label} value is missing.")
        return
    number = parse_number(old)
    low, high = ref.LIMITS[name]
    if number is None:
        row.add(f"invalid_{name}", name, action, f"The {label} value isn't a clear number.", old)
    elif not low <= number <= high or (name in ref.WHOLE_NUMBERS and number % 1):
        row.add(f"invalid_{name}", name, action, f"The {label} value isn't believable.", old)
    else:
        row.values[name] = int(number) if number % 1 == 0 else number
        if not re.fullmatch(r"\s*\d+(\.\d+)?\s*", old):
            row.add(
                "number_format", name, "fixed", "Removed symbols and units.", old, row.values[name]
            )


# --- Dates -------------------------------------------------------------------

_YEAR_FIRST = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})")
_YEAR_LAST = re.compile(r"(\d{1,2})([-/])(\d{1,2})[-/](\d{4})")


def detect_date_orders(texts) -> dict[str, str]:
    """Work out from the whole file whether 03-04-2026 is March 4 or April 3.

    A date like 27-05-2026 can only be day first. If such dates all agree for a
    separator, the unclear ones with that separator follow the same order.
    """
    seen: dict[str, set] = {"-": set(), "/": set()}
    for text in texts:
        match = _YEAR_LAST.fullmatch(text.strip())
        if match:
            first, separator, second = int(match[1]), match[2], int(match[3])
            if first > 12 >= second:
                seen[separator].add("day_first")
            elif second > 12 >= first:
                seen[separator].add("month_first")
    return {separator: orders.pop() for separator, orders in seen.items() if len(orders) == 1}


def parse_date(text: str, orders: dict[str, str]) -> tuple[date | None, bool]:
    """Return (date, unclear). Unclear means it could be two different dates."""
    text = text.strip()
    try:
        if match := _YEAR_FIRST.fullmatch(text):
            return date(int(match[1]), int(match[2]), int(match[3])), False
        if match := _YEAR_LAST.fullmatch(text):
            first, separator, second, year = int(match[1]), match[2], int(match[3]), int(match[4])
            if first > 12:
                return date(year, second, first), False
            if second > 12 or first == second:
                return date(year, first, second), False
            order = orders.get(separator)
            if order is None:
                return None, True
            month, day = (second, first) if order == "day_first" else (first, second)
            return date(year, month, day), False
    except ValueError:  # such as February 30
        pass
    return None, False


def _clean_date(row: CleanRow, orders: dict[str, str], today: date) -> None:
    old = row.raw["listed_date"]
    row.values["listed_date"] = None
    if not old.strip():
        row.add("missing_listed_date", "listed_date", "noted", "The listing date is missing.")
        return
    listed, unclear = parse_date(old, orders)
    if unclear:
        row.add(
            "unclear_date", "listed_date", "flagged",
            "This could be two different dates, and the file doesn't show which.", old,
        )
        return
    if listed is None:
        row.add("invalid_listed_date", "listed_date", "flagged", "This isn't a real date.", old)
        return

    row.values["listed_date"] = listed
    if old != listed.isoformat():
        row.add("date_format", "listed_date", "fixed", "Changed to YYYY-MM-DD.", old, listed)
    days = row.values.get("days_listed")
    if listed > today:
        row.add("future_date", "listed_date", "noted", "The listing date is in the future.", old)
    elif days is not None and listed + timedelta(days=days) > today:
        row.add(
            "date_mismatch", "listed_date", "noted",
            f"It can't have been listed for {days} days by now if it was listed on {listed}.", old,
        )
