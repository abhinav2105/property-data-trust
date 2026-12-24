from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from app.cleaning import clean_rows
from app.csv_file import read_csv
from app.matching import build_houses, source_scores

TODAY = date(2026, 12, 23)
DATA = Path(__file__).parent / "data"
BASE = {
    "id": "P1", "address": "1 Oak St", "city": "Dallas", "state": "TX", "zip": "75236",
    "beds": "3", "baths": "2", "sqft": "1500", "list_price": "150000",
    "source": "Partner Feed", "listed_date": "2026-11-01",
}


def houses(*changes):
    return build_houses(clean_rows([BASE | change for change in changes], TODAY), TODAY)


def question(house):
    assert len(house.questions) == 1
    return house.questions[0]


# --- Which rows are the same house? ---


def test_same_address_written_differently_is_one_house():
    result = houses({}, {"address": "1 OAK STREET", "city": "dallas ", "id": "P9"})
    assert len(result) == 1


@pytest.mark.parametrize(
    "change", [{"address": "2 Oak St"}, {"city": "Houston", "zip": "77098"}]
)
def test_same_id_and_details_at_another_address_is_another_house(change):
    assert len(houses({}, change)) == 2


# --- Filling gaps ---


@pytest.mark.parametrize(
    "gap", [{"beds": ""}, {"baths": ""}, {"sqft": "45000"}, {"list_price": "12"}, {"zip": ""}]
)
def test_a_gap_is_filled_from_another_record_of_the_same_house(gap):
    house = houses({}, gap | {"source": "LEGACY"})[0]
    name = next(iter(gap))
    assert str(house.values[name]) == BASE[name]
    assert house.export_status == "ready"
    finding = next(f for f in house.rows[1].findings if f.field == name)
    assert (finding.action, finding.new_value) == ("fixed", BASE[name])
    assert "Partner Feed, row 1" in finding.message


def test_a_gap_no_record_can_fill_stays_empty_and_warns():
    house = houses({"beds": ""}, {"beds": "", "source": "LEGACY"})[0]
    assert house.values["beds"] is None
    assert question(house).problem == "missing_beds"
    assert house.export_status == "warning"


def test_no_usable_price_blocks_the_export():
    house = houses({"list_price": "9999999"})[0]
    assert house.values["list_price"] is None
    assert house.export_status == "blocked"


def test_a_cut_off_zip_is_completed_only_when_the_digits_match():
    good = houses({"zip": "7523"}, {"source": "LEGACY"})[0]
    assert good.values["zip"] == "75236"
    bad = houses({"zip": "7524"}, {"source": "LEGACY"})[0]
    assert bad.values["zip"] is None
    assert question(bad).problem == "conflict_zip"


def test_a_cut_off_zip_alone_lists_options_but_suggests_nothing():
    result = houses({"zip": "7523"}, {"address": "2 Oak St"}, {"address": "3 Oak St", "zip": "75238"})
    asked = question(result[0])
    assert [c["value"] for c in asked.candidates] == ["75236", "75238"]
    assert asked.suggestion.strength == "none"


# --- Conflicts and suggestions ---


def price_conflict(*changes):
    house = houses(*changes)[0]
    assert house.values["list_price"] is None
    assert house.export_status == "blocked"
    return question(house).suggestion


def test_majority_gives_a_strong_suggestion():
    result = price_conflict(
        {}, {"source": "LEGACY"}, {"source": "county_records", "list_price": "140000"}
    )
    assert (result.value, result.strength) == (150000, "strong")
    assert result.reason == "2 of 3 sources agree."


def test_one_source_repeating_itself_is_not_a_majority():
    result = price_conflict({}, {}, {"source": "LEGACY", "list_price": "140000"})
    assert result.strength == "none"


def test_tie_leans_to_the_newer_record():
    result = price_conflict(
        {}, {"source": "LEGACY", "list_price": "140000", "listed_date": "2026-12-01"}
    )
    assert (result.value, result.strength) == (140000, "weak")


def test_tie_ignores_dates_in_the_future():
    result = price_conflict(
        {}, {"source": "LEGACY", "list_price": "140000", "listed_date": "2026-12-27"}
    )
    assert result.strength == "none"


def test_tie_with_clues_that_disagree_suggests_nothing():
    result = price_conflict(
        {},
        {"source": "LEGACY", "list_price": "140000", "listed_date": "2026-12-01",
         "year_built": "3000"},
    )
    assert (result.value, result.strength) == (None, "none")


def test_disagreement_on_beds_asks_a_person_but_only_warns():
    house = houses({}, {"beds": "4", "source": "LEGACY"})[0]
    assert question(house).problem == "conflict_beds"
    assert house.export_status == "warning"


def test_listing_date_is_the_earliest_believable_one():
    house = houses(
        {"listed_date": "2026-12-27"}, {"listed_date": "2026-11-20"}, {"listed_date": "2026-11-05"}
    )[0]
    assert house.values["listed_date"] == date(2026, 11, 5)


def test_rejected_rows_never_become_houses():
    assert len(houses({}, {"address": ""})) == 1


# --- The real file ---


@pytest.fixture(scope="module")
def messy():
    rows = clean_rows(read_csv((DATA / "messy-properties.csv").read_bytes()), TODAY)
    return rows, build_houses(rows, TODAY)


def test_messy_file_totals_match_counts_worked_out_separately(messy):
    rows, result = messy
    assert (len(rows), len(result)) == (187, 120)
    assert Counter(h.export_status for h in result) == {"ready": 68, "warning": 44, "blocked": 8}
    asked = Counter(q.field for h in result for q in h.questions)
    assert asked == {"zip": 20, "beds": 12, "baths": 12, "sqft": 7, "list_price": 8}
    assert sum(q.problem == "conflict_list_price" for h in result for q in h.questions) == 3


def test_the_three_real_price_conflicts(messy):
    result = {
        h.values["address"]: h.questions[0].suggestion
        for h in messy[1] if any(q.problem == "conflict_list_price" for q in h.questions)
    }
    assert {address: (s.value, s.strength) for address, s in result.items()} == {
        "7562 Magnolia Blvd": (106000, "strong"),
        "5244 Sycamore St": (218000, "strong"),
        "4347 Ash Ave": (322000, "weak"),
    }


def test_merged_houses_agree_with_the_clean_reference_file(messy):
    """The rules never see this file. It is only used to check their answers."""
    found = {h.match_key: h for h in messy[1]}
    for clean in build_houses(
        clean_rows(read_csv((DATA / "properties.csv").read_bytes()), TODAY), TODAY
    ):
        for name in ("zip", "beds", "baths", "sqft", "year_built", "list_price"):
            value = found[clean.match_key].values[name]
            assert value is None or value == clean.values[name], (clean.match_key, name)


def test_source_scores(messy):
    scores = source_scores(messy[0])
    assert {s: round(v * 100, 1) for s, v in scores.items()} == {
        "Partner Feed": 92.9, "Manual Entry": 91.0, "Agent Spreadsheet": 89.7,
        "County Records": 88.4, "Legacy System": 88.2,
    }
