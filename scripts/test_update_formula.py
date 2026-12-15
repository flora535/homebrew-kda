#!/usr/bin/env python3
"""Synthetic fixture tests for update_formula.py (stdlib unittest only)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("update_formula.py")
REPO = "flora535/kdbx-ai"

FORMULA_TEMPLATE = """class KdbxAi < Formula
  desc "Local KDBX vault and secure web logins"
  homepage "https://github.com/flora535/kdbx-ai"
  url "https://github.com/flora535/kdbx-ai/releases/download/v{version}/kdbx-ai-{version}-macos-arm64.tar.gz"
  sha256 "{sha}"
  version "{version}"
  depends_on macos: :ventura
  depends_on arch: :arm64

  def install
    libexec.install Dir["*"]
    # Keep Homebrew's metafile relocation from changing the verified payload.
    cp libexec/"README.md", prefix/"README.md"
    bin.install_symlink libexec/"kda"
    bin.install_symlink libexec/"kda" => "kdbx-ai"
  end

  def caveats
    <<~EOS
      Run kda to choose a vault and authorize background unlock.
      Administrator access is requested when activating the protected runtime.
    EOS
  end

  test do
    assert_match "kda {version}", shell_output("#{{bin}}/kda --version")
    assert_match "kda {version}", shell_output("#{{bin}}/kdbx-ai --version")
    assert_match '"ok":true', shell_output("#{{bin}}/kda verify #{{libexec}}")
  end
end
"""

OLD_VERSION = "0.5.1"
OLD_SHA = "35f8e3216c842cb964247e05ef3a6a474eb40d9db44b023665e09cc57df22a04"


def make_formula(version: str = OLD_VERSION, sha: str = OLD_SHA) -> str:
    return FORMULA_TEMPLATE.format(version=version, sha=sha)


def make_release(version: str, digest: str | None = None, **overrides: object) -> dict[str, object]:
    asset_name = f"kdbx-ai-{version}-macos-arm64.tar.gz"
    asset: dict[str, object] = {
        "name": asset_name,
        "browser_download_url": (
            f"https://github.com/{REPO}/releases/download/v{version}/"
            f"{asset_name}"
        ),
    }
    if digest is not None:
        asset["digest"] = f"sha256:{digest}"
    release: dict[str, object] = {
        "tag_name": f"v{version}",
        "draft": False,
        "prerelease": False,
        "html_url": f"https://github.com/{REPO}/releases/tag/v{version}",
        "assets": [asset],
    }
    release.update(overrides)
    return release


class UpdateFormulaTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.release_path = self.root / "release.json"
        self.archive_path = self.root / "archive.tar.gz"
        self.formula_path = self.root / "kdbx-ai.rb"

    def write_inputs(
        self,
        release: object,
        archive: bytes = b"synthetic archive bytes",
        formula: str | None = None,
    ) -> str:
        digest = hashlib.sha256(archive).hexdigest()
        if isinstance(release, dict):
            # Fill default digest if caller did not supply a digest override.
            assets = release.get("assets")
            if (
                isinstance(assets, list)
                and assets
                and isinstance(assets[0], dict)
                and "digest" not in assets[0]
            ):
                assets[0]["digest"] = f"sha256:{digest}"
        self.release_path.write_text(json.dumps(release), encoding="utf-8")
        self.archive_path.write_bytes(archive)
        self.formula_path.write_text(
            make_formula() if formula is None else formula, encoding="utf-8"
        )
        return digest

    def run_cli(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(self.release_path),
                str(self.archive_path),
                str(self.formula_path),
            ],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_upgrade_updates_only_version_url_sha_and_assertions(self) -> None:
        new_version = "0.5.2"
        digest = self.write_inputs(make_release(new_version))
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        updated = self.formula_path.read_text(encoding="utf-8")
        expected = make_formula(new_version, digest)
        self.assertEqual(updated, expected)
        # Confirm unrelated fixture details were preserved.
        self.assertIn('desc "Local KDBX vault and secure web logins"', updated)
        self.assertIn("assert_match '\"ok\":true'", updated)

    def test_idempotent_same_version_same_digest(self) -> None:
        digest = hashlib.sha256(b"synthetic archive bytes").hexdigest()
        formula = make_formula(OLD_VERSION, digest)
        self.write_inputs(make_release(OLD_VERSION), formula=formula)
        before_mtime = self.formula_path.stat().st_mtime_ns
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already at", result.stdout)
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)
        self.assertEqual(self.formula_path.stat().st_mtime_ns, before_mtime)

    def test_same_version_different_digest_rejected_without_change(self) -> None:
        archive = b"different archive bytes"
        formula = make_formula(OLD_VERSION, OLD_SHA)
        self.write_inputs(
            make_release(OLD_VERSION, hashlib.sha256(archive).hexdigest()),
            archive=archive,
            formula=formula,
        )
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to change sha256", result.stderr.lower())
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_downgrade_rejected_without_change(self) -> None:
        formula = make_formula("0.5.2", OLD_SHA)
        self.write_inputs(make_release("0.5.1"), formula=formula)
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("downgrade", result.stderr.lower())
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_archive_digest_mismatch_rejected_without_change(self) -> None:
        formula = make_formula()
        release = make_release("0.5.2", "a" * 64)
        self.write_inputs(release, formula=formula)
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match", result.stderr.lower())
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_invalid_release_metadata_rejected(self) -> None:
        cases = [
            ("draft", make_release("0.5.2") | {"draft": True}),
            ("prerelease", make_release("0.5.2") | {"prerelease": True}),
            ("no_v", make_release("0.5.2") | {"tag_name": "0.5.2"}),
            ("suffix", make_release("0.5.2") | {"tag_name": "v0.5.2-rc.1"}),
            ("leading_zero", make_release("0.5.2") | {"tag_name": "v0.06.0"}),
            ("short", make_release("0.5.2") | {"tag_name": "v0.6"}),
            ("wrong_html", make_release("0.5.2") | {"html_url": "https://example.com"}),
            (
                "missing_asset",
                make_release("0.5.2")
                | {"assets": [{"name": "kdbx-ai-0.5.2-linux-x86_64.tar.gz"}]},
            ),
            (
                "duplicate_asset",
                make_release("0.5.2")
                | {
                    "assets": make_release("0.5.2")["assets"]
                    + make_release("0.5.2")["assets"]
                },
            ),
            (
                "wrong_download_url",
                make_release("0.5.2")
                | {
                    "assets": [
                        {
                            "name": "kdbx-ai-0.5.2-macos-arm64.tar.gz",
                            "browser_download_url": "https://example.com/file.tar.gz",
                        }
                    ]
                },
            ),
            (
                "bad_digest_format",
                make_release("0.5.2")
                | {
                    "assets": [
                        {
                            "name": "kdbx-ai-0.5.2-macos-arm64.tar.gz",
                            "browser_download_url": (
                                f"https://github.com/{REPO}/releases/download/v0.5.2/"
                                "kdbx-ai-0.5.2-macos-arm64.tar.gz"
                            ),
                            "digest": "sha256:XYZ",
                        }
                    ]
                },
            ),
            ("not_object", []),
        ]
        for label, release in cases:
            with self.subTest(label):
                formula = make_formula()
                self.write_inputs(release, formula=formula)
                result = self.run_cli()
                self.assertNotEqual(result.returncode, 0, label)
                self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_malformed_formula_rejected_without_change(self) -> None:
        digest = hashlib.sha256(b"synthetic archive bytes").hexdigest()
        base = make_formula("0.5.1", digest)
        cases = {
            "not_formula": "hello\n",
            "missing_version": base.replace('  version "0.5.1"\n', ""),
            "duplicate_version": base.replace(
                '  version "0.5.1"\n', '  version "0.5.1"\n  version "0.5.1"\n'
            ),
            "bad_url": base.replace(
                "https://github.com/flora535/kdbx-ai/releases/download/v0.5.1/"
                "kdbx-ai-0.5.1-macos-arm64.tar.gz",
                "https://example.com/kdbx-ai-0.5.1-macos-arm64.tar.gz",
            ),
            "bad_sha": base.replace(f'sha256 "{digest}"', 'sha256 "abc"'),
            "mismatched_assertion": base.replace(
                'assert_match "kda 0.5.1", shell_output("#{bin}/kdbx-ai --version")',
                'assert_match "kda 0.4.0", shell_output("#{bin}/kdbx-ai --version")',
            ),
            "missing_assertion": base.replace(
                '    assert_match "kda 0.5.1", shell_output("#{bin}/kda --version")\n',
                "",
            ),
            "missing_end": base.rsplit("end", 1)[0],
        }
        for label, formula in cases.items():
            with self.subTest(label):
                self.write_inputs(make_release("0.5.2", digest), formula=formula)
                result = self.run_cli()
                self.assertNotEqual(result.returncode, 0, label)
                self.assertIn("malformed formula", result.stderr.lower())
                self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_invalid_json_and_missing_archive_do_not_modify_formula(self) -> None:
        formula = make_formula()
        self.formula_path.write_text(formula, encoding="utf-8")
        self.release_path.write_text("{not json", encoding="utf-8")
        self.archive_path.write_bytes(b"x")
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

        self.release_path.write_text(
            json.dumps(make_release("0.5.2", hashlib.sha256(b"x").hexdigest())),
            encoding="utf-8",
        )
        self.archive_path.unlink()
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.formula_path.read_text(encoding="utf-8"), formula)

    def test_usage_error(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
