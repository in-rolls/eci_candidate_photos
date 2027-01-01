import pandas as pd

from eci_candidate_photos import pages


def test_only_the_elections_state_is_fetched_from_a_shared_folder(
    monkeypatch, tmp_path
):
    found = pd.DataFrame(
        {
            "page": ["candidateswise-S221.htm", "candidateswise-S251.htm"],
            "original": ["tamil_nadu", "west_bengal"],
            "timestamp": ["1", "1"],
            "language": ["en", "en"],
        }
    )
    asked = []

    class Response:
        content = b"page"

    def get(url):
        asked.append(url)
        return Response()

    monkeypatch.setattr(pages, "BUILD", tmp_path / "build")
    monkeypatch.setattr(pages, "RAW_PAGES", tmp_path)
    monkeypatch.setattr(pages, "page_archive", lambda name: tmp_path / f"{name}.tar.gz")
    monkeypatch.setattr(pages, "pack_pages", lambda name, folder: None)
    monkeypatch.setattr(
        pages, "election", lambda name: {"folder": "shared", "state_code": "S22"}
    )
    monkeypatch.setattr(pages, "snapshots", lambda folder: found)
    monkeypatch.setattr(pages, "get", get)
    monkeypatch.setattr(pages, "usable", lambda response: "en")

    pages.main("2026_tamil_nadu")

    assert [url.rsplit("/", 1)[1] for url in asked] == ["tamil_nadu"]
