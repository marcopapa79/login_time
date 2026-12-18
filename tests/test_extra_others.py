"""Extra Hours of the portal "Others" tab (Internal Meeting, Training, ...): same /api/extrahours/add
flow as Extra Off, with the Clockify task of the category."""

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from login_time.ui import OTHERS_TICKET, LoginWindow  # noqa: E402

GUID = "528b9d16-e47b-431d-b066-3f683d23002f"


def others_row(**extra):
    row = {
        "ticket": OTHERS_TICKET,
        "month": "December 2026",
        "working_time": "4h",
        "entry_type": "others",
        "off_type": "Internal Meeting",
        "log_date": "2026-12-18",
        "comment": "Internal Meeting",
        "work_log": "Internal Meeting",
        "description": "Internal Meeting",
        "api_synced": "",
        "api_synced_at": "",
    }
    row.update(extra)
    return row


class OthersPayloadTests(unittest.TestCase):
    def window(self):
        window = object.__new__(LoginWindow)
        window._request_extra_hours_guid = lambda _token: GUID
        return window

    def test_internal_meeting_payload_uses_its_clockify_task(self):
        payload = self.window()._build_extra_hours_payload_for_row(others_row(comment="weekly sync"), "token")
        self.assertEqual(
            payload,
            {
                "uuid": GUID,
                "id_clockify_task": "64e6345e97f5910c716e1a16",
                "hours": 4,
                "log_date_start": "18/12/2026",
                "log_date_end": "18/12/2026",
                "description": "weekly sync",
            },
        )

    def test_training_category(self):
        payload = self.window()._build_extra_hours_payload_for_row(others_row(off_type="Training", working_time="1.5h"), "token")
        self.assertEqual(payload["id_clockify_task"], "64e6348866b77570d7511303")
        self.assertEqual(payload["hours"], 1.5)

    def test_missing_category_falls_back_to_internal_meeting(self):
        payload = self.window()._build_extra_hours_payload_for_row(others_row(off_type="", description=""), "token")
        self.assertEqual(payload["id_clockify_task"], "64e6345e97f5910c716e1a16")

    def test_unknown_category_stops_before_asking_a_guid(self):
        window = self.window()
        window._request_extra_hours_guid = mock.Mock(return_value=GUID)
        with self.assertRaises(RuntimeError):
            window._build_extra_hours_payload_for_row(others_row(off_type="Coffee break"), "token")
        window._request_extra_hours_guid.assert_not_called()


class OthersSyncTests(unittest.TestCase):
    def test_row_is_sent_with_extrahours_add_and_marked_synced(self):
        window = object.__new__(LoginWindow)
        window._request_extra_hours_guid = lambda _token: GUID
        window.api_client = mock.Mock()
        row = others_row()

        with mock.patch("login_time.ui.api_log"):
            window._sync_row_with_portal("token", row)

        method, path, token, payload = window.api_client.request_json.call_args.args
        self.assertEqual((method, path, token), ("POST", "/api/extrahours/add", "token"))
        self.assertEqual(payload["id_clockify_task"], "64e6345e97f5910c716e1a16")
        self.assertEqual(row["api_synced"], "true")
        self.assertEqual(row["api_entry_id"], GUID)

    def test_locked_answer_means_already_there(self):
        window = object.__new__(LoginWindow)
        window._build_extra_hours_payload_for_row = lambda _row, _token: {}
        window.api_client = mock.Mock()
        window.api_client.request_json.side_effect = RuntimeError("This entry is locked")
        row = others_row()
        self.assertTrue(window._sync_extra_hours_row("token", row))
        self.assertEqual(row["api_synced"], "true")


class OthersRowsTests(unittest.TestCase):
    def window(self, rows=None):
        window = object.__new__(LoginWindow)
        window.work_logs = list(rows or [])
        window._render_worklogs = lambda: None
        window._find_ticket_description = lambda _code: ""
        window._expected_month_hours = lambda _month: 160.0
        return window

    def test_append_creates_others_row(self):
        window = self.window()
        with mock.patch("login_time.ui.save_work_logs"):
            saved = window._append_worklog_entry_with_status(
                "ignored",
                "4h",
                "Internal Meeting",
                "Internal Meeting",
                api_synced=True,
                api_synced_at="2026-12-18T12:00:00+01:00",
                entry_type="others",
                off_type="Internal Meeting",
                log_date=date(2026, 12, 18),
                render=False,
            )
        self.assertTrue(saved)
        row = window.work_logs[0]
        self.assertEqual(row["ticket"], OTHERS_TICKET)
        self.assertEqual(row["entry_type"], "others")
        self.assertEqual(row["off_type"], "Internal Meeting")
        self.assertEqual(row["month"], "December 2026")
        self.assertEqual(row["api_synced"], "true")

    def test_others_count_as_work_not_as_absence(self):
        window = self.window(
            [
                others_row(api_synced="true"),
                {"ticket": "OFF", "month": "December 2026", "working_time": "8h", "entry_type": "off", "api_synced": "true"},
                {"ticket": "QUIX-1", "month": "December 2026", "working_time": "2h", "entry_type": "work", "api_synced": ""},
            ]
        )
        summary = window._compute_month_summary("December 2026")
        self.assertEqual(summary["local_total"], 14)
        self.assertEqual(summary["off_total"], 8)
        self.assertEqual(summary["work_total"], 6)
        self.assertEqual(summary["synced_total"], 12)

    def test_synced_others_row_is_handled_like_extra_off(self):
        window = self.window()
        self.assertEqual(window._portal_entry_kind(others_row(api_synced="true")), "off")
        self.assertEqual(window._portal_entry_kind(others_row()), "")
        self.assertTrue(window._is_extra_hours_entry(others_row()))
        self.assertFalse(window._is_off_entry(others_row()))

    def test_compare_skips_others(self):
        window = self.window([others_row(), {"ticket": "QUIX-1", "month": "December 2026", "entry_type": "work"}])
        self.assertEqual(window._compare_ticket_sets("December 2026"), (["QUIX-1"], []))


if __name__ == "__main__":
    unittest.main()
