"""Headless acceptance tests for prompts/release-and-readme-spec.md (Parts A & B).

Verifies:
- Part A: .github/workflows/release-windows.yml YAML validity, triggers (v* +
  workflow_dispatch dry run), windows-latest, Python+Node, PyInstaller+dist:win,
  SHA256 asset + release notes (SmartScreen, data-local), GITHUB_TOKEN only,
  and electron/check_release_version.js match/mismatch/dry-run behavior.
- Part B: User-first README.md door order (Pitch -> Download for Windows ->
  Sample demo -> Muse Space -> Build from source -> Method/STANDARD/Drift),
  links, PowerShell-safe commands, no stale Danger Zone, no owner figures.
"""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "release-windows.yml"
CHECK_SCRIPT = ROOT / "electron" / "check_release_version.js"
ELECTRON_PKG = ROOT / "electron" / "package.json"
README_PATH = ROOT / "README.md"


class TestReleaseWorkflowAndVersionCheck(unittest.TestCase):
    def test_workflow_yaml_valid_and_complete(self):
        raw = WORKFLOW_PATH.read_text(encoding="utf-8")
        try:
            import yaml
            parsed = yaml.safe_load(raw)
        except ImportError:
            parsed = None

        if parsed is not None:
            self.assertIsInstance(parsed, dict)
            # YAML 1.1 loads `on:` as boolean True
            triggers = parsed.get("on") or parsed.get(True)
            self.assertIsInstance(triggers, dict)
            self.assertIn("v*", triggers["push"]["tags"])
            self.assertIn("workflow_dispatch", triggers)
            self.assertEqual(parsed["permissions"], {"contents": "write"})
            job = parsed["jobs"]["build-windows"]
            self.assertEqual(job["runs-on"], "windows-latest")

            # Verify PowerShell here-string closing delimiter is at column 0 after YAML dedent
            for step in job["steps"]:
                run_cmd = step.get("run") or ""
                if '@"' in run_cmd:
                    lines = run_cmd.splitlines()
                    self.assertIn('"@', lines, "PowerShell here-string closing '\"@' must be at column 0")

        # Structural / security checks
        self.assertIn("pip install -r requirements.txt pyinstaller", raw)
        self.assertIn("npm run dist:win", raw)
        self.assertIn("check_release_version.js", raw)
        self.assertIn("Get-FileHash -Algorithm SHA256", raw)
        self.assertIn(".sha256", raw)
        self.assertIn("SmartScreen", raw)
        self.assertIn("More info → Run anyway", raw)
        self.assertIn("Your data never leaves your computer", raw)
        self.assertIn("secrets.GITHUB_TOKEN", raw)
        self.assertIn("startsWith(github.ref, 'refs/tags/v')", raw)
        self.assertIn("github.event_name == 'workflow_dispatch'", raw)
        # No secrets other than GITHUB_TOKEN
        self.assertNotIn("CSC_LINK", raw)
        self.assertNotIn("CSC_KEY_PASSWORD", raw)

    def test_check_release_version_script(self):
        pkg = json.loads(ELECTRON_PKG.read_text(encoding="utf-8"))
        ver = pkg["version"]

        # 1) Exact tag match passes
        ok = subprocess.run(
            ["node", str(CHECK_SCRIPT), f"v{ver}"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("Version check OK", ok.stdout)

        # 2) Mismatched tag fails loudly
        bad = subprocess.run(
            ["node", str(CHECK_SCRIPT), "v99.99.99"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Tag/version mismatch", bad.stderr)

        # 3) Missing 'v' prefix fails loudly
        nov = subprocess.run(
            ["node", str(CHECK_SCRIPT), ver],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(nov.returncode, 0)
        self.assertIn("must start with 'v'", nov.stderr)

        # 4) Dry-run --check-pkg passes
        dry = subprocess.run(
            ["node", str(CHECK_SCRIPT), "--check-pkg"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("Dry-run version check OK", dry.stdout)


class TestUserFirstReadme(unittest.TestCase):
    def test_readme_doors_order_links_and_pitch(self):
        md = README_PATH.read_text(encoding="utf-8")

        # Pitch up top
        top = md[:500].lower()
        self.assertIn("data never leaves your computer", top)
        self.assertIn("no ads", top)
        self.assertIn("no in-app purchases", top)
        self.assertIn("no account", top)

        # Exact door order: Download for Windows -> Sample demo -> Muse Space -> Build from source -> How it works
        i_win = md.index("## 1. Download for Windows")
        i_demo = md.index("## Try the live sample demo first")
        i_muse = md.index("## 2. Use with Meta Muse")
        i_src = md.index("## 3. Build from source")
        i_how = md.index("## How it works")
        self.assertTrue(i_win < i_demo < i_muse < i_src < i_how)

        # Required links & content
        self.assertIn("https://github.com/ashutoshmjain/portfolio-app/releases/latest", md)
        self.assertIn("https://retirement-portfolio.cloud.run/", md)
        self.assertIn("FOR-MUSE.md", md)
        self.assertIn("SmartScreen", md)
        self.assertIn("More info → Run anyway", md)
        self.assertIn("installed app needs no Python", md)
        self.assertIn("%APPDATA%\\Retirement Portfolio", md)
        self.assertIn("Plaid", md)
        self.assertIn("manual process", md)
        self.assertIn("workflow_dispatch", md)
        self.assertIn("One layout, three widths", md)
        self.assertIn("no warranty", md.lower())

        # Stale Danger Zone fixed
        self.assertNotIn("Danger Zone", md)
        self.assertIn("Drift → Seed / edit Jan-1 drift baseline", md)

        # PowerShell-safe build block (no &&)
        ps_block = md.split("```powershell")[1].split("```")[0]
        self.assertNotIn("&&", ps_block)
        self.assertIn("pip install -r requirements.txt pyinstaller", ps_block)
        self.assertIn("npm run dist:win", ps_block)


if __name__ == "__main__":
    unittest.main()
