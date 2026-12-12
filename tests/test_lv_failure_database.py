"""Offline wrapper tests; no sibling checkout or scientific dependencies required."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src.agents.lv_failure_database import DatabaseTools, LVFailureDatabaseAgent
from src.agents.lv_failure_database.tools import DEFAULT_REPOSITORY, MARKER


class DatabaseRoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "source repository"
        for directory in ["scripts", "data/lv_failures", "data/curated", "docs/data"]:
            (self.repo / directory).mkdir(parents=True)
        (self.repo / "scripts/build_lv_failure_db.py").write_text(
            "from pathlib import Path\n"
            "Path('data/lv_failures/lv_failures_summary.json').write_text('{}')\n"
            "print('built')\n")
        (self.repo / "scripts/validate_curated.py").write_text(
            "from pathlib import Path\nimport sys\n"
            "sys.exit(1 if 'invalid' in Path('data/curated/failure_classifications.csv').read_text() else 0)\n")
        (self.repo / "scripts/build_site.py").write_text(
            "from pathlib import Path\n"
            "Path('docs/data').mkdir(parents=True, exist_ok=True)\n"
            "Path('docs/data/failures.json').write_text('[]')\nprint('preview')\n")
        (self.repo / "data/lv_failures/lv_failures_orbital_2000_to_end.csv").write_text("case_id\ncase-1\n")
        (self.repo / "data/lv_failures/lv_failures_summary.json").write_text('{"original": true}')
        (self.repo / "data/curated/failure_classifications.csv").write_text("case_id\ncase-1\n")
        (self.repo / "docs/data/failures.json").write_text('["live"]')
        self.tools = DatabaseTools(self.repo)
        self.workspace = self.root / "draft workspace"

    def snapshot(self):
        return {str(p.relative_to(self.repo)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.repo.rglob('*') if p.is_file()}

    def test_canonical_package_and_explicit_guidance(self):
        import src.agents.lv_failure_database as package
        self.assertEqual(Path(package.__file__).parent.name, "lv_failure_database")
        prompt = LVFailureDatabaseAgent(self.repo).system_prompt()
        for heading in ["Shared agent policy", "LV failure database role",
                        "Database evidence and review policy", "Source-backed LV failure taxonomy"]:
            self.assertIn(heading, prompt)
        self.assertFalse(hasattr(self.tools, "publish"))
        expected = Path(__file__).resolve().parents[2] / "lv-failure-db"
        self.assertEqual(DEFAULT_REPOSITORY, expected)

    def test_validate_source_is_read_only(self):
        before = self.snapshot()
        self.assertEqual(self.tools.validate_curated().returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_draft_builds_preserve_source_and_record_provenance(self):
        before = self.snapshot()
        (self.repo / ".git").mkdir()
        draft = self.tools.prepare_workspace(self.workspace)
        self.assertFalse((draft / ".git").exists())
        self.assertFalse((draft / "docs").exists())
        manifest = json.loads((draft / MARKER).read_text())
        self.assertEqual(manifest["source_repository"], str(self.repo.resolve()))
        self.assertEqual(manifest["source_sha256"]["scripts/build_site.py"],
                         before["scripts/build_site.py"])
        self.tools.build_database(draft, end="2024-07-12")
        self.tools.build_site(draft)
        self.assertEqual((draft / "docs/data/failures.json").read_text(), "[]")
        self.assertEqual(self.snapshot(), before)

    def test_workspace_cannot_overlap_source_or_overwrite_existing(self):
        for path in [self.repo, self.repo / "draft", self.root]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.tools.prepare_workspace(path)
        self.workspace.mkdir()
        with self.assertRaises(FileExistsError):
            self.tools.prepare_workspace(self.workspace)

    def test_builds_require_prepared_workspace(self):
        with self.assertRaises(ValueError):
            self.tools.build_database(self.repo)
        with self.assertRaises(FileNotFoundError):
            self.tools.build_site(self.workspace)

    def test_missing_script_blocks_before_workspace_creation(self):
        (self.repo / "scripts/build_site.py").unlink()
        with self.assertRaises(FileNotFoundError):
            self.tools.prepare_workspace(self.workspace)
        self.assertFalse(self.workspace.exists())

    def test_validation_failure_blocks_preview(self):
        self.tools.prepare_workspace(self.workspace)
        (self.workspace / "data/curated/failure_classifications.csv").write_text("invalid")
        with self.assertRaises(subprocess.CalledProcessError):
            self.tools.build_site(self.workspace)
        self.assertFalse((self.workspace / "docs").exists())

    def test_modified_script_and_wrong_origin_block(self):
        self.tools.prepare_workspace(self.workspace)
        with self.assertRaises(ValueError):
            DatabaseTools(self.root / "other").build_site(self.workspace)
        (self.workspace / "scripts/build_site.py").write_text("print('changed')")
        with self.assertRaisesRegex(ValueError, "Draft script changed"):
            self.tools.build_site(self.workspace)

    def test_symlinks_in_source_or_draft_block(self):
        self.tools.prepare_workspace(self.workspace)
        (self.workspace / "docs").symlink_to(self.repo / "docs", target_is_directory=True)
        with self.assertRaises(ValueError):
            self.tools.build_site(self.workspace)
        (self.repo / "data/link").symlink_to(self.repo / "data/curated")
        with self.assertRaises(ValueError):
            self.tools.prepare_workspace(self.root / "second draft")

    def test_build_arguments_timeout_and_no_shell(self):
        self.tools.prepare_workspace(self.workspace)
        with patch("src.agents.lv_failure_database.tools.subprocess.run") as run:
            self.tools.build_database(self.workspace, refresh=True, end="2024-07-12")
        args, kwargs = run.call_args
        self.assertEqual(args[0][-3:], ["--refresh", "--end", "2024-07-12"])
        self.assertEqual(args[0][:2], [sys.executable, "-B"])
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["timeout"], 300)
        self.assertNotIn("shell", kwargs)
        with self.assertRaises(ValueError):
            self.tools.build_database(self.workspace, end="not-a-date")

    def test_timeout_propagates_without_retry(self):
        with patch("src.agents.lv_failure_database.tools.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("validate", 1)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                self.tools.validate_curated()
        self.assertEqual(run.call_count, 1)
        for timeout in [0, -1, float("inf"), float("nan")]:
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                DatabaseTools(self.repo, timeout=timeout)

    def test_cli_and_import_work_without_scientific_libraries(self):
        code = "from src.agents.lv_failure_database import LVFailureDatabaseAgent; import sys; assert 'numpy' not in sys.modules; assert 'scipy' not in sys.modules"
        subprocess.run([sys.executable, "-c", code], check=True)
        result = subprocess.run([sys.executable, "-m", "src.agents.lv_failure_database",
                                 "--repository", str(self.repo), "validate"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
