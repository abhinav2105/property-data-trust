import pytest

from app.csv_file import FileRejected, read_csv

HEADER = "address,city,state,zip,beds,baths,sqft,list_price,source\n"
ROW = "1 Oak St,Dallas,TX,75236,3,2,1500,150000,LEGACY\n"


def test_reads_rows_without_changing_values():
    assert read_csv((HEADER + ROW).encode())[0]["source"] == "LEGACY"


def test_accepts_an_excel_file_with_a_hidden_marker_and_mixed_case_headers():
    assert read_csv(b"\xef\xbb\xbf" + (HEADER.upper() + ROW).encode())[0]["city"] == "Dallas"


@pytest.mark.parametrize(
    "content, message",
    [
        (b"", "empty"),
        (b"PK\x03\x04\x00\x00", "doesn't look like a CSV"),
        (HEADER.encode(), "no rows"),
        (b"address,city\n1 Oak St,Dallas\n", "Missing required columns: state, zip"),
        ((HEADER.strip() + ",city\n" + ROW).encode(), "more than once: city"),
        ((HEADER + '"1 Oak St,Dallas\n').encode(), "isn't a valid CSV"),
    ],
)
def test_unusable_files_are_rejected_with_a_reason(content, message):
    with pytest.raises(FileRejected, match=message):
        read_csv(content)


def test_a_row_with_the_wrong_number_of_columns_is_kept_for_the_record():
    rows = read_csv((HEADER + ROW + "1 Oak St,Dallas\n").encode())
    assert "_cells" not in rows[0]
    assert rows[1]["_cells"] == ["1 Oak St", "Dallas"]


@pytest.mark.parametrize(
    "content",
    [
        (HEADER + ROW).replace("list_price", "List Price").encode(),
        (HEADER + ROW).replace(",", ";").encode(),
        (HEADER + ROW).replace(",", "\t").encode("utf-16"),
        (HEADER + ROW).replace("\n", "\r\n").encode(),
        (HEADER + ROW.replace("Oak", "Peña")).encode("latin-1"),
    ],
    ids=["friendly names", "semicolons", "Excel Unicode text", "Windows lines", "older Excel"],
)
def test_other_ways_excel_saves_a_table(content):
    row = read_csv(content)[0]
    assert (row["list_price"], row["source"]) == ("150000", "LEGACY")


def test_a_very_long_file_is_refused_with_advice():
    with pytest.raises(FileRejected, match="5,001 rows. Split it"):
        read_csv((HEADER + ROW * 5001).encode())
