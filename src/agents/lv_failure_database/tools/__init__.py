"""Bounded wrappers around the separately maintained lv-failure-db scripts.

Draft isolation is a local workflow safeguard, not a sandbox for untrusted code.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

DEFAULT_REPOSITORY = Path(__file__).resolve().parents[5] / "lv-failure-db"
SCRIPTS = ("build_lv_failure_db.py", "validate_curated.py", "build_site.py")
MARKER = ".lv-database-workspace.json"


class DatabaseTools:
    def __init__(self, repository=None, *, timeout=300):
        self.repository = Path(repository or DEFAULT_REPOSITORY).resolve()
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")
        self.timeout = timeout

    @staticmethod
    def _check_tree(root):
        # Prevent copied data or scripts from retaining links into the live repo.
        for name in ("scripts", "data", "docs"):
            path = root / name
            if path.is_symlink() or any(p.is_symlink() for p in path.rglob("*")):
                raise ValueError(f"Symlinks are not supported in {path}")
        for name in SCRIPTS:
            if not (root / "scripts" / name).is_file():
                raise FileNotFoundError(root / "scripts" / name)
        for name in ("data/lv_failures/lv_failures_orbital_2000_to_end.csv",
                     "data/lv_failures/lv_failures_summary.json",
                     "data/curated/failure_classifications.csv"):
            if not (root / name).is_file():
                raise FileNotFoundError(root / name)

    def _separate(self, workspace):
        root = Path(workspace).resolve()
        if root.is_relative_to(self.repository) or self.repository.is_relative_to(root):
            raise ValueError("Draft workspace must not overlap the database repository")
        return root

    def prepare_workspace(self, workspace):
        """Copy scripts and data into a NEW draft directory; never copy Git state."""
        root = self._separate(workspace)
        self._check_tree(self.repository)
        root.mkdir(parents=True, exist_ok=False)
        for name in ("scripts", "data"):
            shutil.copytree(self.repository / name, root / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        hashes = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for name in ("scripts", "data")
                  for p in sorted((root / name).rglob("*")) if p.is_file()}
        (root / MARKER).write_text(json.dumps({
            "source_repository": str(self.repository),
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "source_sha256": hashes,
            "status": "draft; not human approval",
        }, indent=2) + "\n", encoding="utf-8")
        return root

    def _workspace(self, workspace):
        root = self._separate(workspace)
        manifest = json.loads((root / MARKER).read_text(encoding="utf-8"))
        if manifest.get("source_repository") != str(self.repository):
            raise ValueError("Workspace belongs to a different database repository")
        self._check_tree(root)
        # Execute only the script snapshot prepared by this wrapper.
        for p in (root / "scripts").rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                expected = manifest["source_sha256"].get(p.relative_to(root).as_posix())
                if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
                    raise ValueError(f"Draft script changed: {p.name}")
        return root

    def _run(self, root, script, *args):
        return subprocess.run(
            [sys.executable, "-B", str(root / "scripts" / script), *args],
            cwd=root, check=True, capture_output=True, text=True, timeout=self.timeout,
        )

    def validate_curated(self, workspace=None):
        """Validate canonical records read-only, or validate an isolated draft."""
        root = self.repository if workspace is None else self._workspace(workspace)
        self._check_tree(root)
        return self._run(root, "validate_curated.py")

    def build_database(self, workspace, *, refresh=False, end=None):
        """Build GCAT data in a draft only. May fetch GCAT when cache is absent."""
        args = ["--refresh"] if refresh else []
        if end is not None:
            args.extend(["--end", dt.date.fromisoformat(str(end)).isoformat()])
        return self._run(self._workspace(workspace), "build_lv_failure_db.py", *args)

    def build_site(self, workspace):
        """Validate first, then generate a LOCAL draft preview; never publish."""
        root = self._workspace(workspace)
        self.validate_curated(workspace)
        return self._run(root, "build_site.py")
