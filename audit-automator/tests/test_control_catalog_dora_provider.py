import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.control_catalog.dora_provider import DoraDerivedControlsProvider


class TestDoraDerivedControlsProvider(unittest.TestCase):
    def test_iter_controls_returns_expected_count(self):
        provider = DoraDerivedControlsProvider()
        controls = list(provider.iter_controls())

        # MVP should be small but non-empty
        self.assertGreaterEqual(len(controls), 10)
        self.assertLessEqual(len(controls), 30)

        ids = [c.ref.source_id for c in controls]
        self.assertIn("DORA.GOV.01", ids)
        self.assertIn("DORA.TPR.01", ids)

        c0 = controls[0]
        self.assertEqual("dora", c0.ref.framework)
        self.assertTrue(c0.canonical_id)
        self.assertTrue(isinstance(c0.requirements, list))


if __name__ == "__main__":
    unittest.main()
