"""Structural packaging test for Version 2 Iteration 6 (prompts/version2-iteration6-spec.md):
Parses every relative require('./...') in electron/main.js and electron/preload.js
(and transitively in any required local module) and asserts every resolved file exists
on disk and is included in electron/package.json build.files so electron-builder never
omits a required module from app.asar.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ELECTRON_DIR = ROOT / "electron"
REQUIRE_RE = re.compile(r"""require\(\s*['"](\.[^'"]+)['"]\s*\)""")


def _collect_local_requires(entry_files: list[str]) -> set[str]:
    """Recursively collect relative module paths (normalized POSIX) required from entry_files."""
    discovered: set[str] = set()
    queue = [ELECTRON_DIR / f for f in entry_files]
    visited: set[Path] = set()

    while queue:
        src = queue.pop(0).resolve()
        if src in visited:
            continue
        visited.add(src)
        text = src.read_text(encoding="utf-8")
        for match in REQUIRE_RE.finditer(text):
            spec = match.group(1)
            base = (src.parent / spec).resolve()
            candidates = [base, base.with_suffix(".js"), base / "index.js"]
            resolved = next((c for c in candidates if c.is_file()), None)
            if resolved is None:
                # Keep unresolved target with .js suffix so assertion reports it clearly
                rel_missing = (src.parent / spec).relative_to(ELECTRON_DIR.resolve()).as_posix()
                if not rel_missing.endswith(".js"):
                    rel_missing += ".js"
                discovered.add(rel_missing)
                continue
            rel = resolved.relative_to(ELECTRON_DIR.resolve()).as_posix()
            discovered.add(rel)
            if resolved not in visited:
                queue.append(resolved)
    return discovered


class TestElectronBuildFilesCompleteness(unittest.TestCase):
    def test_all_local_requires_in_main_and_preload_are_in_build_files(self) -> None:
        pkg = json.loads((ELECTRON_DIR / "package.json").read_text(encoding="utf-8"))
        build = pkg.get("build") or {}
        build_files = set(build.get("files") or [])

        # Entrypoints and metadata must be packed
        for req_base in ("main.js", "preload.js", "package.json"):
            self.assertIn(req_base, build_files, f"{req_base} missing from electron/package.json build.files")

        # Every relative require('./...') from main.js and preload.js (transitively) must exist and be packed
        local_requires = _collect_local_requires(["main.js", "preload.js"])
        self.assertGreaterEqual(len(local_requires), 3, f"Expected >=3 local modules, found {local_requires}")

        missing_from_disk = [m for m in sorted(local_requires) if not (ELECTRON_DIR / m).is_file()]
        self.assertEqual(missing_from_disk, [], f"Required local modules missing on disk: {missing_from_disk}")

        missing_from_asar = [m for m in sorted(local_requires) if m not in build_files]
        self.assertEqual(
            missing_from_asar,
            [],
            f"Required local modules missing from electron/package.json build.files (would crash app.asar): {missing_from_asar}",
        )

        # Icon referenced by win.icon must also be packed
        win_icon = (build.get("win") or {}).get("icon")
        if win_icon:
            self.assertIn(win_icon, build_files, f"win.icon {win_icon!r} missing from build.files")


if __name__ == "__main__":
    unittest.main()
