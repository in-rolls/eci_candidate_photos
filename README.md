# ECI Candidate Photos

[![ECI candidate photos DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24395870.svg)](https://doi.org/10.5281/zenodo.24395870)

A photo of every candidate in India's 2024 Lok Sabha election and in every state
assembly election from November 2023 to May 2026, with the candidate's name,
party, votes and finishing place. The photos are the ones candidates submitted
with their nomination papers, as published by the Election Commission of India
(ECI).

The top three in Wayanad, Kerala, in the 2024 Lok Sabha election:

| <img src="photos/2024_lok_sabha/RAHUL-2024-3313.jpg" height="150" alt="Rahul Gandhi"> | <img src="photos/2024_lok_sabha/ANNIE-2024-20240403055711.jpg" height="150" alt="Annie Raja"> | <img src="photos/2024_lok_sabha/KSURE-2024-3939.jpg" height="150" alt="K Surendran"> |
|---|---|---|
| Rahul Gandhi | Annie Raja | K Surendran |
| INC | CPI | BJP |
| 647,445 votes | 283,023 votes | 141,045 votes |

## Get the data

| What | Where | Size |
|---|---|---|
| Table of candidates | [`data/eci_results_join.csv`](data/eci_results_join.csv) | 39,789 rows, one per candidate per seat |
| Photos | [`photos/<election>/`](photos/) | 39,786 JPEGs, 2.0 GB |
| One zip of photos per election | [Zenodo](https://doi.org/10.5281/zenodo.24395870) | same photos |

The Zenodo link always opens the latest version. To cite the version described
here, v2026.12, use
[doi:10.5281/zenodo.25818543](https://doi.org/10.5281/zenodo.25818543).

The table is enough to pick the photos you want, without cloning the repository:

```python
from urllib.parse import quote
from urllib.request import urlretrieve

import pandas as pd

repo = "https://raw.githubusercontent.com/in-rolls/eci_candidate_photos/main/"
candidates = pd.read_csv(repo + "data/eci_results_join.csv", low_memory=False)

delhi = candidates[candidates["election"] == "2025_02_delhi"]
winners = delhi[delhi["Position"] == 1]
for path in winners["photo_path"].head(5):
    urlretrieve(repo + quote(path), path.split("/")[-1])
```

## Columns to use

| Column | Meaning |
|---|---|
| `photo_path` | the photo's place in this repository |
| `election` | the election, as named in the table below |
| `State_Name`, `Constituency_No` | the seat |
| `eci_results_candidate`, `eci_results_party` | name in English and party abbreviation |
| `eci_results_votes` | final votes; blank for the 11 candidates elected unopposed |
| `Position` | finishing place; 1 is the winner |
| `Year`, `month`, `Poll_No` | with the seat and `Position`, the key to [eci_results](https://github.com/in-rolls/eci_results) |

`candidate`, `party` and `votes` repeat what the source page showed. Names there
are sometimes in Hindi, and `votes` is blank for 3,654 candidates from November
2023. The remaining columns record how each photo was matched.

One winner, Mukeshkumar Dalal of Surat in 2024, was elected unopposed and is
missing from eci_results, so his `State_Name` through `Position` are blank. Three
people who ran in two seats have one photo file listed on both rows.

## What is covered

Every candidate in these elections has a photo.

| `election` | Election | Candidates |
|---|---|---:|
| `2023_12_assemblies` | Chhattisgarh, Madhya Pradesh, Mizoram, Rajasthan, Telangana, November 2023 (counted in December) | 8,042 |
| `2024_01_karanpur` | Karanpur, Rajasthan, postponed to January 2024 | 12 |
| `2024_lok_sabha` | Lok Sabha, April to June 2024 | 8,360 |
| `2024_06_andhra_odisha` | Andhra Pradesh, Odisha, June 2024 | 3,672 |
| `2024_06_arunachal_sikkim` | Arunachal Pradesh, Sikkim, June 2024 | 289 |
| `2024_10_haryana_jk` | Haryana, Jammu and Kashmir, October 2024 | 1,904 |
| `2024_11_maharashtra_jharkhand` | Maharashtra, Jharkhand, November 2024 | 5,347 |
| `2025_02_delhi` | Delhi, February 2025 | 699 |
| `2025_11_bihar` | Bihar, November 2025 | 2,616 |
| `2026_05_assemblies` | Assam, Kerala, Puducherry, Tamil Nadu, West Bengal, May 2026 | 8,848 |

[`data/coverage.csv`](data/coverage.csv) has the counts by state.

## Add more fields from eci_results

[eci_results](https://github.com/in-rolls/eci_results) has further fields for each
candidate. Merge on the six key columns, and separate the Lok Sabha from the
assemblies first: four states voted for both in June 2024, and 396 keys occur in
both.

```python
# The eci_results commit the photos were matched against
url = (
    "https://raw.githubusercontent.com/in-rolls/eci_results/"
    "d1f308ad443b079d1d636ba9b85da5774ffe0954/data/release/"
)
key = ["State_Name", "Year", "month", "Poll_No", "Constituency_No", "Position"]
photos = candidates.dropna(subset=key)
national = photos["election"] == "2024_lok_sabha"


def attach(file, selected):
    results = pd.read_csv(url + file, low_memory=False)
    return results.merge(
        selected[key + ["photo_path"]], on=key, how="left", validate="one_to_one"
    )


lok_sabha = attach("GE_2024.csv.gz", photos[national])
assemblies = attach("AE_2023_2026.csv.gz", photos[~national])
```

Use this pinned version: later ones date Karanpur's poll to December 2023, and its
12 candidates no longer match. Rows for NOTA ("none of the above") have no photo.

## How it was made

All but seven photos come from ECI's servers (the rest from the Internet Archive's
copies) and are stored exactly as received. Archived
results pages link each photo to a candidate. For 306 November 2023 seats with no
archived page, ECI's affidavit portal does. A separate check rereads every saved
page and confirms the name, photo and, where shown, votes.
[How the photos were collected and matched](docs/methods.md) has the details, and
[`data/manifest.csv`](data/manifest.csv) has each photo's URL, retrieval time,
SHA-256 and dimensions.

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
