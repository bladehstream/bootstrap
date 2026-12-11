#!/usr/bin/env python3
"""Compare cited sources with the last explicitly accepted per-note snapshot."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from http.client import HTTPException
from pathlib import Path, PureWindowsPath
from urllib.error import URLError
from urllib.parse import unquote, urldefrag, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

try:
    import yaml
except ImportError:
    print("Install PyYAML with: python -m pip install -r requirements.txt", file=sys.stderr)
    sys.exit(2)


ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / ".icm-workspace"
PROJECT = ROOT.parent if LAYOUT.is_file() and LAYOUT.read_text(encoding="utf-8").strip() == "parent" else ROOT
BUNDLE = ROOT / "knowledge"
REVIEWS = ROOT / "source-reviews"
MAX_WEB_BYTES = 32 * 1024 * 1024


class Issue(ValueError):
    """A record or source could not be checked."""


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys, which otherwise hide earlier source declarations."""


def unique_mapping(loader, node):
    keys = set()
    for key, _ in node.value:
        if not isinstance(key, yaml.ScalarNode) or key.value in keys:
            raise Issue("frontmatter has a duplicate or non-scalar key")
        keys.add(key.value)
    return yaml.SafeLoader.construct_mapping(loader, node)


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def inside(path, directory):
    resolved = path.resolve()
    if not resolved.is_relative_to(directory):
        raise Issue(f"path leaves {directory.name}: {path.name}")
    return resolved


def metadata(raw):
    lines = raw.decode("utf-8-sig").splitlines()
    if not lines or lines[0] != "---":
        return {}
    try:
        end = lines.index("---", 1)
    except ValueError as error:
        raise Issue("frontmatter has no closing ---") from error
    data = yaml.load("\n".join(lines[1:end]), Loader=UniqueLoader)
    if not isinstance(data, dict):
        raise Issue("frontmatter must be a mapping")
    return data


def encoded(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def hash_stream(stream, limit=None, expected=None):
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(128 * 1024):
        size += len(chunk)
        if limit and size > limit:
            raise Issue("source exceeds the live size limit; use a local snapshot")
        digest.update(chunk)
    if expected is not None and size != expected:
        raise Issue("incomplete HTTP response")
    return digest.hexdigest()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Issue("redirect refused; approve the final HTTPS URL or use a snapshot")


class Evidence:
    def __init__(self, online):
        self.online = online
        self.cache = {}
        self.urls = set()
        if online:
            config = inside(ROOT / "tools/source-urls.txt", ROOT)
            for line in config.read_text(encoding="utf-8-sig").splitlines():
                if line.strip() and not line.lstrip().startswith("#"):
                    self.urls.add(line.strip())

    def local(self, path, boundary):
        path = inside(path, boundary)
        if not path.is_file():
            raise Issue(f"missing or non-file source: {path.relative_to(boundary)}")
        if path not in self.cache:
            with path.open("rb") as source:
                self.cache[path] = hash_stream(source)
        return self.cache[path]

    def remote(self, resource):
        url = urldefrag(resource).url
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise Issue("live sources require HTTPS without embedded credentials; use x-project-file for a snapshot")
        if not self.online:
            raise Issue("live source unchecked; enable --online or map a local snapshot")
        if url not in self.urls:
            raise Issue("URL has no exact entry in tools/source-urls.txt")
        if url not in self.cache:
            request = Request(url, headers={"User-Agent": "ICM-OKF-source-check/1", "Accept-Encoding": "identity"})
            with build_opener(NoRedirect()).open(request, timeout=12) as response:
                if response.status != 200:
                    raise Issue(f"expected complete HTTP 200 response; got {response.status}")
                length = response.headers.get("Content-Length")
                self.cache[url] = hash_stream(response, MAX_WEB_BYTES, int(length) if length else None)
        return self.cache[url]

    def resolve(self, entry, note):
        if not isinstance(entry, dict):
            raise Issue("each source must be a mapping with a resource")
        resource = entry.get("resource")
        if not isinstance(resource, str) or not resource.strip():
            raise Issue("source needs a non-empty resource")
        key = entry.get("id", resource)
        if not isinstance(key, str) or not key.strip():
            raise Issue("source id must be a non-empty string")
        current = {"resource": resource}
        if "x-project-file" in entry:
            mapped = entry["x-project-file"]
            if not isinstance(mapped, str) or not mapped or PureWindowsPath(mapped).anchor or "\\" in mapped:
                raise Issue("x-project-file must be a project-relative path using /")
            current["x-project-file"] = mapped
            digest = self.local(PROJECT / mapped, PROJECT)
        elif urlsplit(resource).scheme:
            digest = self.remote(resource)
        else:
            parts = urlsplit(resource)
            path = unquote(parts.path)
            if not path or parts.netloc or parts.query or "\\" in path or PureWindowsPath(path.lstrip("/")).drive:
                raise Issue("use a bundle path, an approved HTTPS URL or x-project-file")
            location = BUNDLE / path.lstrip("/") if path.startswith("/") else note.parent / path
            digest = self.local(location, BUNDLE)
        current["sha256"] = digest
        return key, current


def receipt_path(note):
    relative = note.relative_to(BUNDLE)
    return inside(REVIEWS / relative.parent / (relative.name + ".json"), REVIEWS)


def read_baseline(path):
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("sources"), dict):
        raise Issue("unrecognised review receipt")
    for key, entry in data["sources"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("resource"), str) or not re.fullmatch(
            r"[0-9a-f]{64}", str(entry.get("sha256", ""))
        ):
            raise Issue(f"invalid review receipt entry {key}")
    return data["sources"]


def inspect(note, evidence):
    if note.is_symlink():
        raise Issue("use a real concept file; source files can be links within the allowed root")
    raw = inside(note, BUNDLE).read_bytes()
    data = metadata(raw)
    receipt = receipt_path(note)
    old = read_baseline(receipt)
    if not data.get("type"):
        if old is not None:
            raise Issue("previously tracked note has lost its type or frontmatter")
        return None
    if not isinstance(data["type"], str):
        raise Issue("type must be a string")
    entries = data.get("sources") or []
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        raise Issue("sources must be a list or a mapping")
    name = note.relative_to(ROOT).as_posix()
    row = {"note": name, "state": "ok", "changes": [], "errors": []}
    current = {}
    for i, entry in enumerate(entries, 1):
        try:
            key, value = evidence.resolve(entry, note)
            if key in current:
                raise Issue(f"duplicate source id {key}")
            current[key] = value
        except (ValueError, OSError, HTTPException, URLError) as error:
            label = entry.get("resource", "?") if isinstance(entry, dict) else "?"
            row["errors"].append(f"source {i} ({label}): {error}")
    if row["errors"]:
        row["state"] = "unavailable"
        return row
    if not current and data.get("status") != "deprecated":
        row["state"] = "uncited"
        return row
    if not current and old is None:
        return row
    for key in sorted(set(old or {}) | current.keys()):
        before, after = (old or {}).get(key), current.get(key)
        if before != after:
            row["changes"].append({"id": key, "before": before, "after": after})
    if old is None or old != current:
        row["state"] = "new" if old is None else "changed"
        payload = [name, hashlib.sha256(raw).hexdigest(), old, current]
        row["token"] = hashlib.sha256(encoded(payload)).hexdigest()
    return row


def snapshot(row, old):
    updated = dict(old or {})
    for change in row["changes"]:
        if change["after"] is None:
            updated.pop(change["id"])
        else:
            updated[change["id"]] = change["after"]
    return {"version": 1, "sources": updated}


def accept(note, token, evidence):
    path = receipt_path(note)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(".lock")
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise Issue(f"another review holds {lock.relative_to(ROOT)}; retry when it finishes") from error
    try:
        row = inspect(note, evidence)
        if not row or not row.get("token") or row["token"] != token:
            details = "; ".join(row.get("errors", [])) if row else ""
            raise Issue("no matching pending review; check the note again" + (f" ({details})" if details else ""))
        data = snapshot(row, read_baseline(path))
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as out:
                tmp = Path(out.name)
                json.dump(data, out, ensure_ascii=False, indent=2, sort_keys=True)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    finally:
        lock.rmdir()


def project_note(name):
    note = ROOT / name
    if note.is_symlink():
        raise Issue("use a real concept file")
    inside(note, BUNDLE)
    if note.suffix != ".md" or note.name in {"index.md", "log.md"} or not note.is_file():
        raise Issue(f"expected an existing concept Markdown file under knowledge/: {name}")
    return note.resolve()


def walk_error(error):
    raise error


def discover():
    notes = []
    for directory, folders, files in os.walk(BUNDLE, onerror=walk_error):
        folders[:] = [folder for folder in folders if not folder.startswith(".")]
        for name in files:
            if name.endswith(".md") and not name.startswith(".") and name not in {"index.md", "log.md"}:
                notes.append(Path(directory) / name)
    return sorted(notes)


def report(rows, as_json):
    if as_json:
        print(json.dumps({"notes": rows}, ensure_ascii=True, indent=2))
    else:
        for row in rows:
            print(f"{row['state'].upper():12} {row['note']}")
            for change in row.get("changes", []):
                for side in ("before", "after"):
                    item = change[side]
                    if item is not None:
                        path = item["resource"]
                        if "x-project-file" in item:
                            path += f" (local: {item['x-project-file']})"
                        print(f"  {change['id']} {side}: {path}  {item['sha256']}")
            for error in row.get("errors", []):
                print(f"  {error}")
            if "token" in row:
                print(f"  review token: {row['token']}")
        print(f"{len(rows)} note(s); {sum(r['state'] != 'ok' for r in rows)} need attention.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    check = sub.add_parser("check", help="report drift without updating any file")
    check.add_argument("note", nargs="?", help="optional path from project root")
    check.add_argument("--json", action="store_true")
    review = sub.add_parser("accept", help="record per-note source hashes after evidence review")
    review.add_argument("note", help="path from project root")
    review.add_argument("token", help="token from check for the reviewed bytes")
    for command in (check, review):
        command.add_argument("--online", action="store_true", help="fetch exact URLs listed in tools/source-urls.txt")
    args = parser.parse_args()
    errors = (OSError, ValueError, yaml.YAMLError, HTTPException, RuntimeError)
    try:
        inside(BUNDLE, ROOT)
        inside(REVIEWS, ROOT)
        if not BUNDLE.is_dir():
            raise Issue("knowledge/ bundle is missing")
        evidence = Evidence(args.online)
        if args.operation == "accept":
            accept(project_note(args.note), args.token, evidence)
            print(f"Accepted source fingerprints for {args.note}.")
            return 0
        notes = [project_note(args.note)] if args.note else discover()
        rows = []
        for note in notes:
            try:
                row = inspect(note, evidence)
                if row:
                    rows.append(row)
                elif args.note:
                    raise Issue("file is not an OKF concept")
            except errors as error:
                rows.append({"note": note.relative_to(ROOT).as_posix(), "state": "unavailable", "errors": [str(error)]})
        if not args.note and REVIEWS.is_dir():
            for directory, _, files in os.walk(REVIEWS, onerror=walk_error):
                for filename in sorted(files):
                    if filename.endswith(".md.json"):
                        receipt = Path(directory) / filename
                        note = BUNDLE / receipt.relative_to(REVIEWS).with_suffix("")
                        if note not in notes:
                            rows.append({"note": note.relative_to(ROOT).as_posix(), "state": "orphan",
                                         "errors": [f"note missing for {receipt.relative_to(ROOT)}"]})
        report(rows, args.json)
        if any(row["state"] == "unavailable" for row in rows):
            return 2
        return int(any(row["state"] != "ok" for row in rows))
    except errors as error:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(error), "notes": []}))
        else:
            print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
