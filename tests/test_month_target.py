"""Monthly target (working days x 8h) must match the hours the Quixant Hub Monthly Report expects.

The portal values below were read from https://support.quixant.com/admin/MonthlyReport on 20/12/2026.
December 2026 is the case that broke: the portal expects 160h because 21/12 (Patrono di Torrita
Tiberina) is a Monday, while the national calendar alone gave 168h.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from login_time.ui import LoginWindow  # noqa: E402

PORTAL_TARGETS = {
    "December 2024": 160,
    "January 2025": 168, "February 2025": 160, "March 2025": 168, "April 2025": 160,
    "May 2025": 168, "June 2025": 160, "July 2025": 184, "August 2025": 160,
    "September 2025": 176, "October 2025": 184, "November 2025": 160, "December 2025": 160,
    "January 2026": 160, "February 2026": 160, "March 2026": 176, "April 2026": 168,
    "May 2026": 160, "June 2026": 168, "July 2026": 184, "August 2026": 168,
    "September 2026": 176, "October 2026": 176, "November 2026": 168, "December 2026": 160,
}


class MonthTargetTests(unittest.TestCase):
    def window(self):
        return object.__new__(LoginWindow)

    def test_targets_match_the_portal_monthly_report(self):
        window = self.window()
        for month, hours in PORTAL_TARGETS.items():
            with self.subTest(month=month):
                self.assertEqual(window._expected_month_hours(month), hours)

    def test_patron_saint_is_a_holiday(self):
        self.assertIn(date(2026, 12, 21), self.window()._italian_public_holidays(2026))

    def test_extra_off_range_skips_the_patron_saint(self):
        days = self.window()._business_days_between(date(2026, 12, 21), date(2026, 12, 31))
        self.assertEqual(
            days,
            [date(2026, 12, d) for d in (22, 23, 24, 28, 29, 30, 31)],
        )


if __name__ == "__main__":
    unittest.main()
