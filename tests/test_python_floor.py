"""The Python 3.14 floor in Model B's tool scripts (CR-MDB-064 §S6).

- ``TomllibFallbackRemovedTest`` — ``scripts/skill-release-gate.py``, ``scripts/rust-crate-map.py``
  and ``scripts/rust-dead-scan.py``, each loaded where ``tomllib`` cannot be imported (with a
  stand-in ``tomli`` planted for the first), fail on the ``tomllib`` import itself instead of
  degrading through a fallback.

Stdlib only.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"


#: Loads a script as a module where ``tomllib`` cannot be imported. ``argv[1]`` = the script;
#: ``argv[2] == "tomli"`` also plants a stand-in ``tomli`` (so a ``tomli`` fallback would load).
_LOAD_WITHOUT_TOMLLIB = (
    "import importlib.util, sys, types\n"
    "sys.modules['tomllib'] = None\n"
    "if sys.argv[2] == 'tomli':\n"
    "    sys.modules['tomli'] = types.ModuleType('tomli')\n"
    "spec = importlib.util.spec_from_file_location('floor_probe', sys.argv[1])\n"
    "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n"
    "print('loaded')\n"
)
_TOMLLIB_IMPORT_ERROR = re.compile(r"(?:ModuleNotFoundError|ImportError): .*tomllib")


class TomllibFallbackRemovedTest(unittest.TestCase):
    """§S6 — the ``< 3.11`` import fallbacks are gone from the three tool scripts."""

    maxDiff = None

    def test_a_script_without_tomllib_fails_to_load_instead_of_degrading(self):
        # skill-release-gate.py is loaded with a stand-in `tomli`, so its fallback (were it kept)
        # loads it; the rust scripts' fallback set `tomllib = None` and loaded silently.
        for name, plant in (("skill-release-gate.py", "tomli"),
                            ("rust-crate-map.py", "-"), ("rust-dead-scan.py", "-")):
            with self.subTest(script=name):
                result = subprocess.run(
                    [sys.executable, "-c", _LOAD_WITHOUT_TOMLLIB, str(SCRIPTS / name), plant],
                    capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                    cwd=REPO_ROOT,
                )
                self.assertNotIn("loaded", result.stdout,
                                 f"§S6: scripts/{name} loaded without tomllib — a fallback is kept")
                self.assertNotEqual(result.returncode, 0)
                self.assertRegex(result.stderr, _TOMLLIB_IMPORT_ERROR,
                                 f"§S6: scripts/{name} must fail on the tomllib import itself")


if __name__ == "__main__":
    unittest.main()
