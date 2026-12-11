"""Exercise clone, pull and offline init against a disposable upstream."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
URL = "https://github.com/bladehstream/icm-okf-bootstrap.git"


class BootstrapGitTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.author = base / "publisher"
        self.cache = base / "cache"
        self.project = base / "existing project"
        self.project.mkdir()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(base / "gitconfig"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        self.git("config", "--global", "user.name", "Bootstrap Test")
        self.git("config", "--global", "user.email", "test@example.invalid")
        shutil.copytree(SOURCE, self.author, ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv"))
        self.git("init", "-b", "main", cwd=self.author)
        self.commit("First bootstrap")
        self.git("config", "--global", f"url.{self.author.as_uri()}.insteadOf", URL)
        self.git("init", "-b", "project-branch", cwd=self.project)
        self.git("remote", "add", "origin", "https://example.invalid/project.git", cwd=self.project)
        (self.project / "README.md").write_text("Project-owned readme.\n", encoding="utf-8")

    def run_cmd(self, *args, cwd=None, code=0):
        result = subprocess.run(args, cwd=cwd, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, (args, result.stderr, result.stdout))
        return result.stdout.strip()

    def git(self, *args, cwd=None):
        return self.run_cmd("git", *args, cwd=cwd)

    def commit(self, message):
        self.git("add", ".", cwd=self.author)
        self.git("commit", "-m", message, cwd=self.author)

    def sync(self, *flags, code=0):
        return self.run_cmd(sys.executable, SOURCE/".agents/skills/init-knowledge-project/scripts/sync.py",
                            str(self.project), "--cache", str(self.cache), *flags, code=code)

    def test_refresh_preserves_project(self):
        first = self.git("rev-parse", "HEAD", cwd=self.author)
        self.assertIn(first, self.sync())
        memory = self.project / "project-memory"
        (memory / "work/current.md").write_text("Operator handover.\n")
        (memory / "templates/note.md").write_text("Local template.\n")
        note = memory / "knowledge/user.md"
        note.write_text("---\ntype: Finding\n---\nA user-owned note.\n")
        for name in ("templates/note.md", "requirements.txt"):
            with (self.author / name).open("a") as f:
                f.write("\n# Upstream revision\n")
        self.commit("Update stock files")
        self.assertIn(first, self.sync("--offline"))
        updated = self.sync()
        self.assertIn(self.git("rev-parse", "HEAD", cwd=self.author), updated)
        self.assertIn("Kept existing", updated)
        self.assertIn("Upstream revision", (memory/"requirements.txt").read_text())
        self.assertEqual((memory/"templates/note.md").read_text(), "Local template.\n")
        self.assertEqual((memory/"work/current.md").read_text(), "Operator handover.\n")
        self.assertTrue(note.exists())
        self.assertEqual(self.git("remote", "get-url", "origin", cwd=self.project), "https://example.invalid/project.git")
        self.assertEqual(self.git("branch", "--show-current", cwd=self.project), "project-branch")
        self.assertFalse(self.git("ls-files", cwd=self.project))
        self.assertIn("0 file(s)", self.sync())
        (self.cache / "bootstrap.py").write_text("raise Exception('unexpected')\n")
        self.sync(code=1)

    def test_offline_without_cache_preserves_target(self):
        self.sync("--offline", code=1)
        self.assertFalse((self.project/"AGENTS.md").exists())

    def test_optional_packs_survive_refresh(self):
        self.sync()
        skills = self.project / ".agents/skills"
        core = {"init-knowledge-project", "research-project-question", "end-project-session", "maintain-project-knowledge"}
        self.assertEqual({p.name for p in skills.iterdir()}, core)
        self.sync("--with", "retro")
        self.assertTrue((skills / "writing-for-agents/SKILL-MECHANICS.md").is_file())
        self.assertFalse((skills / "domain-modeling").exists())
        self.sync("--with", "design")
        extras = {"domain-modeling", "grilling", "grill-with-docs", "retro", "writing-for-agents"}
        self.assertEqual({p.name for p in skills.iterdir()}, core | extras)
        self.assertTrue((skills / "domain-modeling/ADR-FORMAT.md").is_file())
        self.assertTrue((skills / "domain-modeling/GLOSSARY-FORMAT.md").is_file())
        (skills / "grilling/SKILL.md").write_text("Local workshop rules.\n")
        for path in ("retro/SKILL.md", "grilling/SKILL.md"):
            with (self.author / "extras/skills" / path).open("a") as out:
                out.write("\nUpdated workshop guidance.\n")
        self.commit("Update optional skills")
        self.sync()
        self.assertIn("Updated workshop guidance.", (skills / "retro/SKILL.md").read_text())
        self.assertEqual((skills / "grilling/SKILL.md").read_text(), "Local workshop rules.\n")
        self.assertIn("0 file(s)", self.sync("--offline"))

    def test_routing_upgrade_preserves_surrounding_instructions(self):
        self.sync()
        path = self.project / "AGENTS.md"
        current = path.read_text()
        previous = "".join(line for line in current.splitlines(keepends=True)
                           if "$research-project-question" not in line)
        prefix, suffix = "# Local preamble\n", "\nMore local instructions.\n"
        path.write_bytes((prefix + previous + suffix).replace("\n", "\r\n").encode())
        self.sync("--offline")
        self.assertEqual(path.read_bytes(), (prefix + current + suffix).replace("\n", "\r\n").encode())
        custom = previous.replace("Resume from the", "Start here in the")
        path.write_text(custom)
        self.sync("--offline")
        self.assertEqual(path.read_text(), custom)


if __name__ == "__main__":
    unittest.main()
