import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.assurance.pipeline import run_assurance_from_batch


class TestAssurancePipeline(unittest.TestCase):
    def test_run_assurance_from_batch_local(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Make doc with MFA + session signals => should reduce gaps compared to empty.
            (d / "doc.json").write_text(json.dumps({"text": "MFA is enforced. Session timeout 10 minutes."}), encoding="utf-8")

            report = run_assurance_from_batch(
                batch_source="local",
                batch_input=str(d),
                recursive=False,
                min_confidence=0.6,
                target={"aal": "AAL2"},
            )

            self.assertIn("signals", report)
            self.assertIn("assurance_result", report)
            self.assertGreaterEqual(report["extraction"]["docs_processed"], 1)


if __name__ == "__main__":
    unittest.main()
