"""켜질 때 첫 화면 (config start_page)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dashboard  # noqa: E402


class StartPageTest(unittest.TestCase):
    def test_names_and_numbers(self):
        self.assertEqual(dashboard.start_page(None), dashboard.HOME_PAGE)
        self.assertEqual(dashboard.start_page("home"), dashboard.HOME_PAGE)
        self.assertEqual(dashboard.start_page("agents"), 3)
        self.assertEqual(dashboard.start_page(" Agents "), 3)
        self.assertEqual(dashboard.start_page(1), 1)
        self.assertEqual(dashboard.start_page(5), 5)

    def test_unsupported_falls_back_to_home(self):
        for bad in ("nope", 0, 6, 7, 99, -1, True, 3.0):
            self.assertEqual(dashboard.start_page(bad), dashboard.HOME_PAGE, bad)


if __name__ == "__main__":
    unittest.main()
