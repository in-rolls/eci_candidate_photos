.PHONY: sync pages affidavit parse join audit photos all test lint

ELECTION ?= 2024_lok_sabha

sync:
	uv sync --all-groups

# Archived candidate pages from the Wayback Machine (about 10 minutes per election).
pages:
	uv run python -m eci_candidate_photos.pages $(ELECTION)

# ECI's affidavit portal, for seats with no archived page; stops at 150
# requests a run (the portal refuses more) and resumes on the next. Then pack:
# uv run python -m eci_candidate_photos.affidavit pack $(ELECTION) $(DIR)
affidavit:
	uv run python -m eci_candidate_photos.affidavit fetch $(ELECTION) $(DIR) --max-requests 150

parse:
	uv run python -m eci_candidate_photos.parse $(ELECTION)

# Stops if any candidate fails to join to eci_results; run before fetching photos.
join: parse
	uv run python -m eci_candidate_photos.join $(ELECTION)

# Checks the join for every election by a second route; see audit.py.
audit:
	uv run python -m eci_candidate_photos.audit

# One request per second; resumable.
photos: join
	uv run python -m eci_candidate_photos.photos $(ELECTION)

all: pages photos

test:
	uv run pytest -q

lint:
	uv run black --check .
	uv run isort --check-only .
	uv run flake8 src tests
