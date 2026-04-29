import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.assurance.nist_800_63_4_models import EvidenceSignal
from src.control_linking.signal_to_control_rules import compute_control_coverage, link_signals_to_controls


class TestSignalToControlRules(unittest.TestCase):
    def test_links_mfa_to_nist_ia_2(self):
        signals = [EvidenceSignal(kind="mfa", present=True, confidence=0.9, source_refs=["x"], details={})]
        linked = link_signals_to_controls(signals, target_frameworks={"nist_800_53"})
        self.assertIn("mfa", linked)
        self.assertEqual("IA-2", linked["mfa"][0].source_id)

        cov = compute_control_coverage(linked)
        self.assertIn("nist_800_53", cov["frameworks"])
        self.assertGreaterEqual(cov["frameworks"]["nist_800_53"]["controls_with_evidence"], 1)


if __name__ == "__main__":
    unittest.main()
