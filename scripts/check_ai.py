"""Test the real AI against pairs whose right answer we know.

Run by hand: python scripts/check_ai.py

It uses one request for the pairs and one for a price conflict. The answers in
tests/data are never sent to the AI. Nothing is written to the database.
"""

import json
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import ai, duplicates, opinions  # noqa: E402
from app.cleaning import clean_address, clean_rows  # noqa: E402
from app.csv_file import read_csv  # noqa: E402
from app.matching import build_houses  # noqa: E402

DATA = ROOT / "tests" / "data"


def known_pairs() -> list[dict]:
    rows = clean_rows(read_csv((DATA / "similar-addresses.csv").read_bytes()), date(2026, 12, 23))
    houses = [
        house.values | {"id": i}
        for i, house in enumerate(build_houses(rows, date(2026, 12, 23)), start=1)
    ]
    by_id = {house["id"]: house for house in houses}
    return [
        {"id": i, "first": by_id[a], "second": by_id[b], "why": why}
        for i, (a, b, why) in enumerate(duplicates.find_pairs(houses), start=1)
    ]


def check_pairs() -> None:
    answers = json.loads((DATA / "similar-addresses-answers.json").read_text())
    # The answer key has addresses as they appear in the file, so clean them the same way.
    expected = {
        frozenset((clean_address(a["first"]), clean_address(a["second"]))): a["answer"]
        for a in answers
    }
    pairs = known_pairs()
    facts = duplicates.build_facts(pairs)
    answer, model = ai.request_answer(duplicates.INSTRUCTIONS, facts, duplicates.SCHEMA)
    duplicates.check_verdicts(answer, facts)
    verdicts = {item["id"]: item for item in answer["pairs"]}
    right = 0
    print(f"Possible duplicates ({model})")
    for pair in pairs:
        first, second = pair["first"]["address"], pair["second"]["address"]
        verdict = verdicts[pair["id"]]
        correct = verdict["verdict"] == expected[frozenset((first, second))]
        right += correct
        print(f"  {'RIGHT' if correct else 'WRONG'}  {first} / {second}")
        print(f"         {verdict['verdict']}, {verdict['confidence']}: {verdict['reason']}")
    print(f"  {right} of {len(pairs)} right\n")


def check_conflict() -> None:
    rows = clean_rows(read_csv((DATA / "messy-properties.csv").read_bytes()), date(2026, 12, 23))
    house = next(
        h for h in build_houses(rows, date(2026, 12, 23)) if h.values["address"] == "4347 Ash Ave"
    )
    question = house.questions[0]
    facts = opinions.build_facts(
        {**house.values, "field": question.field, "message": question.message,
         "candidates": list(question.candidates), "suggested_value": None},
        [{"source": row.source, "data": row.raw} for row in house.rows],
    )
    answer, model = ai.request_answer(
        opinions.INSTRUCTIONS, facts, opinions.build_schema(facts["allowed_choices"])
    )
    opinions.check_opinion(answer, facts)
    print(f"Second opinion on 4347 Ash Ave ({model})")
    print(f"  Our rule leans to {question.suggestion.value}. The AI chose {answer['choice']},"
          f" {answer['confidence']} confidence.")
    for reason in answer["reasons"]:
        print(f"  - {reason}")
    print(f"  Next step: {answer['next_step']}")


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    for check in (check_pairs, check_conflict):
        try:
            check()
        except (ai.AIUnavailable, ai.AnswerRefused) as error:
            print(f"  No result: {error}\n")
