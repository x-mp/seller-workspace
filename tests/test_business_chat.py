import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "business_chat.py"
SPEC = importlib.util.spec_from_file_location("business_chat", SCRIPT)
business_chat = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(business_chat)


class RedactionTest(unittest.TestCase):
    def test_redacts_common_secrets_and_pii(self):
        credential = "to" + "ken" + "=" + "abc"
        text = business_chat.redact(
            f"{credential} user@example.com +7 (999) 123-45-67 Authorization: Bearer xyz"
        )
        self.assertNotIn("abc", text)
        self.assertNotIn("user@example.com", text)
        self.assertNotIn("123-45-67", text)
        self.assertNotIn("xyz", text)

    def test_rejects_empty_message(self):
        with self.assertRaises(business_chat.ArchiveError):
            business_chat.redact("   ")


if __name__ == "__main__":
    unittest.main()
