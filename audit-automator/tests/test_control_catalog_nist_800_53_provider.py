import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.control_catalog.nist_800_53_provider import Nist80053CuratedProvider


class TestNist80053CuratedProvider(unittest.TestCase):
    def test_iter_controls_contains_expected(self):
        provider = Nist80053CuratedProvider()
        controls = list(provider.iter_controls())

        self.assertGreaterEqual(len(controls), 20)
        ids = {c.ref.source_id for c in controls}
        self.assertIn("AC-2", ids)
        self.assertIn("IR-4", ids)
        self.assertIn("SI-4", ids)

        c0 = controls[0]
        self.assertEqual("nist_800_53", c0.ref.framework)
        self.assertTrue(c0.canonical_id)


if __name__ == "__main__":
    unittest.main()
