import hashlib
import io
import tarfile

import pandas as pd

from eci_candidate_photos import audit
from eci_candidate_photos.affidavit import PERSONAL, cards, counts, strip
from eci_candidate_photos.join import match_affidavit

PROFILE = "https://affidavit.eci.gov.in/show-profile/"
PHOTO = "https://suvidhaac.eci.gov.in/uploads1/candprofile/E22/2023/AC/S12/{}.jpg"


def card(name, party, photo, status="Accepted"):
    """One candidate row as the portal's list prints it (trimmed)."""
    return f"""
    <tr>
      <td><div class="img-bx"><a href="{PROFILE}eyJpdiI6Ik1+/x=">
        <img src="{photo}"></a></div></td>
      <td><div class="details-name">
        <h4 class="bg-blu">{name}</h4>
        <p><strong>Party :</strong> {party}</p>
        <p><strong>Status :</strong> <strong><font>{status}</font></strong></p>
        <p><strong>State :</strong> Madhya Pradesh</p>
        <p><strong>Constituency :</strong> Kolaras</p>
      </div></td>
    </tr>"""


def page(*rows, contesting=2):
    buttons = "".join(
        f'<button type="submit" name="submitName" value="{v}">'
        f"<div><p><span>{n}</span></p>"
        f"<h4>{label}</h4></div></button>"
        for v, n, label in [("", len(rows), "All"), ("100", contesting, "Contesting")]
    )
    return (
        '<html><head><meta name="csrf-token" content="abc123"></head><body>'
        f'<input type="hidden" name="_token" value="abc123">{buttons}'
        f"<table><tbody>{''.join(rows)}</tbody></table>"
        '<script>var csrf  = ["abc123"]</script></body></html>'
    )


def test_cards_and_counts():
    html = page(
        card("PRAHLAD LODHI", "Bharatiya Janata Party", PHOTO.format("PRAHL-1")),
        card("PRAHLAD LODHI", "Independent", PHOTO.format("PRAHL-2")),
    )
    rows = cards(html)
    assert [(r["candidate"], r["party"], r["status"]) for r in rows] == [
        ("PRAHLAD LODHI", "Bharatiya Janata Party", "Accepted"),
        ("PRAHLAD LODHI", "Independent", "Accepted"),
    ]
    assert rows[0]["constituency"] == "Kolaras"
    assert counts(html) == {"All": 2, "Contesting": 2}


def test_strip_removes_session_tokens_and_profile_links():
    html = strip(page(card("A", "Independent", PHOTO.format("A-1"))))
    assert "abc123" not in html and "eyJ" not in html
    assert "show-profile/REMOVED" in html
    assert not PERSONAL.search(html)


def nominations(rows):
    seat = {"state_key": "MADHYAPRADESH", "constituency_no": 58}
    return pd.DataFrame(
        [
            {
                **seat,
                "candidate": n,
                "parties": p,
                "age": a,
                "photo_url": PHOTO.format(i),
            }
            for i, (n, p, a) in enumerate(rows)
        ]
    )


def results(rows):
    seat = {"state_key": "MADHYAPRADESH", "constituency_no": 58}
    return pd.DataFrame(
        [
            {
                **seat,
                "row": i,
                "eci_results_candidate": n,
                "eci_results_party": p,
                "Age": a,
            }
            for i, (n, p, a) in enumerate(rows)
        ]
    )


def pairs(cards_, results_, parties=None):
    out = match_affidavit(
        cards_, results_, parties or {"Bharatiya Janata Party": "BJP"}
    )
    return dict(zip(out["photo_url"], out["row"]))


def test_party_tells_namesakes_apart():
    # Madhya Pradesh 58, 2023: a BJP candidate and an independent, both PRAHLAD LODHI.
    got = pairs(
        nominations(
            [
                ("PRAHLAD LODHI", ("Independent",), None),
                ("PRAHLAD LODHI", ("Bharatiya Janata Party",), None),
            ]
        ),
        results([("Prahlad Lodhi", "BJP", 40), ("Prahlad Lodhi", "IND", 35)]),
    )
    assert got == {PHOTO.format(0): 1, PHOTO.format(1): 0}


def test_age_tells_namesakes_of_one_party_apart():
    # Rajasthan 18, 2023: two independents named Kanhaiyalal, 43 and 31.
    got = pairs(
        nominations(
            [
                ("KANHAIYALAL", ("Independent",), 31),
                ("KANHAIYALAL", ("Independent",), 43),
            ]
        ),
        results([("Kanhaiyalal", "IND", 43), ("Kanhaiyalal", "IND", 31)]),
    )
    assert got == {PHOTO.format(0): 1, PHOTO.format(1): 0}


def test_a_candidate_who_filed_for_a_party_and_as_independent_keeps_the_party():
    out = match_affidavit(
        nominations([("HARIOM SHARMA", ("Independent", "Bahujan Samaj Party"), None)]),
        results([("Hariom Sharma", "BSP", 50)]),
        {"Bahujan Samaj Party": "BSP"},
    )
    assert out["party"].tolist() == ["Bahujan Samaj Party"]


def test_audit_reads_the_archive_on_its_own(tmp_path):
    html = page(card("A B", "Independent", PHOTO.format("AB-1")), contesting=1).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        info = tarfile.TarInfo("x/S12_058_p01.html")
        info.size = len(html)
        tar.addfile(info, io.BytesIO(html))
    path = tmp_path / "a.tar.gz"
    path.write_bytes(buffer.getvalue())
    item = {
        "affidavit": {
            "archive": {
                "path": str(path),
                "url": "",
                "sha256": hashlib.sha256(buffer.getvalue()).hexdigest(),
            }
        }
    }
    found, contesting = audit.affidavit_cards(item)
    assert found == {"S12_058_p01.html": [(PHOTO.format("AB-1"), "A B", "Independent")]}
    assert contesting == {("S12", 58): 1}
