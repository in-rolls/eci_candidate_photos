"""Candidates for seats with no archived results page, from ECI's affidavit
portal (affidavit.eci.gov.in).

The Wayback Machine saved 372 of the 678 November 2023 seat pages. The other
306 seats are filled from the portal's candidate list, which shows every
nomination with its name, party, status (Accepted, Rejected, Withdrawn),
state, constituency and photo. The photos are the same files the results
website linked to: the portal serves them from suvidhaac.eci.gov.in under the
same candprofile/<election>/<year>/AC/<state>/ names (Karanpur's 12 match
exactly).

The list is filtered by state and constituency (`states=S12&constId=11`) and
paged; each page is saved. The pages are stored as one archive,
data/raw/affidavit/<election>.tar.gz, with a CSV beside it giving each page's
URL, fetch time and SHA-256. Before packing, the session token
(`csrf-token`, `_token`) and the encrypted `show-profile/...` link of each
card are replaced with REMOVED: they identify a browser session, not a
candidate. Profile pages, which carry addresses and relatives' names, are not
kept, and packing stops if any page mentions either.

    python -m eci_candidate_photos.affidavit fetch 2023_12_assemblies DIR
    python -m eci_candidate_photos.affidavit pack 2023_12_assemblies DIR

`fetch` asks for one page per request through common.get. The portal refused
this connection (HTTP 403) after about 250 to 300 requests in a few minutes,
whatever the pace, so `--max-requests` stops a run early and a later run
resumes; the committed capture was made in batches of at most 150 requests at
least an hour apart, at one request every 5 seconds, on 15 and 16 December
2026. A 403 stops the run.
"""

import argparse
import gzip
import hashlib
import io
import re
import tarfile
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from bs4 import BeautifulSoup

from eci_candidate_photos.common import (
    RAW_PAGES,
    check,
    election,
    get,
    now,
    read_pages,
)

PORTAL = "https://affidavit.eci.gov.in"
RAW = Path("data/raw/affidavit")
STATE_CODES = Path("data/state_codes.csv")
# Saved page names: S12_011_p01.html is state S12, constituency 11, page 1.
NAME = re.compile(r"^([SU]\d{2})_(\d{3})_p(\d{2})\.html$")
SEAT_PAGE = re.compile(r"candidateswise-([SU]\d{2})(\d+)\.htm$")
TOKENS = [
    (re.compile(r'(name="csrf-token" content=")[^"]*'), r"\1REMOVED"),
    (re.compile(r'(name="_token" value=")[^"]*'), r"\1REMOVED"),
    (re.compile(r'(var csrf\s*=\s*\[")[^"]*'), r"\1REMOVED"),
    (re.compile(r"(/show-profile/)[^\"'\s<>]+"), r"\1REMOVED"),
]
PERSONAL = re.compile(r"Address|Father|Husband", re.IGNORECASE)
FIELDS = {"Party": "party", "Status": "status", "State": "state"}


def archive(name):
    return RAW / f"{name}.tar.gz"


def log_path(name):
    return RAW / f"{name}.csv"


def list_url(code, state, number, page):
    query = {
        "electionType": code,
        "election": code,
        "states": state,
        "constId": number,
        "submitName": "",
        "page": page,
    }
    return f"{PORTAL}/CandidateCustomFilter?{urlencode(query)}"


def gap_seats(name):
    """[(state code, constituency number)] for the election's seats in
    eci_results that have no archived results page."""
    item = election(name)
    results = pd.read_csv(check(item["eci_results"]), low_memory=False)
    for col, value in item["eci_results"]["select"].items():
        results = results[
            results[col].isin(value if isinstance(value, list) else [value])
        ]
    results = results[results["Poll_No"] == 0]
    codes = pd.read_csv(STATE_CODES)
    code = dict(zip(codes["state"].str.replace(" ", "_"), codes["code"]))
    seats = {
        (code[s], int(c))
        for s, c in zip(results["State_Name"], results["Constituency_No"])
    }
    paged = set()
    if (RAW_PAGES / f"{name}.tar.gz").exists():
        for page in read_pages(name):
            m = SEAT_PAGE.search(page)
            paged.add((m[1], int(m[2])))
    return sorted(seats - paged)


def strip(html):
    for pattern, replacement in TOKENS:
        html = pattern.sub(replacement, html)
    return html


def cards(html):
    """[{order_on_page, candidate, party, status, state, constituency,
    photo_url}] for one saved list page."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        if not tr.find("a", href=re.compile("show-profile")):
            continue
        h4, img = tr.find("h4"), tr.find("img")
        row = {
            "order_on_page": len(rows) + 1,
            "candidate": " ".join(h4.get_text().split()) if h4 else None,
            "photo_url": img.get("src") if img else None,
        }
        for p in tr.select("div.details-name p"):
            label, _, value = " ".join(p.get_text().split()).partition(":")
            label, value = label.strip(), value.strip()
            if label in FIELDS:
                row.setdefault(FIELDS[label], value)
            elif label == "Constituency":
                row.setdefault("constituency", value)
        rows.append(row)
    return rows


def counts(html):
    """The portal's own counts for the filtered seat, from its status buttons:
    {"All": 22, "Accepted": 22, "Rejected": 0, "Withdrawn": 0,
    "Contesting": 15}. Contesting is the number on the ballot, which
    eci_results also counts; a card's status does not say whether an accepted
    nomination was later withdrawn."""
    soup = BeautifulSoup(html, "html.parser")
    out = {}
    for button in soup.find_all("button", attrs={"name": "submitName"}):
        label, number = button.find("h4"), button.find("span")
        if label and number and number.get_text(strip=True).isdigit():
            out[label.get_text(strip=True)] = int(number.get_text(strip=True))
    return out


def total(html):
    """The portal's count of all nominations for the filtered seat."""
    return counts(html).get("All")


def fetch(name, out, max_requests=None):
    """Save each gap seat's list pages to out/, skipping pages already saved."""
    code = election(name)["affidavit"]["election"]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sent = 0
    for state, number in gap_seats(name):
        page = 1
        while True:
            path = out / f"{state}_{number:03d}_p{page:02d}.html"
            if not path.exists():
                if max_requests is not None and sent >= max_requests:
                    print(f"stopped after {sent} requests; run again to resume")
                    return
                url = list_url(code, state, number, page)
                response = get(url)
                sent += 1
                if response.status_code != 200:
                    raise SystemExit(f"HTTP {response.status_code} for {url}; stopped")
                path.write_text(response.text, encoding="utf-8")
                with open(out / "fetch_log.csv", "a", encoding="utf-8") as f:
                    f.write(f"{path.name},{url},{now()}\n")
            html = path.read_text(encoding="utf-8")
            n, seen = total(html), len(cards(html))
            if not seen or n is None or page * 10 >= n:
                break
            page += 1


def pack(name, folder, log):
    """Write the archive and its CSV from saved pages in folder. log is a CSV
    of file, url, fetched_at_utc for those pages."""
    seats = set(gap_seats(name))
    log = pd.read_csv(log).set_index("file")
    buffer = io.BytesIO()
    rows = []
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(Path(folder).glob("*.html")):
            m = NAME.match(path.name)
            if not m or (m[1], int(m[2])) not in seats:
                continue
            html = strip(path.read_text(encoding="utf-8"))
            if PERSONAL.search(html):
                raise SystemExit(f"{path.name}: mentions an address or a relative")
            data = html.encode("utf-8")
            info = tarfile.TarInfo(f"{name}/{path.name}")
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            tar.addfile(info, io.BytesIO(data))
            rows.append(
                {
                    "file": path.name,
                    "state_code": m[1],
                    "constituency_no": int(m[2]),
                    "page": int(m[3]),
                    "url": log.loc[path.name, "url"],
                    "fetched_at_utc": log.loc[path.name, "fetched_at_utc"],
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    missing = seats - {(r["state_code"], r["constituency_no"]) for r in rows}
    if missing:
        raise SystemExit(
            f"{len(missing)} gap seats have no saved page: {sorted(missing)[:5]}"
        )
    RAW.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(archive(name), "wb", mtime=0) as out:
        out.write(buffer.getvalue())
    pd.DataFrame(rows).to_csv(log_path(name), index=False)
    print(f"{archive(name)}: {len(rows)} pages for {len(seats)} seats")


def read(name):
    """{file name: HTML} from the election's affidavit archive, checked
    against data/source.json."""
    path = check(election(name)["affidavit"]["archive"])
    with tarfile.open(path) as tar:
        return {
            Path(m.name).name: tar.extractfile(m).read().decode("utf-8")
            for m in tar.getmembers()
            if m.isfile()
        }


def table(name):
    """One row per card on the saved pages, with the seat from the file name.
    The portal's count of nominations for each seat must equal the cards
    saved for it."""
    frames = []
    for file, html in sorted(read(name).items()):
        m = NAME.match(file)
        rows, seat = cards(html), counts(html)
        frames.append(
            pd.DataFrame(rows).assign(
                page=file,
                state_code=m[1],
                constituency_no=int(m[2]),
                portal_total=seat.get("All"),
                portal_contesting=seat.get("Contesting"),
            )
        )
    out = pd.concat(frames, ignore_index=True)
    seats = out.groupby(["state_code", "constituency_no"]).agg(
        n=("page", "size"), portal=("portal_total", "first")
    )
    short = seats[seats["n"] != seats["portal"]]
    if len(short):
        raise SystemExit(f"cards differ from the portal's count: {short.head()}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="step", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("election")
    f.add_argument("folder")
    f.add_argument("--max-requests", type=int)
    p = sub.add_parser("pack")
    p.add_argument("election")
    p.add_argument("folder")
    p.add_argument(
        "--log", help="CSV of file, url, fetched_at_utc (default: folder/fetch_log.csv)"
    )
    a = parser.parse_args()
    if a.step == "fetch":
        fetch(a.election, a.folder, a.max_requests)
    else:
        pack(a.election, a.folder, a.log or Path(a.folder) / "fetch_log.csv")


if __name__ == "__main__":
    main()
