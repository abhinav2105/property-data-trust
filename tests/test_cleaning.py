from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.cleaning import (
    clean_address, clean_rows, clean_source, detect_date_orders, parse_date, parse_number,
)
from app.csv_file import read_csv

TODAY = date(2026, 12, 23)
DATA = Path(__file__).parent / "data"
GOOD = {
    "address": "1 Oak St", "city": "Dallas", "state": "TX", "zip": "75236", "beds": "3",
    "baths": "2", "sqft": "1500", "list_price": "150000", "source": "LEGACY",
    "days_listed": "10", "listed_date": "2026-11-01",
}


def clean(**changes):
    return clean_rows([GOOD | changes], TODAY)[0]


def problems(row):
    return {f.problem: f.action for f in row.findings}


def test_a_good_row_has_no_findings():
    assert clean().findings == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("696 Poplar Lane", "696 Poplar Ln"),
        ("626 ASH DR", "626 Ash Dr"),
        ("  12  oak street. ", "12 Oak St"),
        ("12 Court Street", "12 Court St"),  # only the ending changes, not the name
        ("12 Oak Avenue Apt 4", "12 Oak Ave Apt 4"),
        ("", None), ("Oak Street", None), ("1234", None), ("PO Box 12", None),
    ],
)
def test_address(text, expected):
    assert clean_address(text) == expected


@pytest.mark.parametrize("text", ["ATLANTA", "atlanta ", " Atlanta"])
def test_city_case_and_spaces_are_fixed(text):
    row = clean(city=text, state="GA", zip="30303")
    assert row.values["city"] == "Atlanta"
    assert problems(row) == {"text_format": "fixed"}


def test_known_city_misspelling_is_fixed_but_a_new_one_is_only_suggested():
    known = clean(city="Kansas Cty", state="MO", zip="64148")
    assert (known.values["city"], problems(known)) == ("Kansas City", {"city_misspelled": "fixed"})
    new = clean(city="Huoston")
    assert (new.values["city"], problems(new)) == ("Huoston", {"city_unclear": "flagged"})
    assert new.findings[-1].new_value == "Houston"


def test_a_real_city_we_have_not_seen_is_accepted_with_a_note():
    assert problems(clean(city="Austin", zip="78701")) == {"city_new": "noted"}


def test_short_zip_is_never_padded():
    row = clean(city="Kansas City", state="MO", zip="6414")
    assert row.values["zip"] is None
    assert row.partial_zip == "6414"
    assert problems(row) == {"short_zip": "flagged"}


@pytest.mark.parametrize(
    "text, value, problem",
    [
        ("75236-9363", "75236", "zip_format"),
        ("75236.0", "75236", "zip_format"),
        ("", None, "missing_zip"),
        ("ABCDE", None, "invalid_zip"),
        ("30303", None, "invalid_zip"),  # a Georgia ZIP on a Texas house
    ],
)
def test_zip(text, value, problem):
    row = clean(zip=text)
    assert row.values["zip"] == value
    assert list(problems(row)) == [problem]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("$144,000.0", 144000), ("2,630 sqft", 2630), ("2.5", Decimal("2.5")), ("-5", -5),
        ("12,34", None), ("about 5", None), ("150k", None), ("", None),
    ],
)
def test_parse_number(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize(
    "name, text",
    [("list_price", "12"), ("list_price", "1200"), ("list_price", "9999999"), ("list_price", "-1"),
     ("sqft", "120"), ("sqft", "45000"), ("beds", "2.5"), ("baths", "abc")],
)
def test_impossible_values_are_removed_and_flagged(name, text):
    row = clean(**{name: text})
    assert row.values[name] is None
    assert problems(row) == {f"invalid_{name}": "flagged"}
    assert row.findings[0].old_value == text


def test_a_missing_value_stays_missing():
    row = clean(beds="")
    assert row.values["beds"] is None
    assert problems(row) == {"missing_beds": "flagged"}


def test_unclear_dates_follow_the_pattern_of_the_file():
    orders = detect_date_orders(["27-05-2026", "02-04-2026", "5/25/2026"])
    assert orders == {"-": "day_first", "/": "month_first"}
    assert parse_date("02-04-2026", orders) == (date(2026, 4, 2), False)
    assert parse_date("2/4/2026", orders) == (date(2026, 2, 4), False)


@pytest.mark.parametrize("others", [[], ["27-05-2026", "05-27-2026"]])
def test_unclear_dates_are_flagged_when_the_file_gives_no_clear_pattern(others):
    rows = clean_rows([GOOD | {"listed_date": d} for d in ["02-04-2026", *others]], TODAY)
    assert rows[0].values["listed_date"] is None
    assert problems(rows[0]) == {"unclear_date": "flagged"}


@pytest.mark.parametrize(
    "listed, days, problem",
    [("2026-12-27", "10", "future_date"), ("2026-12-06", "78", "date_mismatch")],
)
def test_suspicious_dates_are_noted_but_kept(listed, days, problem):
    row = clean(listed_date=listed, days_listed=days)
    assert row.values["listed_date"] == date.fromisoformat(listed)
    assert problems(row) == {problem: "noted"}


def test_not_a_real_date():
    assert problems(clean(listed_date="2026-02-30")) == {"invalid_listed_date": "flagged"}


@pytest.mark.parametrize("change", [{"address": ""}, {"city": " "}, {"state": "ZZ"}, {"_cells": []}])
def test_rows_we_cannot_place_are_rejected_with_a_reason(change):
    row = clean(**change)
    assert row.reject_reason
    assert problems(row) == {"rejected_row": "rejected"}


def test_source_names_are_standardized():
    assert clean_source("county_records") == "County Records"
    assert clean_source("LEGACY") == "Legacy System"
    assert clean_source("") == "Unknown"


def test_messy_file_matches_counts_worked_out_separately():
    rows = clean_rows(read_csv((DATA / "messy-properties.csv").read_bytes()), TODAY)
    counts = Counter(f.problem for row in rows for f in row.findings)
    assert len(rows) == 187
    assert not any(row.reject_reason for row in rows)
    expected = {
        "invalid_list_price": 10, "invalid_sqft": 10, "missing_sqft": 6, "missing_beds": 20,
        "missing_baths": 21, "missing_zip": 12, "short_zip": 15, "zip_format": 5,
        "city_misspelled": 7, "number_format": 17, "date_format": 134, "future_date": 4,
    }
    assert {name: counts[name] for name in expected} == expected
    # 23 rows in total can't be true, and 4 of those dates are simply in the future.
    assert counts["future_date"] + counts["date_mismatch"] == 23


def test_the_clean_file_needs_no_review():
    rows = clean_rows(read_csv((DATA / "properties.csv").read_bytes()), TODAY)
    assert len(rows) == 30
    assert not [f for row in rows for f in row.findings if f.action != "fixed"]


@pytest.mark.parametrize("text", ["CO", "co", "Colorado", " colorado ", "Co."])
def test_state_names_and_codes(text):
    row = clean(city="Denver", state=text, zip="80202")
    assert (row.values["state"], row.reject_reason) == ("CO", None)
