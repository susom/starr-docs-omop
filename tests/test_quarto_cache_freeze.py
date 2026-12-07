"""Project-level Quarto execution cache and freeze configuration checks.

Verifies the configuration, gitignore/dockerignore/pre-commit boundaries,
devcontainer credential-free mount safety, deterministic FAQ input generation,
offline-staging isolation, and committed freeze snapshot freshness for
``docs/faq.qmd``.

Run with pytest, or directly inside the dev container::

    python tests/test_quarto_cache_freeze.py
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_site  # noqa: E402


class QuartoCacheFreezeTests(unittest.TestCase):
    def test_project_quarto_execute_enables_cache_and_freeze(self):
        config = yaml.safe_load((ROOT / "docs/_quarto.yml").read_text(encoding="utf-8"))
        execute = config.get("execute", {})
        self.assertIs(execute.get("cache"), True)
        self.assertEqual(execute.get("freeze"), "auto")

    def test_pyproject_declares_jupyter_cache(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        deps = data["project"]["dependencies"]
        self.assertTrue(
            any(re.match(r"^jupyter-cache(?:[<>=!~;\[]|$)", dep) for dep in deps),
            deps,
        )

    def test_ignore_files_cover_caches_and_keep_freeze_artifacts(self):
        root_ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        docs_ignore = (
            (ROOT / "docs/.gitignore").read_text(encoding="utf-8").splitlines()
        )
        docker_ignore = (
            (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        )
        self.assertIn(".jupyter_cache/", root_ignore)
        self.assertIn("*_cache/", root_ignore)
        for ext in ("css", "html", "pdf", "js", "woff"):
            self.assertIn(f"!docs/_freeze/**/*.{ext}", root_ignore)
        self.assertIn("/.jupyter_cache/", docs_ignore)
        self.assertIn("*_cache/", docs_ignore)
        self.assertNotIn("/_freeze/site_libs/", docs_ignore)
        self.assertIn("**/.jupyter_cache", docker_ignore)
        self.assertIn("**/*_cache", docker_ignore)
        self.assertFalse(
            any(
                line.strip()
                in {
                    "_freeze",
                    "_freeze/",
                    "/_freeze",
                    "/_freeze/",
                    "docs/_freeze",
                    "docs/_freeze/",
                    "/_freeze/site_libs/",
                }
                for line in root_ignore + docs_ignore
            )
        )

    def test_git_check_ignore_tracks_freeze_and_ignores_caches(self):
        if not ((ROOT / ".git").exists() and shutil.which("git")):
            self.skipTest("git repository and git CLI required for check-ignore checks")
        for kept_path in (
            "docs/_freeze/faq/execute-results/html.json",
            "docs/_freeze/other/execute-results/html.json",
            "docs/_freeze/faq/figure-html/plot.png",
            "docs/_freeze/faq/figure-html/plot.pdf",
            "docs/_freeze/faq/execute-results/widget.html",
            "docs/_freeze/site_libs/clipboard/clipboard.min.js",
            "docs/_freeze/site_libs/plotly-main/plotly.min.js",
            "docs/_freeze/site_libs/datatables-css/datatables.css",
        ):
            kept = subprocess.run(
                [
                    "git",
                    "-C",
                    str(ROOT),
                    "check-ignore",
                    "--no-index",
                    kept_path,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(kept.returncode, 1, kept.stdout or kept.stderr)
        for ignored_path in (
            ".jupyter_cache/global.db",
            "docs/.jupyter_cache/global.db",
            "docs/faq_cache/html/chunk_1.rdb",
            "docs/faqs/q1_cache/html/chunk_1.rdb",
            "docs/_freeze/.DS_Store",
        ):
            ignored = subprocess.run(
                [
                    "git",
                    "-C",
                    str(ROOT),
                    "check-ignore",
                    "--no-index",
                    ignored_path,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(ignored.returncode, 0, ignored_path)

    def test_pre_commit_excludes_freeze_from_whitespace_fixers(self):
        cfg = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        hooks = {
            hook["id"]: hook for repo in cfg["repos"] for hook in repo.get("hooks", [])
        }
        for hook_id in ("trailing-whitespace", "end-of-file-fixer"):
            pattern = hooks[hook_id].get("exclude", "")
            self.assertTrue(pattern, f"{hook_id} missing exclude pattern")
            self.assertRegex("docs/_freeze/faq/execute-results/html.json", pattern)
            self.assertRegex(
                "docs/_freeze/site_libs/clipboard/clipboard.min.js", pattern
            )
            self.assertNotRegex("docs/faq.qmd", pattern)

    def test_committed_faq_freeze_snapshot_matches_faq_source_and_is_sanitized(self):
        freeze_file = ROOT / "docs/_freeze/faq/execute-results/html.json"
        self.assertTrue(freeze_file.is_file(), f"missing {freeze_file}")
        raw = freeze_file.read_text(encoding="utf-8")
        payload = json.loads(raw)
        expected_hash = hashlib.md5(
            (ROOT / "docs/faq.qmd").read_bytes(), usedforsecurity=False
        ).hexdigest()
        self.assertEqual(payload.get("hash"), expected_hash)
        result = payload.get("result", {})
        self.assertEqual(result.get("engine"), "jupyter")
        markdown = result.get("markdown", "")
        self.assertIn("How do I know which event is represented in each row", markdown)
        self.assertIn("vocabulary_id", markdown)
        self.assertIn("condition_concept_id", markdown)
        self.assertIn("SNOMED", markdown)
        for leak in ("/Users/", "/home/", "/root/", "/tmp/"):
            self.assertNotIn(leak, raw)

    def test_generate_faq_is_deterministic_across_repeated_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "scripts", root / "scripts")
            docs = root / "docs"
            docs.mkdir()
            shutil.copy2(ROOT / "docs/_quarto.yml", docs / "_quarto.yml")
            shutil.copytree(ROOT / "docs/faqs", docs / "faqs")
            outputs = []
            for _ in range(2):
                subprocess.run(
                    [sys.executable, str(root / "scripts/generate_faq.py")],
                    cwd=tmp,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                outputs.append((docs / "faq.qmd").read_bytes())
            self.assertEqual(outputs[0], outputs[1])
            self.assertEqual(outputs[0], (ROOT / "docs/faq.qmd").read_bytes())

    def test_offline_staging_ignores_jupyter_and_knitr_caches(self):
        run = subprocess.run
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "scripts", root / "scripts")
            docs = root / "docs"
            docs.mkdir()
            shutil.copy2(ROOT / "docs/_quarto.yml", docs / "_quarto.yml")
            shutil.copytree(ROOT / "docs/release_notes", docs / "release_notes")
            shutil.copytree(ROOT / "docs/faqs", docs / "faqs")
            shutil.copytree(ROOT / "data/releases", root / "data/releases")
            jupyter_cache = docs / ".jupyter_cache"
            jupyter_cache.mkdir()
            (jupyter_cache / "global.db").write_text("local-cache", encoding="utf-8")
            knitr_cache = docs / "faq_cache" / "html"
            knitr_cache.mkdir(parents=True)
            (knitr_cache / "chunk_1.rdb").write_text("knitr-cache", encoding="utf-8")

            def stub_render(command, *, cwd, check):
                self.assertEqual(command, ["quarto", "render", "--no-execute"])
                self.assertFalse((cwd / ".jupyter_cache").exists())
                self.assertFalse((cwd / "faq_cache").exists())
                for script in (
                    "generate_faq.py",
                    "generate_release_notes.py",
                    "generate_llms_txt.py",
                ):
                    run(
                        [sys.executable, str(cwd.parent / "scripts" / script)],
                        cwd=cwd,
                        check=check,
                        capture_output=True,
                        text=True,
                    )
                (cwd / "_site").mkdir()
                (cwd / "_site/index.html").write_text("ok", encoding="utf-8")

            with mock.patch.object(
                build_site.subprocess, "run", side_effect=stub_render
            ):
                build_site.offline_render(root)
            self.assertTrue((jupyter_cache / "global.db").is_file())
            self.assertTrue((knitr_cache / "chunk_1.rdb").is_file())

    def test_devcontainer_gcloud_mount_supports_credential_free_users(self):
        raw_lines = (
            (ROOT / ".devcontainer/devcontainer.json")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        cleaned = "\n".join(
            line for line in raw_lines if not line.lstrip().startswith("//")
        )
        cfg = json.loads(cleaned)
        init_cmd = cfg.get("initializeCommand", "")
        self.assertIn(".config/gcloud", init_cmd)
        self.assertIn("mkdir -p", init_cmd)
        gcloud_mounts = [
            mount for mount in cfg.get("mounts", []) if ".config/gcloud" in mount
        ]
        self.assertEqual(len(gcloud_mounts), 1, gcloud_mounts)
        self.assertIn("readonly", gcloud_mounts[0])


if __name__ == "__main__":
    unittest.main()
