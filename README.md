# ECI Candidate Photos

[![ECI candidate photos DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24395870.svg)](https://doi.org/10.5281/zenodo.24395870)

Photographs of 39,788 candidates in India's 2024 Lok Sabha election and in every
state assembly election from November 2023 to May 2026, as the Election
Commission of India (ECI) showed them on its results website or, for 306
November 2023 seats whose results pages were not archived, on its affidavit
portal. Each photo is
matched to the candidate's row in
[in-rolls/eci_results](https://github.com/in-rolls/eci_results). Candidates
submit the photograph with their nomination papers, and since 2015 ECI has
printed it next to their name on the ballot.

- [`photos/<election>/`](photos/): one JPEG per candidate, under ECI's file
  name, byte for byte as ECI served it. The photos take 2.0 GB; the median is
  27 KB and 358 by 451 pixels.
- [`data/eci_results_join.csv`](data/eci_results_join.csv): one row per
  candidate, with the candidate's key in eci_results and the photo's path.
- [`data/coverage.csv`](data/coverage.csv): seats and candidates, with and
  without a photo, by election and state.
- [`data/manifest.csv`](data/manifest.csv): each photo's URL, source, retrieval
  time, SHA-256, size in bytes and pixel dimensions.

A fixed copy is on Zenodo,
[doi:10.5281/zenodo.24395870](https://doi.org/10.5281/zenodo.24395870), with
the photos in one zip per election. That DOI always resolves to the latest
version. Version v2026.12, with a photo for every candidate, is
[doi:10.5281/zenodo.25818543](https://doi.org/10.5281/zenodo.25818543).
Version v2026.11 (commit 3f9ddb2),
[doi:10.5281/zenodo.24395871](https://doi.org/10.5281/zenodo.24395871), lacks
the 3,654 November 2023 photos from the affidavit portal and Karanpur's 12.

## Coverage

| Election | States | Candidates with a photo |
|---|---|---|
| Lok Sabha, 2024 | all | 8,359 of 8,359 |
| Assemblies, Nov 2023 | Chhattisgarh, Madhya Pradesh, Mizoram, Rajasthan, Telangana | 8,042 of 8,042 |
| Karanpur adjourned poll, Jan 2024 | Rajasthan | 12 of 12 |
| Assemblies, Jun 2024 | Andhra Pradesh, Arunachal Pradesh, Odisha, Sikkim | 3,961 of 3,961 |
| Assemblies, Oct 2024 | Haryana, Jammu and Kashmir | 1,904 of 1,904 |
| Assemblies, Nov 2024 | Jharkhand, Maharashtra | 5,347 of 5,347 |
| Delhi, Feb 2025 | Delhi | 699 of 699 |
| Bihar, Nov 2025 | Bihar | 2,616 of 2,616 |
| Assemblies, May 2026 | Assam, Kerala, Puducherry, Tamil Nadu, West Bengal | 8,848 of 8,848 |

The Internet Archive saved only 372 of the 678 seat pages for November 2023,
and the seats it missed are spread unevenly: it has 202 of Madhya Pradesh's
230, 16 of Chhattisgarh's 90 and 2 of Mizoram's 40. The other 306 seats come
from ECI's affidavit portal; see below. `data/coverage.csv` counts them in
`seats_from_affidavit`. Karanpur's photos were on encore.eci.gov.in, which
stopped accepting connections in November 2026; ECI now serves the same files
under the same paths from suvidhaac.eci.gov.in, and they come from there.

## Use with eci_results

Six columns identify a candidate within one eci_results file: `State_Name`,
`Year`, `month`, `Poll_No`, `Constituency_No` and `Position`. The join file
carries all six. Select the election before merging: Andhra Pradesh, Arunachal
Pradesh, Odisha and Sikkim elected both their assemblies and their Lok Sabha
members in June 2024, and 396 keys occur in both contests. The name alone will
not do: 16 pairs of candidates in 15 Lok Sabha seats share a name.

```python
import pandas as pd

# The eci_results commit pinned in data/source.json
url = (
    "https://raw.githubusercontent.com/in-rolls/eci_results/"
    "d1f308ad443b079d1d636ba9b85da5774ffe0954/data/release/"
)
key = ["State_Name", "Year", "month", "Poll_No", "Constituency_No", "Position"]
photos = pd.read_csv("data/eci_results_join.csv", low_memory=False)
photos = photos.dropna(subset=key)
national = photos.election == "2024_lok_sabha"


def attach(file, selected):
    results = pd.read_csv(url + file, low_memory=False)
    return results.merge(
        selected[key + ["photo_path"]], on=key, how="left", validate="one_to_one"
    )


lok_sabha = attach("GE_2024.csv.gz", photos[national])
assemblies = attach("AE_2023_2026.csv.gz", photos[~national])

same_name = lok_sabha.Candidate == "CHANDESHWAR PRASAD"
lok_sabha[same_name][["Party", "Votes", "photo_path"]]
# JD(U)  300444  photos/2024_lok_sabha/CHAND-2024-11849.jpg
# IND      5378  photos/2024_lok_sabha/CHAND-2024-12793.jpg
```

NOTA rows get no photo. The current eci_results file dates Karanpur's poll to
December 2023, so its 12 candidates match only the pinned file. The join file
also lists Mukeshkumar Dalal, elected unopposed in Surat in 2024; eci_results
leaves that seat out, so his key columns are empty.

## How the photos were collected

ECI takes an election's results pages down some months after counting, so each
seat's candidate page comes from its latest snapshot in the Internet Archive's
Wayback Machine. Where no English snapshot exists, the Hindi one is used: 159
of the November 2023 pages are in Hindi, with names in Devanagari. A page gives
each candidate's name, party, votes and the URL of the photo. The pages for
each election are stored as one compressed archive under
[`data/raw/pages/`](data/raw/pages/), with each page's snapshot time and
SHA-256 in the CSV beside it.

The photos themselves are still on ECI's server, and 39,780 came from there,
including Karanpur's 12 from suvidhaac.eci.gov.in.
Seven that ECI refused at the moment of asking came from the Wayback Machine's
copy of the same URL. Requests go out one per second.

## Seats without an archived page: the affidavit portal

ECI's affidavit portal, [affidavit.eci.gov.in](https://affidavit.eci.gov.in),
lists every nomination filed for an election, seat by seat, with the
candidate's name, party, status (Accepted, Rejected or Withdrawn) and photo.
The photos are the files the results website linked to, under the same
`candprofile/` paths, now served from suvidhaac.eci.gov.in. For each of the
306 seats the list was read for election `22-AC-GENERAL-3-43`, filtered by
state and seat (`states=S12&constId=11`), and every page was saved. The pages
are in [`data/raw/affidavit/`](data/raw/affidavit/), one compressed archive
with each page's URL, fetch time and SHA-256 in the CSV beside it. Before they
were stored, each page's session token and each card's encrypted profile link
were replaced with `REMOVED`. Profile pages, which give addresses and
relatives' names, are not kept, and packing stops if a page mentions either.

The portal refused this connection (HTTP 403) after about 250 to 300 requests
in a few minutes, whatever the pace. The pages were therefore fetched from
India on 15 and 16 December 2026 in batches of at most 150 requests, at least
an hour apart, at one request every 5 seconds. `make affidavit` fetches the
same pages through `common.get`, stops after 150 requests and resumes where it
stopped on the next run.

The portal shows a nomination, not a contestant. A candidate who filed several
sets of papers appears once per set, usually with one photo, and an accepted
nomination stays "Accepted" after it is withdrawn. Of 5,814 accepted cards,
3,664 have distinct photos. The portal's own count of contesting candidates,
on each seat's page, equals the seat's eci_results candidates in all 306
seats, 3,654 in all; the 10 accepted nominations left over, all in Telangana's
Bhadrachalam, are written to `data/build/`.

## How candidates are matched

A seat's page candidates are paired with its eci_results candidates by
minimizing, over all pairings, the sum of two costs: the gap between the two
vote counts as a share of the larger, and one minus the similarity of the two
names (letters only, Devanagari first transliterated to Latin). Where the page
shows ECI's final count, the votes decide and names only break ties. Where the
archived page caught the count before it ended, as for four seats in Bihar and
Madhya Pradesh, the names decide. `join_basis` is `votes` when the count is
equal and unique in the seat on both sides, which covers 35,362 candidates, and
`votes and name` for the other 772. The build stops if any candidate on either
side is left unmatched.

Votes alone can mislead. In Tirupati in 2024 the archived page gave RAVILLA
MANJULA 105 votes and the final report gave 105 to L N Lakshmi. Names alone can
too: B. SATHISH KUMAR and SATHISH.B ran in one Tamil Nadu seat in 2026 with 19
votes each. ECI's file names often abbreviate or misspell the candidate's name,
so they play no part in the match.

The affidavit portal gives no votes, so in the 306 seats it fills the pairing
is by name and party: one minus the name similarity, plus half for a party
that disagrees. A page's party names are mapped to eci_results' short forms
("Bharatiya Janata Party" to BJP) from the November 2023 rows already joined on
votes; an independent on one side only always disagrees. `join_basis` is
`name and party (affidavit)` for these 3,654 candidates, and every eci_results
candidate in the 306 seats is matched. Every pair's names agree once
punctuation and case are set aside. Party separates three pairs of namesakes in
Madhya Pradesh, each a party candidate and an independent: Neeraj Sharma in
Surkhi, Prahlad Lodhi in Pawai and Mahesh Parmar in Tarana. It also separates
Harisingh Rawat (BJP) and Hari Singh Rawat (independent) in Bhim, Rajasthan.
In Nokha, Rajasthan, two independents are both named Kanhaiyalal; their ages on the
portal's profile pages, 43 and 31, match eci_results' and decide the pair
([`data/raw/affidavit/2023_12_assemblies_ages.csv`](data/raw/affidavit/2023_12_assemblies_ages.csv)).

## Audit

`make audit` checks the join by a second route that shares no code with it. It
reads the saved pages again with a different HTML parser and eci_results with
Python's csv module. Every candidate box on a page must appear exactly once in
the join, with the same photo, name and votes. Its key must exist once in
eci_results, in the state, seat and month the page is from, with the same name
and final votes, and the candidate a page marks as the winner must be
Position 1. All 36,135 rows joined from results pages pass; Surat, which has no
eci_results row, is checked against its page only. The audit caught
two errors in an earlier version of the match, both since fixed: tied
candidates on Hindi pages paired at random, and the two Sathish namesakes
crossed.

For the 3,654 rows from the affidavit portal, which have no votes, the audit
reads the saved portal pages again with lxml and requires that each photo sit
on its page with the same name and with the row's party on one of that photo's
cards; that the key pass the same checks; that an independent join to an
independent and the two Kanhaiyalals' ages agree, which catch a swap of
namesakes; and that in
every seat the number of distinct photos equal both the seat's eci_results
candidates and the portal's count of contesting candidates. All 3,654 pass,
and none is joined to a name other than the closest in its seat.

The audit also lists 63 pairs whose eci_results name is not the closest name in
the seat (`data/build/audit_names.csv`). Each was read: 59 are one person
spelled two ways on a unique vote count ("K.A. PAUL" and "ANAND KILARI", or a
name with "S/o" and the father's name added), and four sit beside a namesake
whose count matched exactly.

Seven people ran in two seats and have one photo for both: for two, ECI serves
one file to both seats' pages; for five, it serves the same image under two
file names. Vijay Singh Yadav ran in Madhya Pradesh's seats 220 and 222 in
2023; one seat is joined from a results page and the other from the affidavit
portal, and the two URLs name the same file, which is stored once. Including
Surat, 39,789 entries share 39,786 files.

## Rebuild

```sh
make sync
make pages ELECTION=2024_lok_sabha    # archived pages, about 10 minutes
make photos ELECTION=2024_lok_sabha   # parse, join, then photos; about 2.5 hours
make audit
```

The November 2023 portal pages are committed; to fetch them again, from a
connection the portal accepts:

```sh
make affidavit ELECTION=2023_12_assemblies DIR=portal_pages  # resumable
```

Elections are named in [`data/source.json`](data/source.json), with the pinned
eci_results file each one is matched against. `make photos` runs the parse and
the join first and fetches nothing unless every candidate is matched. It can be
stopped and rerun; photos already in the manifest are skipped.

## License

The code is under the MIT license. The photographs were published by ECI, and
this repository claims no rights in them.
