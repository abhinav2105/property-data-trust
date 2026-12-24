"""Decide how incoming data changes a house we already trust.

Three rules protect trusted data:
1. A blank never replaces a value.
2. A person's decision is never overwritten. New evidence reopens the question.
3. When sources disagree, the trusted value stays until a person decides.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.matching import MERGED_FIELDS, House, Question
from app.reference import LABELS

UPDATED_FIELDS = (*MERGED_FIELDS, "listed_date")


@dataclass(frozen=True)
class Change:
    field: str
    old: object
    new: object
    reason: str


@dataclass
class Trusted:
    """What the database already knows about a house."""

    values: dict
    human_fields: frozenset[str] = frozenset()
    open_problems: dict[str, str] = field(default_factory=dict)  # field -> problem
    # Values a person has already seen when deciding a field.
    considered: dict[str, set[str]] = field(default_factory=dict)


@dataclass
class Plan:
    changes: list[Change] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)
    answered: list[str] = field(default_factory=list)  # fields whose open question is settled


def as_text(value: object) -> str | None:
    """One spelling per value, so 150000, '150000' and 150000.00 compare equal."""
    if value is None:
        return None
    try:
        return f"{Decimal(str(value)).normalize():f}"
    except InvalidOperation:
        return str(value)


def plan_update(house: House, trusted: Trusted) -> Plan:
    plan = Plan()
    questions = {question.field: question for question in house.questions}
    for name in UPDATED_FIELDS:
        current, incoming = trusted.values.get(name), house.values.get(name)
        question = questions.get(name)
        if name in trusted.human_fields:
            _protect_decision(plan, house, trusted, name)
        elif question and (question.problem.startswith("conflict_") or current is None):
            plan.questions.append(question)
        elif incoming is not None:
            if as_text(incoming) != as_text(current):
                plan.changes.append(Change(name, current, incoming, house.reasons[name]))
            if name in trusted.open_problems:
                plan.answered.append(name)
    return plan


def _protect_decision(plan: Plan, house: House, trusted: Trusted, name: str) -> None:
    considered = trusted.considered.get(name, set()) | {as_text(trusted.values.get(name))}
    offers = [row for row in house.rows if row.values.get(name) is not None]
    if all(as_text(row.values[name]) in considered for row in offers):
        return
    label = LABELS.get(name, name.replace("_", " "))
    plan.questions.append(
        Question(
            name, f"new_evidence_{name}",
            f"A person already decided the {label}, but a new file says something different.",
            tuple(
                {
                    "value": str(row.values[name]), "source": row.source,
                    "row_number": row.row_number, "import_id": row.import_id,
                    "listed_date": str(row.values.get("listed_date") or "") or None,
                    "warnings": [],
                }
                for row in offers
            ),
        )
    )
