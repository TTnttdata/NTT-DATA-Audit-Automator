import unittest

from src.ingestion.redaction import redact_text


class TestRedaction(unittest.TestCase):
    def test_redacts_email_phone_iban(self):
        text = "Contact: alice@example.com, +49 170 1234567, IBAN DE12 3456 7890 1234 5678 90."
        redacted = redact_text(text)

        self.assertNotIn("alice@example.com", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)

        self.assertIn("[REDACTED_PHONE]", redacted)
        self.assertIn("[REDACTED_IBAN]", redacted)


if __name__ == "__main__":
    unittest.main()
