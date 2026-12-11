"""Exercise the CLI on an isolated bundle, including acceptance and failed reads."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class DriftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for directory in ("tools", "knowledge/notes", "knowledge/evidence"):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        tools = Path(__file__).resolve().parents[1] / "tools"
        shutil.copy(tools / "source_drift.py", self.root / "tools")
        self.source = self.root / "knowledge/evidence/result.txt"
        self.source.write_text("Observation A\n", encoding="utf-8")
        self.note = "knowledge/notes/result.md"
        self.body = "---\ntype: Finding\nsources:\n  - id: sample\n    resource: ../evidence/result.txt\n---\nObserved A.\n"
        (self.root / self.note).write_text(self.body, encoding="utf-8")

    def cli(self, expected, *args):
        p = subprocess.run([sys.executable, "tools/source_drift.py", *args],
                           cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, expected, (p.stdout, p.stderr))
        return p.stdout

    def rows(self, expected):
        return json.loads(self.cli(expected, "check", "--json"))["notes"]

    def test_source_changes_and_review_races(self):
        initial = self.rows(1)[0]
        self.assertEqual(initial["state"], "new")
        self.cli(0, "accept", self.note, initial["token"])
        self.assertEqual(self.rows(0)[0]["state"], "ok")
        self.source.write_text("Observation B\n", encoding="utf-8")
        changed = self.rows(1)[0]
        self.assertEqual(changed["state"], "changed")
        self.assertEqual(changed, self.rows(1)[0])
        (self.root / self.note).write_text(self.body.replace("Observed A.", "Observed B."), encoding="utf-8")
        self.cli(2, "accept", self.note, changed["token"])
        latest = self.rows(1)[0]["token"]
        self.source.write_text("Observation C\n", encoding="utf-8")
        self.cli(2, "accept", self.note, latest)
        self.cli(0, "accept", self.note, self.rows(1)[0]["token"])
        self.rows(0)

    def test_note_receipts_are_independent(self):
        second = "knowledge/notes/second.md"
        shutil.copyfile(self.root / self.note, self.root / second)
        for row in self.rows(1):
            self.cli(0, "accept", row["note"], row["token"])
        self.source.write_text("Observation B\n", encoding="utf-8")
        rows = self.rows(1)
        self.assertEqual([row["state"] for row in rows], ["changed", "changed"])
        self.cli(0, "accept", rows[0]["note"], rows[0]["token"])
        self.assertEqual([row["state"] for row in self.rows(1)], ["ok", "changed"])

    def test_missing_sources_and_orphan_receipt(self):
        self.cli(0, "accept", self.note, self.rows(1)[0]["token"])
        self.source.unlink()
        row = self.rows(2)[0]
        self.assertEqual(row["state"], "unavailable")
        self.assertNotIn("token", row)
        (self.root / self.note).unlink()
        self.assertEqual(self.rows(1)[0]["state"], "orphan")

    def test_retargeted_source_with_identical_bytes(self):
        self.cli(0, "accept", self.note, self.rows(1)[0]["token"])
        shutil.copyfile(self.source, self.source.with_name("copy.txt"))
        (self.root / self.note).write_text(self.body.replace("result.txt", "copy.txt"), encoding="utf-8")
        change = self.rows(1)[0]["changes"][0]
        self.assertEqual(change["before"]["sha256"], change["after"]["sha256"])
        self.assertNotEqual(change["before"]["resource"], change["after"]["resource"])


if __name__ == "__main__":
    unittest.main()
