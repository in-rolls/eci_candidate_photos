"""Check data/eci_results_join.csv by a second route that shares no code with
parse.py or join.py.

1. Pages. Each saved page is read again with lxml (parse.py uses
   BeautifulSoup). Every candidate box must be joined exactly once, with the
   same photo URL, name and votes.
2. eci_results. The pinned file is read again with the csv module, and every
   joined row's six-column key must exist, appear once, and give the same
   name and final votes, in the state, seat and month the page is from.
3. Winners. The candidate a page marks "won" must be Position 1 in
   eci_results.
4. Names. For each joined page candidate, every eci_results candidate in the
   seat is scored with difflib (join.py uses rapidfuzz) on letters, Hindi
   names first transliterated to Latin. A pair is flagged when the joined
   candidate is not the closest name in the seat. Flagged pairs are written
   to data/build/audit_names.csv for reading; they are not failures, because
   ECI spells the same person differently on its results website and in its
   report ("K.A. PAUL" and "ANAND KILARI").

5. Affidavit rows (`join_basis` "name and party (affidavit)"), which have no
   results page and no votes, so checks 1 and 3 cannot apply. Instead the
   affidavit archive is read with lxml and tarfile (affidavit.py uses
   BeautifulSoup): each row's photo URL must sit in a card on its saved
   page with the same name, and with the row's party on one of that
   photo's cards in the seat; an independent must join to an independent,
   which separates namesakes, and ages must agree where recorded; the
   six-column key must pass check 2; and in every seat the number of
   distinct photos joined must equal both the seat's eci_results candidates
   and the portal's own "Contesting" count.

Checks 1, 2, 3 and 5 stop the run if any row fails.

    python -m eci_candidate_photos.audit
"""

import csv
import gzip
import re
import tarfile
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
from indic_transliteration import sanscript
from lxml import html as lxml_html

from eci_candidate_photos.common import BUILD, check, election, read_pages, source
from eci_candidate_photos.join import JOIN

KEY = ["State_Name", "Year", "month", "Poll_No", "Constituency_No", "Position"]


def page_boxes(text):
    """{photo URL: (name, votes, result)} for one page, via lxml."""
    tree = lxml_html.fromstring(text)
    boxes = {}
    for box in tree.xpath("//div[contains(@class, 'cand-box')]"):
        src = box.xpath(".//figure//img/@src")[0]
        if src.endswith("nota.jpg"):
            continue
        if src in boxes:
            raise ValueError("duplicate photo URL on a single page")
        divs = [
            " ".join(d.text_content().split())
            for d in box.xpath(".//div[contains(@class, 'status')]/div")
        ]
        votes = next((int(t.split()[0]) for t in divs if t[:1].isdigit()), None)
        result = next(
            (
                t.lower()
                for t in divs
                if t.lower() in ("won", "lost", "leading", "trailing", "विजयी", "हारा")
            ),
            None,
        )
        name = " ".join("".join(box.xpath(".//h5//text()")).split())
        boxes[src] = (name, votes, result in ("won", "विजयी"))
    return boxes


def affidavit_cards(item):
    """({file: [(photo URL, name, party)]}, {(state code, number):
    contesting count}) from the pinned affidavit archive, via lxml."""
    cards, contesting = {}, {}
    with tarfile.open(check(item["affidavit"]["archive"])) as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            file = member.name.rsplit("/", 1)[1]
            tree = lxml_html.fromstring(tar.extractfile(member).read())
            rows = []
            for tr in tree.xpath("//tr[.//a[contains(@href, 'show-profile')]]"):
                src = (tr.xpath(".//img/@src") or [None])[0]
                name = " ".join("".join(tr.xpath(".//h4//text()")).split())
                party = None
                for p in tr.xpath(".//div[contains(@class, 'details-name')]//p"):
                    text = " ".join(p.text_content().split())
                    if text.startswith("Party"):
                        party = text.split(":", 1)[1].strip()
                rows.append((src, name, party))
            cards[file] = rows
            for button in tree.xpath("//button[@name='submitName']"):
                if "".join(button.xpath(".//h4//text()")).strip() == "Contesting":
                    seat = (file[:3], int(file[4:7]))
                    contesting[seat] = int("".join(button.xpath(".//span//text()")))
    return cards, contesting


def portal_ages(name):
    """{photo URL: age} for the namesakes that party cannot separate."""
    path = Path(f"data/raw/affidavit/{name}_ages.csv")
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as file:
        return {row["photo_url"]: float(row["age"]) for row in csv.DictReader(file)}


def letters(text):
    """Lowercase Latin letters and spaces; Devanagari transliterated first."""
    text = str(text)
    if re.search("[ऀ-ॿ]", text):
        text = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.IAST)
        text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z ]", " ", text.lower()).split()
    return " ".join(sorted(words))


def closeness(a, b):
    return SequenceMatcher(None, letters(a), letters(b)).ratio()


def eci_rows(item):
    """{key tuple: row dict} from the pinned eci_results file, via csv."""
    rows = {}
    with gzip.open(check(item["eci_results"]), "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = tuple(
                str(int(float(row[k]))) if k != "State_Name" else row[k] for k in KEY
            )
            if key in rows:
                raise ValueError(f"duplicate eci_results key: {key}")
            rows[key] = row
    return rows


def page_seat(page, states):
    """The file names encode the ECI state code and constituency number."""
    code = page.removeprefix("candidateswise-").removesuffix(".htm")
    if page.endswith(".html"):  # affidavit pages: S12_011_p01.html
        code = page[:3] + page[4:7]
    state = states[code[:3]].removeprefix("NCT OF ").replace(" and ", " & ")
    return state.replace(" ", "_"), int(code[3:])


def check_result(r, eci, selection, states, seen):
    """(key, eci_results row or None, [failed checks]) for one joined row."""
    failed = []
    key = tuple(str(getattr(r, k)) for k in KEY)
    if (
        page_seat(r.page, states) != (r.State_Name, r.Constituency_No)
        or r.Year != selection["Year"]
        or r.month != selection["month"]
        or r.Poll_No != 0
    ):
        failed.append("contest differs")
    if key in seen:
        failed.append("key appears twice")
    seen.add(key)
    row = eci.get(key)
    if (
        row is None
        or row["Party"] == "NOTA"
        or row["Candidate"] != r.eci_results_candidate
    ):
        return key, None, failed + ["eci_results row differs"]
    final = float(row["Votes"]) if row["Votes"] else None
    copied = None if pd.isna(r.eci_results_votes) else r.eci_results_votes
    if final != copied:
        failed.append("eci_results votes differ")
    return key, row, failed


def main():
    join = pd.read_csv(JOIN, low_memory=False, dtype=dict.fromkeys(KEY[1:], "Int64"))
    if set(join["election"]) != set(source()["elections"]):
        raise ValueError("join and source list different elections")
    with open("data/state_codes.csv", encoding="utf-8") as file:
        states = {row["code"]: row["state"] for row in csv.DictReader(file)}
    failures, flagged = [], []
    for name, rows in join.groupby("election"):
        item = election(name)
        pages = read_pages(name)
        eci = eci_rows(item)
        boxes = {page: page_boxes(text) for page, text in pages.items()}
        from_portal = rows["join_basis"] == "name and party (affidavit)"
        affidavit_rows, page_rows = rows[from_portal], rows[~from_portal]
        expected = Counter((p, url) for p in boxes for url in boxes[p])
        if Counter(zip(page_rows["page"], page_rows["photo_url"])) != expected:
            failures.append((name, "page candidates missing or repeated", ""))
        selection = item["eci_results"]["select"]
        exempt = {
            (entry["page"], entry["candidate"])
            for entry in item.get("not_in_eci_results", [])
        }
        by_seat = defaultdict(list)
        for key, row in eci.items():
            by_seat[key[:5]].append(row)
        seen = set()
        for r in page_rows.itertuples():
            box = boxes.get(r.page, {}).get(r.photo_url)
            votes = None if pd.isna(r.votes) else r.votes
            # Whitespace inside a name ("YENUMULA  KESAVA REDDY") is not compared.
            same_name = box and box[0] == " ".join(str(r.candidate).split())
            if not same_name or box[1] != votes:
                failures.append((name, "page box differs", f"{r.page} {r.candidate}"))
            fields = [getattr(r, k) for k in KEY]
            if any(pd.isna(fields)):
                if (
                    not all(pd.isna(fields))
                    or r.join_basis != "not_in_eci_results"
                    or (r.page, r.candidate) not in exempt
                ):
                    failures.append((name, "missing key", r.page))
                continue
            key, row, failed = check_result(r, eci, selection, states, seen)
            failures += [(name, check_name, str(key)) for check_name in failed]
            if row is None:
                continue
            if box and box[2] and key[5] != "1":
                failures.append((name, "page winner not Position 1", str(key)))
            seat = [c for c in by_seat[key[:5]] if c["Party"] != "NOTA"]
            scores = {
                c["Candidate"]: closeness(r.candidate, c["Candidate"]) for c in seat
            }
            best = max(scores, key=scores.get)
            if (
                best != r.eci_results_candidate
                and scores[best] > scores[r.eci_results_candidate]
            ):
                flagged.append(
                    {
                        "election": name,
                        "page": r.page,
                        "language": r.language,
                        "candidate": r.candidate,
                        "votes": r.votes,
                        "joined_to": r.eci_results_candidate,
                        "joined_votes": r.eci_results_votes,
                        "joined_closeness": round(scores[r.eci_results_candidate], 2),
                        "closest_name": best,
                        "closest_closeness": round(scores[best], 2),
                        "join_basis": r.join_basis,
                    }
                )
        if len(affidavit_rows):
            cards, contesting = affidavit_cards(item)
            ages = portal_ages(name)
            seat_cards = defaultdict(list)
            for file, rows_ in cards.items():
                seat_cards[(file[:3], int(file[4:7]))] += rows_
            for r in affidavit_rows.itertuples():
                seat = (r.page[:3], int(r.page[4:7]))
                on_page = [c for c in cards.get(r.page, []) if c[0] == r.photo_url]
                if not on_page or on_page[0][1] != " ".join(str(r.candidate).split()):
                    failures.append(
                        (name, "affidavit card differs", f"{r.page} {r.candidate}")
                    )
                if r.party not in {
                    c[2] for c in seat_cards[seat] if c[0] == r.photo_url
                }:
                    failures.append(
                        (name, "affidavit party differs", f"{r.page} {r.candidate}")
                    )
                if any(pd.isna([getattr(r, k) for k in KEY])):
                    failures.append((name, "missing key", r.page))
                    continue
                key, row, failed = check_result(r, eci, selection, states, seen)
                failures += [(name, check_name, str(key)) for check_name in failed]
                if row is None:
                    continue
                if (r.party == "Independent") != (row["Party"] == "IND"):
                    failures.append((name, "independent status differs", str(key)))
                if r.photo_url in ages and float(row["Age"]) != ages[r.photo_url]:
                    failures.append((name, "age differs", str(key)))
                seat_rows = [c for c in by_seat[key[:5]] if c["Party"] != "NOTA"]
                scores = {
                    c["Candidate"]: closeness(r.candidate, c["Candidate"])
                    for c in seat_rows
                }
                best = max(scores, key=scores.get)
                if scores[best] > scores[r.eci_results_candidate]:
                    flagged.append(
                        {
                            "election": name,
                            "page": r.page,
                            "language": r.language,
                            "candidate": r.candidate,
                            "votes": None,
                            "joined_to": r.eci_results_candidate,
                            "joined_votes": r.eci_results_votes,
                            "joined_closeness": round(
                                scores[r.eci_results_candidate], 2
                            ),
                            "closest_name": best,
                            "closest_closeness": round(scores[best], 2),
                            "join_basis": r.join_basis,
                        }
                    )
            photos = (
                affidavit_rows.assign(
                    seat=[(p[:3], int(p[4:7])) for p in affidavit_rows["page"]]
                )
                .groupby("seat")["photo_url"]
                .nunique()
            )
            when = (str(selection["Year"]), str(selection["month"]))
            in_seat = defaultdict(int)
            for key, row in eci.items():
                if key[1:3] == when and key[3] == "0" and row["Party"] != "NOTA":
                    in_seat[(row["State_Name"], int(key[4]))] += 1
            for seat, n in photos.items():
                in_results = in_seat[
                    page_seat(f"{seat[0]}_{seat[1]:03d}_.html", states)
                ]
                if not n == in_results == contesting.get(seat):
                    failures.append(
                        (
                            name,
                            "affidavit seat count differs",
                            f"{seat}: {n} photos, {in_results} in eci_results, "
                            f"{contesting.get(seat)} contesting",
                        )
                    )
            print(
                f"{name}: {len(affidavit_rows)} affidavit rows "
                f"in {len(photos)} seats checked"
            )
        n_flag = sum(f["election"] == name for f in flagged)
        print(
            f"{name}: {len(rows)} rows checked, {n_flag} not joined to the closest name"
        )
    BUILD.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(flagged).to_csv(BUILD / "audit_names.csv", index=False)
    if failures:
        pd.DataFrame(failures, columns=["election", "check", "detail"]).to_csv(
            BUILD / "audit_failures.csv", index=False
        )
        raise SystemExit(f"{len(failures)} failures: {BUILD}/audit_failures.csv")
    print(
        "pages, eci_results and winners agree on every row; "
        f"names: {BUILD}/audit_names.csv"
    )


if __name__ == "__main__":
    main()
