"""Group cleaned rows into houses and settle what each house's values are.

Two rows are the same house when the street address, city and state match. The
source file's id is ignored because the same id appears on different houses.
A value is used only when every record that has one agrees. Anything else
becomes a question for a person, with a suggestion when the evidence allows.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date

from app.cleaning import CleanRow
from app.reference import LABELS, LIMITS, REVIEWED_FIELDS

CORE_FIELDS = ("list_price", "beds", "baths", "sqft", "zip")
MERGED_FIELDS = ("zip", "property_type", "status", *LIMITS)
LOOKALIKE_FIELDS = (
    "year_built", "lot_sqft", "arv_estimate", "repair_estimate", "rent_estimate_monthly",
)
# Without a trusted price the house stays out of the export.
BLOCKING_FIELDS = {"list_price"}
# How far apart two sources' quality scores must be to count as evidence.
MIN_SCORE_GAP = 0.05


@dataclass(frozen=True)
class Suggestion:
    value: object = None
    strength: str = "none"  # strong, weak or none
    reason: str = "Not enough evidence. Check with the source."


@dataclass(frozen=True)
class Question:
    """Something only a person can decide."""

    field: str
    problem: str
    message: str
    candidates: tuple[dict, ...] = ()
    suggestion: Suggestion = Suggestion()

    @property
    def blocks_export(self) -> bool:
        return self.field in BLOCKING_FIELDS


@dataclass
class House:
    match_key: str
    rows: list[CleanRow]
    values: dict = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)  # why each value was chosen
    questions: list[Question] = field(default_factory=list)

    @property
    def export_status(self) -> str:
        if any(question.blocks_export for question in self.questions):
            return "blocked"
        return "warning" if self.questions else "ready"


def match_key(values: dict) -> str:
    return "|".join((values["address"], values["city"], values["state"])).lower()


def build_houses(
    rows: list[CleanRow], today: date, other_keys: dict[str, str] | None = None
) -> list[House]:
    """Merge rows into houses. Also updates each row's findings with the outcome.

    other_keys maps a key a person has corrected (such as a misspelled city) to
    the house's real key.
    """
    other_keys = other_keys or {}
    groups: dict[str, list[CleanRow]] = defaultdict(list)
    for row in rows:
        if not row.reject_reason:
            key = match_key(row.values)
            groups[other_keys.get(key, key)].append(row)

    scores = source_scores(rows)
    zips_by_city = defaultdict(set)
    for group in groups.values():
        for row in group:
            if row.values["zip"]:
                zips_by_city[row.values["city"], row.values["state"]].add(row.values["zip"])

    houses = []
    for key, group in groups.items():
        house = House(key, group)
        for name in ("address", "city", "state"):
            house.values[name] = group[0].values[name]
            house.reasons[name] = "Used to identify the house."
        for name in MERGED_FIELDS:
            _settle(house, name, scores, today)
        _settle_listed_date(house, today)
        _ask_about_city(house)
        _offer_known_zips(house, zips_by_city[group[0].values["city"], group[0].values["state"]])
        for row in group[1:]:
            row.add(
                "duplicate", None, "fixed",
                f"Same address as row {group[0].row_number}, so the records were merged.",
            )
        houses.append(house)
    _note_lookalikes(houses)
    return houses


def source_scores(rows: list[CleanRow]) -> dict[str, float]:
    """Share of the five core values that arrived usable, for each source (0 to 1)."""
    total, bad = defaultdict(int), defaultdict(int)
    for row in rows:
        total[row.source] += len(CORE_FIELDS)
        if row.reject_reason:
            bad[row.source] += len(CORE_FIELDS)
        else:
            bad[row.source] += sum(row.values[name] is None for name in CORE_FIELDS)
    return {source: 1 - bad[source] / total[source] for source in total}


# --- Settling one field ------------------------------------------------------


def _settle(house: House, name: str, scores: dict, today: date) -> None:
    having = [row for row in house.rows if row.values.get(name) is not None]
    options = {row.values[name] for row in having}
    house.values[name] = None

    if not options:
        _ask_about_missing(house, name)
        return
    if len(options) > 1:
        house.questions.append(
            Question(
                name, f"conflict_{name}", f"The records disagree on the {_label(name)}.",
                _candidates(having, name), suggest(house.rows, name, scores, today),
            )
        )
        return

    value = options.pop()
    if name == "zip" and not _fits_partial_zips(value, house.rows):
        house.questions.append(
            Question(
                "zip", "conflict_zip",
                "One record's cut-off ZIP code doesn't match the full one from another record.",
                _candidates(having, name),
            )
        )
        return
    house.values[name] = value
    house.reasons[name] = (
        f"All {len(having)} records with a value agree."
        if len(having) > 1
        else f"From {having[0].origin}."
    )
    _mark_filled(house, name, value, having[0])


def _mark_filled(house: House, name: str, value: object, origin: CleanRow) -> None:
    """A flagged gap that another record answered no longer needs a person."""
    for row in house.rows:
        for i, finding in enumerate(row.findings):
            if finding.field == name and row.values.get(name) is None:
                row.findings[i] = replace(
                    finding, action="fixed", new_value=str(value),
                    message=f"{finding.message} Used the value from {origin.origin},"
                    " for the same house.",
                )


def _ask_about_missing(house: House, name: str) -> None:
    if name not in REVIEWED_FIELDS:
        return
    findings = [f for row in house.rows for f in row.findings if f.field == name]
    if findings:
        house.questions.append(Question(name, findings[0].problem, findings[0].message))


def _settle_listed_date(house: House, today: date) -> None:
    """Use the earliest listing date that could be true. Every date stays in the raw rows."""
    dated = [row for row in house.rows if row.values.get("listed_date")]
    house.values["listed_date"] = None
    if not dated:
        _ask_about_missing(house, "listed_date")
        return
    doubtful = {"future_date", "date_mismatch"}
    believable = [r for r in dated if not doubtful & {f.problem for f in r.findings}]
    chosen = min(believable or dated, key=lambda row: row.values["listed_date"])
    house.values["listed_date"] = chosen.values["listed_date"]
    house.reasons["listed_date"] = (
        f"Earliest {'believable ' if believable else ''}date,"
        f" from {chosen.origin}."
    )
    _mark_filled(house, "listed_date", chosen.values["listed_date"], chosen)


def _ask_about_city(house: House) -> None:
    for finding in house.rows[0].findings:
        if finding.problem == "city_unclear":
            house.questions.append(
                Question(
                    "city", finding.problem, finding.message,
                    suggestion=Suggestion(finding.new_value, "weak", finding.message),
                )
            )


def _offer_known_zips(house: House, known: set[str]) -> None:
    """List this city's ZIP codes that start with the digits we received."""
    partials = {row.partial_zip for row in house.rows if row.partial_zip}
    for i, question in enumerate(house.questions):
        if question.problem == "short_zip" and len(partials) == 1:
            matches = sorted(z for z in known if z.startswith(next(iter(partials))))
            house.questions[i] = replace(
                question,
                candidates=tuple(
                    {"value": z, "note": "Used by other houses in this city"} for z in matches
                ),
            )


def _fits_partial_zips(full: str, rows: list[CleanRow]) -> bool:
    # A spreadsheet can also drop a leading zero, so 07030 may arrive as 7030.
    return all(
        full.startswith(row.partial_zip) or full == "0" + row.partial_zip
        for row in rows if row.partial_zip
    )


def _candidates(rows: list[CleanRow], name: str) -> tuple[dict, ...]:
    return tuple(
        {
            "value": str(row.values[name]),
            "source": row.source,
            "row_number": row.row_number,
            "import_id": row.import_id,
            "listed_date": str(row.values.get("listed_date") or "") or None,
            "warnings": [f.message for f in row.findings if f.action in ("flagged", "noted")],
        }
        for row in rows
    )


def _label(name: str) -> str:
    return LABELS.get(name, name.replace("_", " "))


# --- Suggestions -------------------------------------------------------------


def suggest(rows: list[CleanRow], name: str, scores: dict, today: date) -> Suggestion:
    """Suggest a value when records disagree. A person still decides."""
    supporters: dict[object, list[CleanRow]] = defaultdict(list)
    for row in rows:
        if row.values.get(name) is not None:
            supporters[row.values[name]].append(row)
    # One source repeating itself is still one opinion.
    votes = {value: len({row.source for row in group}) for value, group in supporters.items()}
    total = len({row.source for group in supporters.values() for row in group})
    top = max(votes.values())
    leaders = [value for value, count in votes.items() if count == top]
    if len(leaders) == 1 and top > total / 2:
        return Suggestion(leaders[0], "strong", f"{top} of {total} sources agree.")

    # No majority: see whether the smaller clues point the same way.
    tied = {value: supporters[value] for value in leaders} if len(leaders) > 1 else supporters
    clues = [
        clue for clue in (_healthier_record(tied), _newer_record(tied, today)) if clue
    ] or [clue for clue in (_better_source(tied, scores),) if clue]
    if not clues or len({value for value, _ in clues}) > 1:
        return Suggestion()
    reasons = " ".join(reason for _, reason in clues)
    return Suggestion(clues[0][0], "weak", f"No majority. {reasons}")


def _healthier_record(tied: dict) -> tuple | None:
    healthy = [
        value for value, rows in tied.items()
        if not any(f.problem.startswith("invalid_") for row in rows for f in row.findings)
    ]
    if len(healthy) == 1:
        return healthy[0], "The other record also has an impossible value."
    return None


def _newer_record(tied: dict, today: date) -> tuple | None:
    newest = {}
    for value, rows in tied.items():
        dates = [d for row in rows if (d := row.values.get("listed_date")) and d <= today]
        if not dates:
            return None
        newest[value] = max(dates)
    latest = max(newest.values())
    leaders = [value for value, day in newest.items() if day == latest]
    return (leaders[0], "The suggested value has the newer date.") if len(leaders) == 1 else None


def _better_source(tied: dict, scores: dict) -> tuple | None:
    ranked = sorted(
        ((max(scores[row.source] for row in rows), i, value)
         for i, (value, rows) in enumerate(tied.items())),
        reverse=True,
    )
    if ranked[0][0] - ranked[1][0] >= MIN_SCORE_GAP:
        return ranked[0][2], "The suggested value comes from a more reliable source."
    return None


# --- Lookalikes --------------------------------------------------------------


def _note_lookalikes(houses: list[House]) -> None:
    """Different addresses with identical details are noted, never merged."""
    groups = defaultdict(list)
    for house in houses:
        details = tuple(house.values.get(name) for name in LOOKALIKE_FIELDS)
        if None not in details:
            groups[house.values["city"], house.values["state"], details].append(house)
    for group in groups.values():
        for house in group if len(group) > 1 else ():
            others = len(group) - 1
            house.rows[0].add(
                "lookalike", None, "noted",
                f"Matches the details of {others} other {'address' if others == 1 else 'addresses'}"
                " in this city. Kept separate because the addresses differ.",
            )
