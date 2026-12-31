import csv
import gzip

import pandas as pd
import pytest

from eci_candidate_photos import audit


@pytest.fixture
def example(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "BUILD", tmp_path)
    monkeypatch.setattr(audit, "JOIN", tmp_path / "join.csv")
    results = tmp_path / "results.csv.gz"
    monkeypatch.setattr(audit, "check", lambda _: results)
    item = {
        "eci_results": {"select": {"Year": 2024, "month": 6}},
        "not_in_eci_results": [{"candidate": "B", "page": "candidateswise-S019.htm"}],
    }
    monkeypatch.setattr(audit, "election", lambda _: item)
    monkeypatch.setattr(audit, "source", lambda: {"elections": {"test": item}})
    monkeypatch.setattr(
        audit,
        "read_pages",
        lambda _: {"candidateswise-S018.htm": "a", "candidateswise-S019.htm": "b"},
    )
    boxes = {"a": {"a.jpg": ("A", 41, True)}, "b": {"b.jpg": ("B", None, True)}}
    monkeypatch.setattr(audit, "page_boxes", boxes.get)
    key = dict(zip(audit.KEY, ["Andhra_Pradesh", 2024, 6, 0, 8, 1]))
    official = dict(key, Candidate="A", Party="P", Votes="42.0")
    with gzip.open(results, "wt") as file:
        writer = csv.DictWriter(file, fieldnames=official)
        writer.writeheader()
        writer.writerow(official)
    joined = dict(
        key,
        candidate="A",
        votes=41,
        eci_results_candidate="A",
        eci_results_votes=42,
        page="candidateswise-S018.htm",
        photo_url="a.jpg",
        join_basis="votes and name",
    )
    extra = dict(
        candidate="B",
        page="candidateswise-S019.htm",
        photo_url="b.jpg",
        join_basis="not_in_eci_results",
    )
    return pd.DataFrame([joined, extra]).assign(election="test"), results


def test_page_votes_can_differ_from_final_votes(example):
    rows, _ = example
    rows.to_csv(audit.JOIN, index=False)
    audit.main()


@pytest.mark.parametrize(
    "index,field,value",
    [(0, "eci_results_votes", 41), (0, "Position", None), (1, "photo_url", "a.jpg")],
)
def test_reject_wrong_final_votes_or_unchecked_rows(example, index, field, value):
    rows, _ = example
    rows.loc[index, field] = value
    rows.to_csv(audit.JOIN, index=False)
    with pytest.raises(SystemExit, match="failures"):
        audit.main()


def test_reject_duplicate_source_key(example):
    rows, results = example
    with gzip.open(results, "rt") as file:
        line = file.readlines()[-1]
    with gzip.open(results, "at") as file:
        file.write(line)
    rows.to_csv(audit.JOIN, index=False)
    with pytest.raises(ValueError, match="duplicate"):
        audit.main()


@pytest.mark.parametrize("extra", [False, True])
def test_require_each_page_candidate_once(example, extra):
    rows, _ = example
    changed = pd.concat([rows, rows.iloc[1:]]) if extra else rows.iloc[:1]
    changed.to_csv(audit.JOIN, index=False)
    with pytest.raises(SystemExit, match="failures"):
        audit.main()


@pytest.mark.parametrize(
    "field,wrong", [("Constituency_No", 9), ("State_Name", "Assam"), ("Year", 2025)]
)
def test_identical_result_in_another_contest_fails(example, field, wrong):
    rows, results = example
    table = pd.read_csv(results)
    table[field] = wrong
    table.to_csv(results, index=False)
    rows.loc[0, field] = wrong
    rows.to_csv(audit.JOIN, index=False)
    with pytest.raises(SystemExit, match="failures"):
        audit.main()


@pytest.mark.parametrize("swapped", [False, True])
def test_reject_namesakes_swapped_across_party(example, monkeypatch, swapped):
    _, results = example
    page = "S01_008_p01.html"
    key = dict(State_Name="Andhra_Pradesh", Year=2024, month=6, Poll_No=0)
    official = [
        dict(key, Constituency_No=8, Position=1, Candidate="A", Party="P", Votes=42),
        dict(key, Constituency_No=8, Position=2, Candidate="A", Party="IND", Votes=7),
    ]
    pd.DataFrame(official).to_csv(results, index=False)
    cards = [("p.jpg", "A", "Party P"), ("i.jpg", "A", "Independent")]
    item = {
        "eci_results": {"select": {"Year": 2024, "month": 6}},
        "affidavit": {},
    }
    monkeypatch.setattr(audit, "election", lambda _: item)
    monkeypatch.setattr(audit, "read_pages", lambda _: {})
    monkeypatch.setattr(
        audit, "affidavit_cards", lambda _: ({page: cards}, {("S01", 8): 2})
    )
    rows = [
        dict(
            row,
            election="test",
            language="en",
            page=page,
            candidate=name,
            party=party,
            photo_url=url,
            votes=None,
            eci_results_candidate="A",
            eci_results_votes=row["Votes"],
            join_basis="name and party (affidavit)",
        )
        for row, (url, name, party) in zip(official, cards[::-1] if swapped else cards)
    ]
    pd.DataFrame(rows).to_csv(audit.JOIN, index=False)
    if swapped:
        with pytest.raises(SystemExit, match="failures"):
            audit.main()
    else:
        audit.main()
