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

from src.assurance.evidence_batch import extract_signals_local_batch


class TestEvidenceBatch(unittest.TestCase):
    def test_batch_extract_and_dedupe(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.json").write_text(json.dumps({"text": "MFA is enforced. MFA is enforced."}), encoding="utf-8")
            (d / "b.json").write_text(json.dumps({"text": "Session timeout 10 minutes. Conditional Access."}), encoding="utf-8")

            signals, stats = extract_signals_local_batch(input_path=str(d), recursive=False)

            kinds = {s.kind for s in signals}
            self.assertIn("mfa", kinds)
            self.assertIn("session_management", kinds)
            self.assertIn("risk_assessment", kinds)

            self.assertEqual(2, stats["docs_processed"])
            self.assertGreaterEqual(stats["signals_raw"], stats["signals_deduped"])


if __name__ == "__main__":
    unittest.main()
