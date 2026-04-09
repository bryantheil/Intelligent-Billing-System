import unittest

from src.profiles import load_profile


class TestProfiles(unittest.TestCase):
    def test_load_profile_ups_has_expected_keys(self) -> None:
        profile = load_profile("ups")
        self.assertIsInstance(profile, dict)
        self.assertTrue(profile)
        for key in ("aliases", "patterns", "default_fields"):
            self.assertIn(key, profile)


if __name__ == "__main__":
    unittest.main()
