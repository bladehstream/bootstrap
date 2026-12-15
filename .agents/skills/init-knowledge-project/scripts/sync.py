#!/usr/bin/env python3
"""Refresh the dedicated public bootstrap checkout, then initialize a project."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


UPSTREAM = "https://github.com/bladehstream/bootstrap.git"
BRANCH = "main"


def cache_location():
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_CACHE_HOME")
    return (Path(base) if base else Path.home() / ".cache") / "icm-okf-bootstrap" / "upstream"


def git(*args, cwd=None):
    try:
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=90,
                                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Git timed out while contacting or inspecting the bootstrap repository") from exc
    if result.returncode:
        raise ValueError(result.stderr.strip() or "git operation failed")
    return result.stdout.strip()


def checkout(cache, offline):
    first_run = not cache.exists()
    if first_run:
        if offline:
            raise ValueError("no cached checkout; run once with access to the upstream repository")
        with tempfile.TemporaryDirectory(prefix="clone-", dir=cache.parent) as temporary:
            staging = Path(temporary) / "upstream"
            git("clone", "--branch", BRANCH, "--single-branch", "--", UPSTREAM, str(staging))
            staging.rename(cache)
    elif not (cache / ".git").is_dir():
        raise ValueError(f"expected a dedicated Git checkout at {cache}")
    if git("config", "--local", "--get", "remote.origin.url", cwd=cache) != UPSTREAM:
        raise ValueError("cache has a different origin")
    if git("branch", "--show-current", cwd=cache) != BRANCH:
        raise ValueError(f"cache must be on {BRANCH}")
    if git("status", "--porcelain", "--untracked-files=all", cwd=cache):
        raise ValueError("cache contains local changes; use a separate clean cache")
    if not offline and not first_run:
        git("pull", "--ff-only", "origin", BRANCH, cwd=cache)
    head = git("rev-parse", "HEAD", cwd=cache)
    if head != git("rev-parse", f"refs/remotes/origin/{BRANCH}", cwd=cache):
        raise ValueError("local checkout does not match the upstream revision")
    return head


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="project to initialize or refresh")
    parser.add_argument("--offline", action="store_true", help="use the last fetched checkout")
    parser.add_argument("--with", dest="packs", action="append", choices=("retro", "design", "engineering", "assurance"), default=[],
                        help="include an optional skill pack (repeat to combine)")
    parser.add_argument("--cache", type=Path, default=cache_location(), help="dedicated upstream checkout")
    args = parser.parse_args()
    target = args.project.expanduser().resolve()
    cache = args.cache.expanduser().resolve()
    if target == cache or cache in target.parents or target in cache.parents:
        raise ValueError("the cache and target must be in separate directory trees")
    cache.parent.mkdir(parents=True, exist_ok=True)
    lock = cache.with_name(cache.name + ".lock")
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError(f"cache is busy: {lock}; after an interruption confirm no sync is running before removing the empty lock") from exc
    try:
        rev = checkout(cache, args.offline)
        mode = "cached (offline)" if args.offline else "up to date"
        print(f"Bootstrap {mode}: {UPSTREAM} @ {rev}", flush=True)
        command = [sys.executable, "-I", str(cache / "bootstrap.py"), str(target)]
        for pack in args.packs:
            command.extend(["--with", pack])
        result = subprocess.run(command)
        return result.returncode
    finally:
        lock.rmdir()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        print(f"Bootstrap sync failed: {error}", file=sys.stderr)
        sys.exit(1)
