import json
import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.assurance.nist_800_63_4_models import EvidenceSignal
from src.control_catalog.models import CanonicalControl, ControlRef
from src.control_linking.control_evidence_matrix import build_control_evidence_matrix
from src.control_linking.linking_artifact import SignalToControlLinkingArtifact, LinkingRule, LinkingRuleControl


class TestControlEvidenceMatrix(unittest.TestCase):
    def test_build_matrix(self):
        controls = [
            CanonicalControl(
                canonical_id="x",
                ref=ControlRef(framework="bsi", source_id="OPS.1.1.1.A1", title="Dummy"),
                description="",
                requirements=[],
                expected_evidence_types=[],
                metadata={},
            )
        ]
        linking = SignalToControlLinkingArtifact(
            version="t",
            framework="bsi",
            rules=[LinkingRule(signal_kind="mfa", controls=[LinkingRuleControl(source_id="OPS.1.1.1.A1", rationale="")])],
            metadata={},
        )
        signals = [EvidenceSignal(kind="mfa", present=True, confidence=0.9, source_refs=["doc1"], details={})]

        matrix = build_control_evidence_matrix(controls=controls, signals=signals, linking=linking, min_confidence=0.0)
        self.assertEqual(1, matrix["stats"]["controls_total"])
        self.assertEqual(1, matrix["stats"]["controls_with_evidence"])
        self.assertTrue(matrix["controls"][0]["has_evidence"])
        self.assertEqual(1, len(matrix["controls"][0]["evidence_items"]))


if __name__ == "__main__":
    unittest.main()
