import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.update import RELEASE_API_URL, get_update, is_newer_version


class UpdateTests(unittest.TestCase):
    def test_latest_release_comes_from_current_repository_and_strips_tag_prefix(self):
        response = SimpleNamespace(status_code=200, text=json.dumps({"tag_name": "v1.6.5"}))

        with patch("api.update.requests.get", return_value=response) as get:
            self.assertEqual(get_update(), "1.6.5")

        get.assert_called_once_with(RELEASE_API_URL)
        self.assertIn("LangQi99/Fast_Cidaren", RELEASE_API_URL)

    def test_version_comparison_handles_prefix_and_multi_digit_components(self):
        self.assertTrue(is_newer_version("v1.6.10", "1.6.9"))
        self.assertFalse(is_newer_version("v1.6.5", "1.6.5"))
        self.assertFalse(is_newer_version("0", "1.6.5"))


if __name__ == "__main__":
    unittest.main()
