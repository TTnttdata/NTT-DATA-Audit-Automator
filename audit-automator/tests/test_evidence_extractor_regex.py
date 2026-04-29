import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.assurance.evidence_extractor_regex import extract_evidence_signals_from_text


class TestEvidenceExtractorRegex(unittest.TestCase):
    def test_extracts_mfa_and_session_management(self):
        text = "We enforce MFA for all users. Session timeout is 15 minutes. Conditional Access is used."
        signals = extract_evidence_signals_from_text(text, source_ref="doc1")
        kinds = {s.kind for s in signals}
        self.assertIn("mfa", kinds)
        self.assertIn("session_management", kinds)
        self.assertIn("risk_assessment", kinds)

    def test_no_false_positive_on_empty(self):
        signals = extract_evidence_signals_from_text("", source_ref="doc2")
        self.assertEqual([], signals)


if __name__ == "__main__":
    unittest.main()
