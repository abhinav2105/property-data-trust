"""The house list and the export, against a real database."""

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.houses import _cell
from app.main import app

MESSY = (Path(__file__).parent / "data" / "messy-properties.csv").read_bytes()
CLEAN = (Path(__file__).parent / "data" / "properties.csv").read_text()
client = TestClient(app)


def commit(content):
    item = client.post("/api/imports", files={"file": ("t.csv", content)}).json()["id"]
    return client.post(f"/api/imports/{item}/commit").json()


@pytest.fixture
def messy(db):
    commit(MESSY)
    return db


def export(query=""):
    response = client.get(f"/api/export.csv{query}")
    assert response.status_code == 200
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_export_leaves_out_houses_without_a_settled_price(messy):
    rows = export()
    assert len(rows) == 112
    assert all(float(row["list_price"]) > 0 for row in rows)
    assert "4347 Ash Ave" not in {row["address"] for row in rows}
    ids = [int(row["id"]) for row in rows]
    assert ids == sorted(ids)


def test_export_names_every_gap_instead_of_hiding_it(messy):
    rows = export()
    assert sum(bool(row["warnings"]) for row in rows) == 44
    for row in rows:
        gaps = [name for name in ("zip", "beds", "baths", "sqft") if not row[name]]
        assert len(gaps) == len([w for w in row["warnings"].split("; ") if w])


def test_export_can_hold_only_complete_houses(messy):
    rows = export("?include_gaps=false")
    assert len(rows) == 68
    assert not any(row["warnings"] for row in rows)


def test_exported_values_agree_with_the_clean_reference_file(messy):
    """The rules never see the reference file. It is only used to check their answers."""
    exported = {(row["address"], row["city"]): row for row in export()}
    checked = 0
    for clean in csv.DictReader(io.StringIO(CLEAN)):
        row = exported.get((clean["address"], clean["city"]))
        if row is None:
            continue  # held back until its price is settled
        for name in ("zip", "beds", "baths", "sqft", "list_price", "year_built"):
            if row[name]:
                assert float(row[name]) == float(clean[name]), (clean["address"], name)
                checked += 1
    assert checked > 100


def test_a_decision_puts_the_house_in_the_export(messy):
    item = next(
        i for i in client.get("/api/reviews").json() if i["address"] == "4347 Ash Ave"
    )
    client.post(
        f"/api/reviews/{item['id']}/decision", json={"value": "322000", "reviewer": "Abhi"}
    )
    row = next(r for r in export() if r["address"] == "4347 Ash Ave")
    assert (row["list_price"], row["warnings"]) == ("322000", "")


def test_our_own_export_can_be_imported_again_without_changing_anything(messy):
    content = client.get("/api/export.csv").content
    result = commit(content)
    assert result["result"]["new_houses"] == 0
    assert result["result"]["changed_values"] == 0


@pytest.mark.parametrize(
    "text, saved",
    [("=1+1", "'=1+1"), ("@cmd", "'@cmd"), ("1 Oak St", "1 Oak St"), (None, ""), (2.50, "2.5")],
)
def test_cells_cannot_run_as_spreadsheet_formulas(text, saved):
    assert _cell(text) == saved


def test_list_filters_searches_and_pages(messy):
    everything = client.get("/api/properties").json()
    assert everything["counts"] == {"ready": 68, "warning": 44, "blocked": 8}
    assert (everything["total"], len(everything["houses"])) == (120, 50)
    last = client.get("/api/properties?page=3").json()["houses"]
    assert len(last) == 20
    assert client.get("/api/properties?status=blocked").json()["total"] == 8
    found = client.get("/api/properties", params={"search": "4347 ash"}).json()["houses"]
    assert [house["address"] for house in found] == ["4347 Ash Ave"]
    assert client.get("/api/properties", params={"search": "%"}).json()["total"] == 0
    assert client.get("/api/properties?status=nope").status_code == 422
    assert client.get("/api/properties?search=%00").status_code == 200


def test_an_empty_database_exports_only_the_column_names(db):
    assert export() == []
    assert client.get("/api/properties").json()["total"] == 0
