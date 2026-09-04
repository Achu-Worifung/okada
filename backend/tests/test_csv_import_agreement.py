"""The console and the backend must agree about what a valid CSV row is.

There are two validators for one rule, and that is deliberate. The console
parses a dispatcher's file in the browser and shows every bad row *before*
anything is sent, which is the only thing that makes a 200-row import a
reasonable thing to ask somebody to confirm; the backend then refuses the whole
file if any row is bad, because a client is not a place to enforce anything.

Two validators only work if they agree. A client that accepts what the server
rejects turns the preview into a lie — the dispatcher confirms 200 clean rows
and gets an error naming one. A client that rejects what the server accepts is
a feature that mysteriously does not work.

So the fixtures live in ``fixtures/csv/`` and both sides read them. This is the
backend half; ``web/lib/csv/jobs.test.ts`` is the other, and both assert the
same verdict on the same bytes.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modules.fleet.csv_import import CsvImportError, parse_jobs

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "csv"
EXPECTED: dict[str, dict] = json.loads((FIXTURES / "expected.json").read_text())


def test_every_fixture_is_covered() -> None:
    """Adding a fixture for one side and not the other is the exact drift these
    files exist to prevent, so the set is asserted rather than iterated over."""
    on_disk = {path.name for path in FIXTURES.glob("*.csv")}
    assert on_disk == set(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_the_backend_agrees_with_the_console(name: str) -> None:
    want = EXPECTED[name]
    content = (FIXTURES / name).read_text()

    if want["ok"]:
        jobs = parse_jobs(content)
        assert len(jobs) == want["rows"]
        return

    with pytest.raises(CsvImportError) as caught:
        parse_jobs(content)
    errors = caught.value.errors
    assert any(e.row == want["row"] for e in errors), (
        f"{name}: expected an error on row {want['row']}, got "
        f"{[(e.row, e.field) for e in errors]}"
    )
    assert any(e.field == want["field"] for e in errors), (
        f"{name}: expected an error on {want['field']}, got "
        f"{[(e.row, e.field) for e in errors]}"
    )


def test_the_quoted_fixture_round_trips() -> None:
    """The one fixture with commas and quotes inside cells, read the same way
    on both sides — Python's csv module here, a hand-written splitter there."""
    jobs = parse_jobs((FIXTURES / "good-full.csv").read_text())
    assert jobs[0].pickup_address == "Osu, Oxford Street"
    assert jobs[0].package_description == "Two boxes, fragile"
    assert jobs[0].verification_method == "otp"
