import sys
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from login_time.api_client import ApiResponse, QuixantHubClient  # noqa: E402
from login_time.portal import PortalTickets, find_entry_id, html_to_text, portal_hours, text_to_html  # noqa: E402
from login_time.ui import LoginWindow  # noqa: E402


class HelpersTests(unittest.TestCase):
    def test_portal_hours_formats(self):
        self.assertEqual(portal_hours("1 d 1 h"), 9)
        self.assertEqual(portal_hours("1d"), 8)
        self.assertEqual(portal_hours("8h"), 8)
        self.assertEqual(portal_hours("30 m"), 0.5)
        self.assertEqual(portal_hours("0,5h"), 0.5)
        self.assertIsNone(portal_hours(""))
        self.assertEqual(portal_hours("1 w"), 40)
        self.assertEqual(portal_hours("2 w 1 d 4 h"), 92)
        self.assertEqual(portal_hours("1 w 2 d"), 56)
        self.assertIsNone(portal_hours("1 y"))

    def test_html_text_round_trip(self):
        self.assertEqual(html_to_text("<p>Hi&nbsp;Marco,</p><ul><li>one</li><li>two</li></ul>"), "Hi Marco,\n\n• one\n• two")
        self.assertEqual(text_to_html("a < b\nriga 2\n\nsecondo"), "<p>a &lt; b<br />riga 2</p><p>secondo</p>")

    def test_find_entry_id_skips_claimed_duplicates(self):
        entries = [
            {"Id": "A", "Username": "me@x", "Month": "October 2026", "WorkingTime": "1d", "Reason": "support customer"},
            {"Id": "B", "Username": "me@x", "Month": "October 2026", "WorkingTime": "8h", "Reason": "support  customer"},
            {"Id": "C", "Username": "other@x", "Month": "October 2026", "WorkingTime": "1d", "Reason": "support customer"},
        ]
        args = dict(username="ME@x", month_label="October 2026", hours=8.0, reason="support customer")
        self.assertEqual(find_entry_id(entries, **args), "A")
        self.assertEqual(find_entry_id(entries, exclude_ids={"A"}, **args), "B")
        self.assertEqual(find_entry_id(entries, exclude_ids={"A", "B"}, **args), "")


class PortalTicketsTests(unittest.TestCase):
    def test_create_post_sends_the_page_fields(self):
        client = QuixantHubClient()
        sent = {}

        def fake_query(path, token, query=None):
            if path == "/api/tickets/newguid":
                return ApiResponse(200, {"guid": "6b6b6b01-dd21-42c7-952d-54f6430a3fb0"}, "")
            if path.startswith("/api/tickets/select/"):
                return ApiResponse(200, {"form": {"id_ticket": 3304}}, "")
            raise AssertionError(path)

        def fake_send(method, path, token=None, body=None, content_type=None):
            sent.update(method=method, path=path, body=parse_qs(body.decode()), content_type=content_type)
            return ApiResponse(200, {"id_ticket": 3304, "new_post_uuid": "b0f2", "mail_enqueue": True, "mail_error": ""}, "")

        client.request_query = fake_query
        client._send = fake_send
        with mock.patch("login_time.portal.api_log"):
            result = PortalTickets(client).create_post("tok", "BA8175AA-58CD", "ciao", public=False, time_spent="1h")

        self.assertEqual(sent["path"], "/api/ticket_posts/create")
        self.assertTrue(sent["content_type"].startswith("application/x-www-form-urlencoded"))
        self.assertEqual(sent["body"]["id_ticket"], ["3304"])
        self.assertEqual(sent["body"]["public"], ["false"])
        self.assertEqual(sent["body"]["time_spent"], ["1h"])
        self.assertEqual(sent["body"]["text"], ["<p>ciao</p>"])
        self.assertEqual(result["post_uuid"], "6b6b6b01-dd21-42c7-952d-54f6430a3fb0")


class CompanyGuidTests(unittest.TestCase):
    def test_quixant_is_chosen_not_another_system_company(self):
        client = QuixantHubClient()
        companies = [
            {"uuid": "621893f0-f37a-489e-b50d-cc1ed06e0229", "nome": "Other system", "identifier": "SYS", "system": "True"},
            {"uuid": "81269f55-4d24-4486-9cbf-ad2ce6468733", "nome": "Quixant", "identifier": "QUIX", "system": "True"},
        ]
        client.request_query = lambda *_a, **_k: ApiResponse(200, companies, "")
        with mock.patch("login_time.portal.api_log"):
            self.assertEqual(PortalTickets(client).company_guid("tok"), "81269f55-4d24-4486-9cbf-ad2ce6468733")


class UpdateFlowTests(unittest.TestCase):
    def window_with(self, row, list_entries):
        window = object.__new__(LoginWindow)
        window.work_logs = [row]
        window.credentials = {"username": "me@x", "password": "p"}
        window.ticket_uuid_cache = {}
        window._render_worklogs = lambda: None
        window._toast = lambda *_a, **_k: None
        window._cache_ticket_uuid = lambda *_a: None
        window.api_client = mock.Mock()
        window.sent = []

        def request_json(method, path, token, payload):
            window.sent.append(dict(payload))
            return ApiResponse(200, payload.get("Id", "NEW-ID"), "")

        window.api_client.request_json.side_effect = request_json
        window.api_client.request_query.return_value = ApiResponse(200, list_entries, "")
        return window

    def synced_row(self, **extra):
        row = {
            "ticket": "FABA-33", "entry_type": "work", "month": "October 2026", "log_date": "2026-10-29",
            "working_time": "8h", "comment": "support customer", "work_log": "support customer",
            "api_synced": "true", "api_synced_at": "2026-10-29T14:48:48+01:00",
            "api_ticket_uuid": "BA8175AA-58CD-4C65-A68D-180604210D3C", "api_month_displacement": "0",
            "api_entry_id": "", "api_pending_action": "", "api_prev_values": "", "api_resend_of": "", "api_post_uuid": "",
        }
        row.update(extra)
        return row

    def test_edit_then_sync_updates_the_existing_entry(self):
        portal_entry = {"Id": "0d71e4a4-cfce-4fea-8136-3b895dfbb624", "Username": "me@x", "Month": "October 2026",
                        "WorkingTime": "1d", "Reason": "support customer"}
        row = self.synced_row()
        window = self.window_with(row, [portal_entry])
        with mock.patch("login_time.ui.save_work_logs"), mock.patch("login_time.ui.api_log"):
            window._save_log_edit(0, "6h", "support customer + test", mock.Mock(), mode="update")
            self.assertEqual(row["api_pending_action"], "update")
            self.assertIn("8h", row["api_prev_values"])
            window._sync_row_with_portal("tok", row)

        self.assertEqual(window.sent[-1]["Id"], "0d71e4a4-cfce-4fea-8136-3b895dfbb624")
        self.assertEqual(window.sent[-1]["WorkingTime"], "6h")
        self.assertEqual(row["api_synced"], "true")
        self.assertEqual(row["api_pending_action"], "")
        self.assertEqual(row["api_entry_id"], "0D71E4A4-CFCE-4FEA-8136-3B895DFBB624")

    def test_update_without_portal_match_fails_instead_of_duplicating(self):
        row = self.synced_row(api_pending_action="update", api_synced="")
        window = self.window_with(row, [])
        with mock.patch("login_time.ui.api_log"):
            with self.assertRaises(RuntimeError):
                window._sync_row_with_portal("tok", row)
        self.assertEqual(window.sent, [])


class ImportPostTests(unittest.TestCase):
    POST_UUID = "81b4683e-a8ac-43aa-94f0-be07ae946cb2"

    def window_with(self, rows):
        window = object.__new__(LoginWindow)
        window.work_logs = rows
        window.credentials = {"username": "me@x", "password": "p"}
        window._render_worklogs = lambda: None
        return window

    def post(self, **extra):
        post = {
            "id_ticket_post": 23985, "uuid": self.POST_UUID, "username": "Me@x", "post_date": "2026-11-18T12:00:00",
            "text": "<p>all works&nbsp;fine</p>", "time_spent": "1 h", "public": False,
        }
        post.update(extra)
        return post

    def test_import_adds_a_synced_row_linked_to_the_post(self):
        window = self.window_with([])
        with mock.patch("login_time.ui.save_work_logs") as save:
            row = window._import_portal_post("sftc-14", self.post(), ticket_uuid="4275CCB4", description="keys")

        save.assert_called_once()
        self.assertEqual(
            {k: row[k] for k in ("ticket", "working_time", "log_date", "month", "comment", "api_synced", "api_post_uuid")},
            {
                "ticket": "SFTC-14", "working_time": "1h", "log_date": "2026-11-18", "month": "November 2026",
                "comment": "all works fine", "api_synced": "true", "api_post_uuid": self.POST_UUID.upper(),
            },
        )
        self.assertEqual(window._importable_post_hours(self.post()), "")

    def test_only_my_unlinked_messages_with_hours_are_importable(self):
        window = self.window_with([{"ticket": "SFTC-14", "api_entry_id": "E31CB47C-C613-407D-BAF2-7D7606D674B2"}])
        self.assertEqual(window._importable_post_hours(self.post(time_spent="1 d")), "8h")
        self.assertEqual(window._importable_post_hours(self.post(username="other@x")), "")
        self.assertEqual(window._importable_post_hours(self.post(time_spent="")), "")
        self.assertEqual(window._importable_post_hours(self.post(id_ticket_post=-1)), "")
        self.assertEqual(window._importable_post_hours(self.post(uuid="e31cb47c-c613-407d-baf2-7d7606d674b2")), "")

    def test_similar_unlinked_row_asks_before_importing(self):
        manual = {"ticket": "SFTC-14", "log_date": "2026-11-18", "working_time": "1h", "api_synced": "true", "entry_type": "ticket_synced"}
        window = self.window_with([manual])
        with mock.patch("login_time.ui.messagebox.askyesno", return_value=False) as ask, mock.patch("login_time.ui.save_work_logs") as save:
            self.assertIsNone(window._import_portal_post("SFTC-14", self.post(), ticket_uuid="", description="keys"))
        ask.assert_called_once()
        save.assert_not_called()
        self.assertEqual(window.work_logs, [manual])


class ListPostsSinceTests(unittest.TestCase):
    def test_reads_pages_until_one_reaches_before_the_date(self):
        from datetime import datetime, timezone

        def page(day: int) -> list[dict]:
            return [{"uuid": f"{day}-{n}", "post_date": f"2026-12-{day:02d}T10:00:00"} for n in range(10)]

        portal = PortalTickets(QuixantHubClient())
        pages = {1: page(20), 2: page(10), 3: page(1)[:9] + [{"uuid": "old", "post_date": "2026-11-30T10:00:00"}], 4: page(1)}
        portal.list_posts = mock.Mock(side_effect=lambda _tok, _uuid, number: pages[number])
        posts = portal.list_posts_since("tok", "ABC", datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual(portal.list_posts.call_count, 3)
        self.assertEqual(len(posts), 30)

    def test_short_page_is_the_last_one(self):
        from datetime import datetime, timezone

        portal = PortalTickets(QuixantHubClient())
        portal.list_posts = mock.Mock(return_value=[{"uuid": "a", "post_date": "2026-12-20T10:00:00"}])
        self.assertEqual(len(portal.list_posts_since("tok", "ABC", datetime(2026, 12, 1, tzinfo=timezone.utc))), 1)
        portal.list_posts.assert_called_once()


class CompareTests(unittest.TestCase):
    MONTH = "December 2026"

    def window_with(self, rows):
        window = object.__new__(LoginWindow)
        window.work_logs = rows
        window.credentials = {"username": "me@x", "password": "p"}
        window.ticket_uuid_cache = {"QUIX-737": "UUID-737", "COLR-18": "UUID-18", "SLOC-47": "UUID-47"}
        window.api_client = QuixantHubClient()
        window._render_worklogs = lambda: None
        portal = mock.Mock()
        portal.client = window.api_client
        window._portal_tickets = portal
        return window, portal

    def row(self, ticket, month, hours="4h", **extra):
        row = {"ticket": ticket, "month": month, "working_time": hours, "entry_type": "work", "comment": "work",
               "work_log": "work", "api_synced": "true", "api_entry_id": "", "api_post_uuid": ""}
        row.update(extra)
        return row

    def test_ticket_sets_include_nearby_months_only(self):
        window, _portal = self.window_with([
            self.row("QUIX-737", self.MONTH),
            self.row("COLR-18", "October 2026"),
            self.row("QUIX-737", "November 2026"),
            self.row("SLOC-47", "January 2026"),  # 11 months before: too far
            self.row("OFF", "November 2026", entry_type="off"),
        ])
        self.assertEqual(window._compare_ticket_sets(self.MONTH), (["QUIX-737"], ["COLR-18"]))

    def test_nearby_ticket_with_web_message_is_found_and_importable(self):
        window, portal = self.window_with([
            self.row("QUIX-737", self.MONTH, api_entry_id="E1"),
            self.row("COLR-18", "November 2026"),
            self.row("SLOC-47", "November 2026"),
        ])
        my_entry = {"Id": "E1", "Username": "me@x", "FullName": "Me Myself", "Month": self.MONTH, "WorkingTime": "4h", "Reason": "work"}
        times = {
            "UUID-737": {"working_times": [{"Month": self.MONTH, "FullName": "Me Myself", "WorkingTime": "4h"},
                                           {"Month": self.MONTH, "FullName": "A Colleague", "WorkingTime": "1d"}]},
            "UUID-18": {"working_times": [{"Month": self.MONTH, "FullName": "Me Myself", "WorkingTime": "3h"}]},
            "UUID-47": {"working_times": [{"Month": "November 2026", "FullName": "Me Myself", "WorkingTime": "4h"}]},
        }
        portal.get_times.side_effect = lambda _tok, uuid: times[uuid]
        portal.list_working_hours.side_effect = lambda _tok, uuid: [my_entry] if uuid == "UUID-737" else []
        web_post = {"uuid": "p-web", "id_ticket_post": 5, "username": "Me@x", "post_date": "2026-12-15T08:13:00", "time_spent": "3 h", "text": "<p>hi</p>"}
        other_posts = [
            {"uuid": "p-old", "id_ticket_post": 4, "username": "me@x", "post_date": "2026-11-28T08:00:00", "time_spent": "1 h"},
            {"uuid": "p-col", "id_ticket_post": 6, "username": "col@x", "post_date": "2026-12-14T08:00:00", "time_spent": "2 h"},
            {"uuid": "p-log", "id_ticket_post": -1, "username": "me@x", "post_date": "2026-12-14T08:00:00", "time_spent": "2 h"},
        ]
        portal.list_posts_since.return_value = [web_post] + other_posts

        with mock.patch("login_time.ui.api_log"):
            result = window._collect_portal_comparison(
                "tok", self.MONTH, ["QUIX-737"], ["COLR-18", "SLOC-47"], lambda *_a: None, threading.Event()
            )

        by_ticket = {item["ticket"]: item for item in result["results"]}
        self.assertEqual(sorted(by_ticket), ["COLR-18", "QUIX-737"])  # SLOC-47 has nothing in December
        self.assertEqual(by_ticket["QUIX-737"]["portal_total"], 4)  # the colleague's day is not mine
        self.assertNotIn("month_posts", by_ticket["QUIX-737"])  # aligned: messages not read
        self.assertTrue(by_ticket["COLR-18"]["nearby"])
        self.assertEqual(by_ticket["COLR-18"]["portal_total"], 3)
        self.assertEqual(by_ticket["COLR-18"]["month_posts"], [web_post])
        self.assertEqual(result["nearby_checked"], 2)
        portal.list_working_hours.assert_has_calls([mock.call("tok", "UUID-737"), mock.call("tok", "UUID-18")])
        self.assertEqual(portal.list_working_hours.call_count, 2)  # SLOC-47: get_times only
        self.assertEqual(window._importable_post_hours(web_post), "3h")

        status, kind = window._compare_status(by_ticket["COLR-18"], 0.0, 0.0)
        self.assertEqual(kind, "danger")
        self.assertTrue(status.startswith("Solo sul portale: 3h"))
        self.assertEqual(window._compare_status(by_ticket["COLR-18"], 3.0, 3.0), ("Allineato", "synced"))


if __name__ == "__main__":
    unittest.main()
