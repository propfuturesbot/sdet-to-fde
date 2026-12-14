"""The completeness check: a breadth-first walk from the index over every Markdown link in the package."""

from __future__ import annotations

from pathlib import Path

import pytest
from handoff.package import SECTIONS, check
from p10_helpers import write_package


def append(path: Path, text: str) -> None:
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def problems(package: Path, root: Path | None = None) -> list[str]:
    return [str(p) for p in check(package, root).problems]


def test_p10_a_complete_package_passes(tmp_path: Path) -> None:
    report = check(write_package(tmp_path))
    assert report.ok, report.problems


@pytest.mark.catches("nested-broken-link")
def test_p10_the_package_is_read_breadth_first_from_the_index(tmp_path: Path) -> None:
    assert check(write_package(tmp_path)).visited == ["README.md", *(s.path for s in SECTIONS)]


def test_p10_a_broken_link_is_reported_with_file_and_line(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    append(package / "runbook.md", "\nSee [the restore guide](restore.md).\n")
    assert problems(package) == ["runbook.md:25: broken link: restore.md"]


@pytest.mark.catches("nested-broken-link")
def test_p10_a_broken_link_in_a_nested_readme_is_reported(tmp_path: Path) -> None:
    """extending-the-tests/README.md shares its name with the index. It must still be read."""
    package = write_package(tmp_path)
    append(package / "extending-the-tests" / "README.md", "\nThe [case template](case-template.md).\n")
    assert problems(package) == ["extending-the-tests/README.md:13: broken link: case-template.md"]


@pytest.mark.catches("nested-broken-link")
def test_p10_every_file_with_the_same_name_is_visited(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    (package / "extending-the-tests" / "template.md").write_text("# Template\n", encoding="utf-8")
    append(package / "extending-the-tests" / "README.md", "\nThe [template](template.md).\n")
    report = check(package)
    assert "extending-the-tests/README.md" in report.visited
    assert "extending-the-tests/template.md" in report.visited
    assert report.ok, report.problems


def test_p10_a_link_to_a_missing_heading_is_broken(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    append(
        package / "known-limits.md", "\nSee [restart](runbook.md#restart) and [nope](runbook.md#reboot).\n"
    )
    assert problems(package) == ["known-limits.md:13: no heading #reboot in runbook.md"]


def test_p10_links_in_code_and_to_the_web_are_not_followed(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    append(
        package / "runbook.md",
        "\n```bash\necho '[x](missing.md)'\n```\n\nInline `[y](missing.md)` and [docs](https://example.com/x).\n",
    )
    assert problems(package) == []


def test_p10_a_link_out_of_the_repository_is_broken(tmp_path: Path) -> None:
    package = write_package(tmp_path / "repo")
    (tmp_path / "secret.md").write_text("# Not ours\n", encoding="utf-8")
    append(package / "runbook.md", "\n[outside](../../secret.md)\n")
    assert problems(package, root=tmp_path / "repo") == [
        "runbook.md:25: link leaves the repository: ../../secret.md"
    ]


def test_p10_a_missing_section_and_a_missing_heading_are_reported(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    (package / "feedback-loop.md").unlink()
    runbook = package / "runbook.md"
    runbook.write_text(
        runbook.read_text(encoding="utf-8").replace("## Roll back", "## Undo"), encoding="utf-8"
    )
    assert problems(package) == [
        "README.md:7: broken link: feedback-loop.md",
        "runbook.md: missing heading: Roll back",
        "feedback-loop.md: required section missing: Feedback loop",
    ]


def test_p10_a_section_nobody_links_to_is_unreachable(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    index = package / "README.md"
    index.write_text(index.read_text(encoding="utf-8").replace("- [Known limits](known-limits.md)\n", ""))
    assert problems(package) == [
        "known-limits.md: required section not reachable from the index",
        "known-limits.md: not linked from anywhere a reader can reach",
    ]


def test_p10_an_orphan_page_is_reported(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    (package / "notes.md").write_text("# Old notes\n", encoding="utf-8")
    assert problems(package) == ["notes.md: not linked from anywhere a reader can reach"]


def test_p10_a_package_without_an_index_stops_at_once(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    (package / "README.md").unlink()
    assert problems(package) == ["README.md: the package has no index"]


def test_p10_a_cycle_of_links_is_walked_once(tmp_path: Path) -> None:
    package = write_package(tmp_path)
    append(package / "runbook.md", "\n[limits](known-limits.md)\n")
    append(package / "known-limits.md", "\n[runbook](runbook.md) and [index](README.md)\n")
    report = check(package)
    assert report.ok
    assert len(report.visited) == len(set(report.visited))
