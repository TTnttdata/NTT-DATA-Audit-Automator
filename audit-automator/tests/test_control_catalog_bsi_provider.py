import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.control_catalog.bsi_oscal_provider import BsiOscalProvider


class TestBsiOscalProvider(unittest.TestCase):
    def test_iter_controls_returns_some_controls(self):
        provider = BsiOscalProvider()
        controls = list(provider.iter_controls())

        # Sanity: catalog should not be empty
        self.assertGreater(len(controls), 100)

        # Spot-check a few fields
        c0 = controls[0]
        self.assertEqual("bsi", c0.ref.framework)
        self.assertTrue(c0.ref.source_id)
        self.assertTrue(c0.canonical_id)
        self.assertIsNotNone(c0.metadata.get("level"))


if __name__ == "__main__":
    unittest.main()
