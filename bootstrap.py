#!/usr/bin/env python3
"""Install project knowledge files without replacing project-authored content."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
SKILLS = ("init-knowledge-project", "maintain-project-knowledge", "research-project-question", "end-project-session")
PACKS = {
    "engineering": ("plan-change", "tdd", "codebase-design", "diagnosing-bugs"),
    "assurance": ("independent-review",),
    "retro": ("retro", "writing-for-agents"),
    "design": ("grill-with-docs", "grilling", "domain-modeling"),
}
COMPANIONS = {
    "tdd": ("tests.md", "mocking.md"),
    "codebase-design": ("DEEPENING.md", "DESIGN-IT-TWICE.md"),
    "independent-review": ("scripts/review.py", "scripts/isolation.py", "scripts/reviewers.json", "scripts/check_suite.py", "GUIDE.md"),
    "writing-for-agents": ("SKILL-MECHANICS.md",),
    "domain-modeling": ("ADR-FORMAT.md", "GLOSSARY-FORMAT.md"),
}
SEEDS = {"knowledge/index.md", "work/current.md", "tools/source-urls.txt"}
FILES = (
    "README.md", "requirements.txt", "templates/note.md",
    "tools/source_drift.py", "tools/okf/validate.py", "tools/okf/LICENSE.md",
    "tests/test_source_drift.py", "third-party/matt-pocock/ORIGIN.md", "third-party/matt-pocock/LICENSE",
    *sorted(SEEDS),
    *(f".agents/skills/{skill}/{part}" for skill in SKILLS for part in ("SKILL.md", "agents/openai.yaml")),
    ".agents/skills/init-knowledge-project/scripts/sync.py",
)
RECEIPT = ".icm-bootstrap-files.json"


def fingerprint(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


MARKER = ".icm-workspace"
BEGIN = "<!-- ICM-OKF workspace: "
END = "<!-- /ICM-OKF workspace -->"
RESEARCH_ROUTE = "- On explicit invocation use [$research-project-question](.agents/skills/research-project-question/SKILL.md) to record a sourced finding."
LAYOUT_NAME = r"(?:\.|project-memory(?:-[2-9]|-[1-9]\d+)?)"
LEGACY_END = "| Finish a session | [Session closeout](prompts/end-session.md) |"


def guarded(root, path):
    for candidate in (path, *path.parents):
        if candidate == root:
            return path
        if candidate.is_symlink():
            raise ValueError(f"symbolic link in installation path: {candidate}")
    raise ValueError(f"path outside target: {path}")


def established(place):
    return all((place / name).is_file() for name in (
        "tools/source_drift.py", "tools/okf/validate.py", "knowledge/index.md", "work/current.md"
    ))


def locate(root, instructions, lock):
    pattern = re.escape(BEGIN) + f"({LAYOUT_NAME})" + r" -->"
    matches = re.findall(pattern, instructions)
    if BEGIN in instructions or END in instructions:
        if len(matches) != 1 or instructions.count(BEGIN) != 1 or instructions.count(END) != 1:
            raise ValueError("root AGENTS.md has an incomplete or ambiguous ICM-OKF routing block")
        return guarded(root, root / matches[0])
    if (root / MARKER).is_file() or established(root):
        return root
    if not any(p.name not in {".git", ".gitignore", ".gitattributes", lock.name}
               for p in root.iterdir()):
        return root
    number = 1
    while True:
        name = "project-memory" if number == 1 else f"project-memory-{number}"
        candidate = root / name
        if not candidate.is_symlink() and (not candidate.exists() or
                (candidate.is_dir() and ((candidate / MARKER).is_file() or established(candidate)))):
            return candidate
        number += 1


def routing(place, root):
    folder = place.relative_to(root).as_posix()
    prefix = "" if place == root else f"{folder}/"
    return f"""{BEGIN}{folder} -->
## Project knowledge

- Resume from the [current handover]({prefix}work/current.md).
- Find decisions and findings in the [knowledge index]({prefix}knowledge/index.md).
{RESEARCH_ROUTE}
- During writable sessions use [Maintain Project Knowledge](.agents/skills/maintain-project-knowledge/SKILL.md) when supported project facts change.
- On explicit invocation use [$end-project-session](.agents/skills/end-project-session/SKILL.md) to record the handover and run both checks.
- Use the [project guide]({prefix}README.md) for source review commands.
{END}"""


def update_routing(original, place, root):
    body = routing(place, root)
    if BEGIN in original:
        # Migrate the shipped block byte-for-byte while preserving custom routing.
        old = body.replace(RESEARCH_ROUTE + "\n", "")
        for newline in ("\n", "\r\n"):
            before = old.replace("\n", newline)
            if before in original:
                return original.replace(before, body.replace("\n", newline), 1)
        return original
    if LEGACY_END in original:
        original = original.replace(LEGACY_END, "| Finish a session | Invoke `$end-project-session`. |")
    base = original or "# Project instructions\n"
    newline = "\r\n" if "\r\n" in base else "\n"
    separator = "" if base.endswith(newline * 2) else newline if base.endswith(newline) else newline * 2
    return base + separator + body.replace("\n", newline) + newline


def write_file(path, data, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Prepare complete content before touching an existing file.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if expected is None:
            # A concurrent creator wins. Never replace its file.
            os.link(tmp, path)
        else:
            if path.read_bytes() != expected:
                raise ValueError(f"file changed during setup: {path}")
            tmp.chmod(path.stat().st_mode & 0o777)
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def install_files(packs, recorded):
    for name in FILES:
        yield name, SOURCE / name
    for pack, skills in PACKS.items():
        selected_before = any(f".agents/skills/{skill}/SKILL.md" in recorded for skill in skills)
        if pack in packs or selected_before:
            for skill in skills:
                for part in ("SKILL.md", "agents/openai.yaml", *COMPANIONS.get(skill, ())):
                    yield f".agents/skills/{skill}/{part}", SOURCE / "extras/skills" / skill / part


def install(root, lock, packs):
    entry = guarded(root, root / "AGENTS.md")
    original = entry.read_bytes() if entry.exists() else None
    text = (original or b"").decode("utf-8")
    place = locate(root, text, lock)
    marker = guarded(root, place / MARKER)
    previous = established(place)
    # Earlier nested templates used the workspace itself as their project-file base.
    layout = b"root\n" if place == root or previous else b"parent\n"
    if marker.exists() and marker.read_bytes().strip() not in {b"parent", b"root"}:
        raise ValueError(f"unrecognised workspace marker: {marker}")

    changes = []
    kept = []
    if not marker.exists():
        changes.append((marker, layout, None))
    stamp = guarded(root, place / RECEIPT)
    previous_stamp = stamp.read_bytes() if stamp.exists() else None
    recorded = json.loads(previous_stamp) if previous_stamp is not None else {}
    if not isinstance(recorded, dict) or not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
                                                 for v in recorded.values()):
        raise ValueError(f"invalid bootstrap receipt: {stamp}")
    legacy = json.loads((SOURCE / "bootstrap/legacy-hashes.json").read_text(encoding="utf-8"))
    for name, source in install_files(packs, recorded):
        base = root if name.startswith(".agents/") else place
        path = guarded(root, base / name)
        data = source.read_bytes()
        current = path.read_bytes() if path.exists() else None
        if current is not None and fingerprint(current) != fingerprint(data):
            expected = [recorded[name]] if name in recorded else legacy.get(name, [])
            if name in SEEDS or fingerprint(current) not in expected:
                kept.append(path)
                continue
            if b"\r\n" in current:
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        if name not in SEEDS:
            recorded[name] = fingerprint(data)
        if current is None or fingerprint(current) != fingerprint(data):
            changes.append((path, data, current))
    next_stamp = (json.dumps(recorded, indent=2, sort_keys=True) + "\n").encode()
    if next_stamp != previous_stamp:
        changes.append((stamp, next_stamp, previous_stamp))
    route = update_routing(text, place, root).encode("utf-8")
    if original != route:
        changes.append((entry, route, original))
    # Preflight every parent before writing the first project file.
    for path, _, _ in changes:
        for parent in path.parents:
            if parent == root:
                break
            if parent.exists() and not parent.is_dir():
                raise ValueError(f"expected a directory at {parent}")
    for path, data, expected in changes:
        write_file(path, data, expected)
    print(f"Memory workspace: {place}")
    print(f"{len(changes)} file(s) created or updated.")
    for path in kept:
        print(f"Kept existing: {path.relative_to(root)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="target project directory")
    parser.add_argument("--with", dest="packs", action="append", choices=PACKS, default=[],
                        help="include an optional skill pack (repeat to combine)")
    args = parser.parse_args()
    root = args.project.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".icm-init.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError(f"an initialization lock exists at {lock}; if interrupted, confirm no initializer is running before removing the empty lock")
    try:
        install(root, lock, args.packs)
    finally:
        lock.rmdir()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(f"Setup failed: {error}", file=sys.stderr)
        sys.exit(1)
