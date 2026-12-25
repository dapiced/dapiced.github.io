"""The site must never name the author's current employer.

This is a deliberate editorial rule, not a style preference: the employer is
not mentioned anywhere in the published site or in the repository, and this
test blocks any change that would introduce it (posts, portfolio, data files,
layouts, generated APOD entries, documentation).

The name itself is not written here either. The regular expression comes from
the EMPLOYER_PATTERN environment variable (an Actions secret in CI). When it is
missing the check is skipped, unless EMPLOYER_PATTERN_REQUIRED is "true".
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]

TEXT_SUFFIXES = {
    ".html", ".md", ".markdown", ".yml", ".yaml", ".json", ".xml", ".txt",
    ".js", ".css", ".scss", ".py", ".rb", ".toml", ".svg", ".webmanifest",
}
# Third-party code copied verbatim is not authored content.
SKIPPED_PREFIXES = ("assets/vendor/",)


def tracked_text_files() -> list[Path]:
    output = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8")
    files = []
    for name in filter(None, output.split("\0")):
        if name.startswith(SKIPPED_PREFIXES):
            continue
        path = ROOT / name
        if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
            files.append(path)
    return files


def load_pattern() -> re.Pattern[str]:
    raw = os.environ.get("EMPLOYER_PATTERN", "").strip()
    if not raw:
        message = "EMPLOYER_PATTERN is not set, the editorial check cannot run"
        if os.environ.get("EMPLOYER_PATTERN_REQUIRED", "").lower() == "true":
            pytest.fail(message, pytrace=False)
        pytest.skip(message)
    try:
        pattern = re.compile(raw, re.IGNORECASE)
    except re.error:
        pattern = None
    # Never echo the value: a failure message ends up in public CI logs.
    if pattern is None or pattern.search(""):
        pytest.fail("EMPLOYER_PATTERN is not a usable regular expression", pytrace=False)
    return pattern


def find_offenders(pattern: re.Pattern[str], files: list[Path]) -> list[str]:
    offenders = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if pattern.search(line):
                offenders.append(f"{path.name}:{line_number}")
    return offenders


def test_scan_reports_file_and_line(tmp_path):
    page = tmp_path / "page.md"
    page.write_text("Clean line\nWritten at ACME corp\n", encoding="utf-8")
    pattern = re.compile(r"\bacme[\s_\-]*corp", re.IGNORECASE)
    assert find_offenders(pattern, [page]) == ["page.md:2"]


def test_missing_pattern_fails_only_when_required(monkeypatch):
    monkeypatch.delenv("EMPLOYER_PATTERN", raising=False)
    monkeypatch.delenv("EMPLOYER_PATTERN_REQUIRED", raising=False)
    with pytest.raises(pytest.skip.Exception):
        load_pattern()
    monkeypatch.setenv("EMPLOYER_PATTERN_REQUIRED", "true")
    with pytest.raises(pytest.fail.Exception):
        load_pattern()


@pytest.mark.parametrize("raw", ["(", "a*"])
def test_unusable_pattern_fails_without_echoing_it(monkeypatch, raw):
    monkeypatch.setenv("EMPLOYER_PATTERN", raw)
    with pytest.raises(pytest.fail.Exception) as error:
        load_pattern()
    assert str(error.value) == "EMPLOYER_PATTERN is not a usable regular expression"


def test_repository_never_names_the_employer():
    offenders = find_offenders(load_pattern(), tracked_text_files())
    if offenders:
        pytest.fail("Employer name found in: " + ", ".join(offenders), pytrace=False)
