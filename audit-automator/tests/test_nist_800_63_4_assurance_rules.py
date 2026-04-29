import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.assurance.nist_800_63_4_models import AssuranceTarget, EvidenceSignal
from src.assurance.nist_800_63_4_rules import evaluate_assurance


class TestNist800634AssuranceRules(unittest.TestCase):
    def test_meets_aal2(self):
        target = AssuranceTarget(aal="AAL2")
        signals = [
            EvidenceSignal(kind="mfa", present=True, confidence=0.9),
            EvidenceSignal(kind="session_management", present=True, confidence=0.9),
            EvidenceSignal(kind="risk_assessment", present=True, confidence=0.9),
        ]
        result = evaluate_assurance(target=target, signals=signals)
        self.assertEqual("AAL2", result.achieved_aal)
        self.assertEqual([], result.gaps)

    def test_aal3_missing_phishing_resistant(self):
        target = AssuranceTarget(aal="AAL3")
        signals = [
            EvidenceSignal(kind="mfa", present=True, confidence=0.9),
            EvidenceSignal(kind="hardware_key", present=True, confidence=0.9),
            EvidenceSignal(kind="session_management", present=True, confidence=0.9),
            EvidenceSignal(kind="risk_assessment", present=True, confidence=0.9),
            EvidenceSignal(kind="device_binding", present=True, confidence=0.9),
        ]
        result = evaluate_assurance(target=target, signals=signals)
        self.assertIsNone(result.achieved_aal)
        self.assertTrue(any("Missing evidence kinds" in g for g in result.gaps))

    def test_confidence_threshold_filters_signals(self):
        target = AssuranceTarget(fal="FAL2")
        signals = [
            EvidenceSignal(kind="federation_metadata", present=True, confidence=0.9),
            EvidenceSignal(kind="assertion_protection", present=True, confidence=0.4),  # below threshold
        ]
        result = evaluate_assurance(target=target, signals=signals, min_confidence=0.6)
        self.assertIsNone(result.achieved_fal)
        self.assertTrue(result.gaps)


if __name__ == "__main__":
    unittest.main()
