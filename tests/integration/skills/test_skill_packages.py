#!/usr/bin/env python3
"""Repository-owned validation for active and archived Skill packages."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
MAX_SKILL_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
MAX_ACTIVE_SKILL_MD_BYTES = 9_500
ALLOWED_FRONTMATTER_PROPERTIES = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
}
ALLOWED_SKILL_TOP_LEVEL = {
    "SKILL.md",
    "agents",
    "references",
    "scripts",
    "assets",
    "requirements.txt",
    "package.json",
    "package-lock.json",
}
SKILL_DIRECTORY_ENTRIES = {"agents", "references", "scripts", "assets"}
SKILL_PACKAGES = (
    ("code-delivery", ROOT / "skills" / "code-delivery"),
    ("code-review", ROOT / "skills" / "code-review"),
    ("data-analysis", ROOT / "skills" / "data-analysis"),
    ("document", ROOT / "skills" / "document"),
    ("feed-processing", ROOT / "skills" / "feed-processing"),
    ("pdf", ROOT / "skills" / "pdf"),
    ("presentation", ROOT / "skills" / "presentation"),
    ("shape-product-spec", ROOT / "skills" / "shape-product-spec"),
    ("spreadsheet", ROOT / "skills" / "spreadsheet"),
    ("video-studio", ROOT / "skills" / "video-studio"),
    ("archive/research", ROOT / "archive" / "research"),
)
ACTIVE_SKILL_PACKAGES = tuple(
    (logical_name, skill_path)
    for logical_name, skill_path in SKILL_PACKAGES
    if skill_path.parent == ROOT / "skills"
)


def validate_skill(skill_path: Path) -> tuple[bool, str]:
    """Apply the checked-in equivalent of skill-creator quick_validate.py."""
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return False, "SKILL.md not found"

    content = skill_md.read_text(encoding="utf-8")
    if not content.startswith("---"):
        return False, "No YAML frontmatter found"

    match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return False, "Invalid frontmatter format"

    try:
        frontmatter = yaml.safe_load(match.group(1))
        if not isinstance(frontmatter, dict):
            return False, "Frontmatter must be a YAML dictionary"
    except yaml.YAMLError as exc:
        return False, f"Invalid YAML in frontmatter: {exc}"

    unexpected_keys = set(frontmatter) - ALLOWED_FRONTMATTER_PROPERTIES
    if unexpected_keys:
        allowed = ", ".join(sorted(ALLOWED_FRONTMATTER_PROPERTIES))
        unexpected = ", ".join(sorted(unexpected_keys))
        return (
            False,
            f"Unexpected key(s) in SKILL.md frontmatter: {unexpected}. "
            f"Allowed properties are: {allowed}",
        )

    if "name" not in frontmatter:
        return False, "Missing 'name' in frontmatter"
    if "description" not in frontmatter:
        return False, "Missing 'description' in frontmatter"

    name = frontmatter.get("name", "")
    if not isinstance(name, str):
        return False, f"Name must be a string, got {type(name).__name__}"
    name = name.strip()
    if name:
        if not re.match(r"^[a-z0-9-]+$", name):
            return (
                False,
                f"Name '{name}' should be hyphen-case "
                "(lowercase letters, digits, and hyphens only)",
            )
        if name.startswith("-") or name.endswith("-") or "--" in name:
            return (
                False,
                f"Name '{name}' cannot start/end with hyphen or contain consecutive hyphens",
            )
        if len(name) > MAX_SKILL_NAME_LENGTH:
            return (
                False,
                f"Name is too long ({len(name)} characters). "
                f"Maximum is {MAX_SKILL_NAME_LENGTH} characters.",
            )
    if name != skill_path.name:
        return False, f"Name '{name}' must match directory name '{skill_path.name}'"

    description = frontmatter.get("description", "")
    if not isinstance(description, str):
        return False, f"Description must be a string, got {type(description).__name__}"
    description = description.strip()
    if description:
        if "<" in description or ">" in description:
            return False, "Description cannot contain angle brackets (< or >)"
        if len(description) > MAX_DESCRIPTION_LENGTH:
            return (
                False,
                f"Description is too long ({len(description)} characters). "
                f"Maximum is {MAX_DESCRIPTION_LENGTH} characters.",
            )

    return True, "Skill is valid!"


def validate_active_inventory() -> tuple[bool, str]:
    expected = {skill_path.name for _, skill_path in ACTIVE_SKILL_PACKAGES}
    actual = {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()}
    if actual != expected:
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected)
        return False, f"Active Skill inventory mismatch: missing={missing}, unexpected={unexpected}"
    return True, "Active Skill inventory is valid!"


def _expand_braces(pattern: str) -> list[str]:
    queue = [pattern]
    resolved: list[str] = []
    while queue:
        current = queue.pop(0)
        brace_match = re.search(r"\{([^{}]+)\}", current)
        if not brace_match:
            resolved.append(current)
            continue
        prefix = current[:brace_match.start()]
        suffix = current[brace_match.end():]
        for part in brace_match.group(1).split(","):
            queue.append(f"{prefix}{part}{suffix}")
    return resolved


def validate_skill_structure(skill_path: Path) -> tuple[bool, str]:
    resolved_skill = skill_path.resolve()
    archive_root = (ROOT / "archive").resolve()
    if resolved_skill.is_relative_to(archive_root):
        return True, "Archived Skill structure is not part of the active-package gate."

    entries = {path.name: path for path in resolved_skill.iterdir()}
    unexpected = sorted(set(entries) - ALLOWED_SKILL_TOP_LEVEL)
    if unexpected:
        return False, f"Unexpected top-level entries: {unexpected}"

    for name, path in entries.items():
        if name in SKILL_DIRECTORY_ENTRIES and not path.is_dir():
            return False, f"Top-level entry must be a directory: {name}"
        if name not in SKILL_DIRECTORY_ENTRIES and not path.is_file():
            return False, f"Top-level entry must be a file: {name}"

    return validate_skill_entrypoint_budget_and_refs(resolved_skill)


def validate_skill_entrypoint_budget_and_refs(skill_path: Path) -> tuple[bool, str]:
    resolved_root = skill_path.resolve()
    skill_md = resolved_root / "SKILL.md"
    size_bytes = len(skill_md.read_bytes())
    if size_bytes > MAX_ACTIVE_SKILL_MD_BYTES:
        return (
            False,
            f"SKILL.md is {size_bytes} bytes (max {MAX_ACTIVE_SKILL_MD_BYTES} bytes); "
            "move detailed sub-workflows into references/ for progressive disclosure.",
        )

    content = skill_md.read_text(encoding="utf-8")
    for match in re.finditer(
        r"(?:\{baseDir\}/|(?<![A-Za-z0-9_./-]))((?:references|scripts|assets)/[A-Za-z0-9._/<>{},-]+)",
        content,
    ):
        raw_rel = match.group(1).rstrip(".,:;)")
        while raw_rel.endswith("}") and raw_rel.count("}") > raw_rel.count("{"):
            raw_rel = raw_rel[:-1]
        if "<" in raw_rel or ">" in raw_rel:
            continue
        for rel in _expand_braces(raw_rel):
            candidate = (resolved_root / rel).resolve()
            if not candidate.is_relative_to(resolved_root):
                return False, f"SKILL.md references path escaping package root: {rel}"
            if not candidate.exists():
                return False, f"SKILL.md references missing package path: {rel}"

    return True, "Skill package structure is valid!"


def validate_package(skill_path: Path) -> tuple[bool, str]:
    for validator, target in (
        (validate_active_inventory, None),
        (validate_skill, skill_path),
        (validate_skill_structure, skill_path),
    ):
        valid, message = validator() if target is None else validator(target)
        if not valid:
            return valid, message
    return True, "Skill package is valid!"


class SkillPackageTests(unittest.TestCase):
    def test_active_skill_inventory_matches_manifest(self) -> None:
        valid, message = validate_active_inventory()
        self.assertTrue(valid, message)

    def test_active_and_archived_skill_packages(self) -> None:
        for logical_name, skill_path in SKILL_PACKAGES:
            with self.subTest(skill=logical_name):
                valid, message = validate_skill(skill_path)
                self.assertTrue(valid, message)

    def test_active_skill_top_level_structure(self) -> None:
        for logical_name, skill_path in ACTIVE_SKILL_PACKAGES:
            with self.subTest(skill=logical_name):
                valid, message = validate_skill_structure(skill_path)
                self.assertTrue(valid, message)

    def test_rejects_oversized_entrypoint_and_missing_local_references(self) -> None:
        with tempfile.TemporaryDirectory(prefix="skill_pkg_guard_") as temp:
            pkg = Path(temp) / "demo-skill"
            (pkg / "references").mkdir(parents=True)
            (pkg / "scripts").mkdir(parents=True)
            (pkg / "references" / "a.md").write_text("ok\n", encoding="utf-8")
            (pkg / "references" / "b.md").write_text("ok\n", encoding="utf-8")

            oversized = "---\nname: demo-skill\ndescription: Demo.\n---\n" + ("x" * (MAX_ACTIVE_SKILL_MD_BYTES + 100))
            (pkg / "SKILL.md").write_text(oversized, encoding="utf-8")
            valid, message = validate_skill_structure(pkg)
            self.assertFalse(valid)
            self.assertIn("bytes", message)

            broken_ref = "---\nname: demo-skill\ndescription: Demo.\n---\nRead `references/missing-guide.md` first.\n"
            (pkg / "SKILL.md").write_text(broken_ref, encoding="utf-8")
            valid, message = validate_skill_structure(pkg)
            self.assertFalse(valid)
            self.assertIn("references/missing-guide.md", message)

            # Prefixed placeholders (<...>) and multi-group braces ({a,b}) must be handled cleanly.
            valid_refs = (
                "---\nname: demo-skill\ndescription: Demo.\n---\n"
                "Run `scripts/render_<engine>.py` and read `references/{a,b}.md`.\n"
            )
            (pkg / "SKILL.md").write_text(valid_refs, encoding="utf-8")
            valid, message = validate_skill_structure(pkg)
            self.assertTrue(valid, message)

            escaped_ref = "---\nname: demo-skill\ndescription: Demo.\n---\nRead `references/../../outside.md`.\n"
            (pkg / "SKILL.md").write_text(escaped_ref, encoding="utf-8")
            valid, message = validate_skill_structure(pkg)
            self.assertFalse(valid)
            self.assertIn("escaping", message)


def main(argv: list[str]) -> int:
    if len(argv) == 1:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(SkillPackageTests)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if len(argv) != 2:
        print(f"Usage: {argv[0]} [skill_directory]", file=sys.stderr)
        return 2

    skill_path = Path(argv[1])
    if not skill_path.is_absolute():
        skill_path = ROOT / skill_path
    valid, message = validate_package(skill_path)
    print(message)
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
