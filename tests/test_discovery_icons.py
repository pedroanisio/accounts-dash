import unittest

from accounts_dash.domain.errors import NotFound, UserError
from accounts_dash.usecases import accounts, services
from accounts_dash.usecases.discovery import discover, host_index
from accounts_dash.usecases.icons import SiteIcons

from .fakes import Clock, FakeBrowser, FakeHistory, FakeIconSource, MemoryIconCache, MemoryStore, account


class Discovery(unittest.TestCase):
    def test_suggests_services_visited_often_and_not_registered(self):
        store, browser = MemoryStore(), FakeBrowser()
        accounts.add_accounts(store, browser, [account()])     # GitHub in Default is already here
        services.add_service(store, {"name": "Wiki", "url": "https://wiki.example/"})
        history = FakeHistory({
            "Default": [("github.com", 50, 100), ("eu.console.aws.amazon.com", 2, 300),
                        ("console.aws.amazon.com", 2, 200), ("wiki.example", 9, 50), ("unknown.example", 99, 1)],
            "Profile 1": [("github.com", 2, 10)],               # fewer than 3 visits
        })
        result = discover(store, browser, history)
        self.assertEqual(result["skipped"], [])
        self.assertEqual(result["suggestions"], [
            {"profile": "Default", "service": "Wiki", "url": "https://wiki.example/", "visits": 9, "last_visit": 50},
            {"profile": "Default", "service": "AWS", "url": "https://console.aws.amazon.com/", "visits": 4, "last_visit": 300},
        ])

    def test_a_profile_whose_history_cannot_be_read_is_listed_not_fatal(self):
        result = discover(MemoryStore(), FakeBrowser(), FakeHistory({"Profile 1": [("github.com", 3, 1)]}, broken=["Default"]))
        self.assertEqual(result["skipped"], [{"profile": "Default", "error": "file is not a database"}])
        self.assertEqual([s["profile"] for s in result["suggestions"]], ["Profile 1"])

    def test_needs_chrome(self):
        with self.assertRaisesRegex(UserError, "Chrome was not found"):
            discover(MemoryStore(), FakeBrowser(available=False), FakeHistory())

    def test_a_site_shared_by_two_built_ins_is_suggested_as_the_one_that_names_its_host(self):
        # Jira and Confluence are both on <site>.atlassian.net, and a visit only says which host it was.
        history = FakeHistory({"Default": [("acme.atlassian.net", 40, 100), ("home.atlassian.com", 2, 50)]})
        result = discover(MemoryStore(), FakeBrowser(), history)
        self.assertEqual(result["suggestions"], [
            {"profile": "Default", "service": "Atlassian", "url": "https://home.atlassian.com/", "visits": 42, "last_visit": 100},
        ])

    def test_a_built_in_keeps_its_host(self):
        exact, suffix = host_index([("One", "", ["a.example", ".s.example"]), ("Two", "", ["a.example", ""])])
        self.assertEqual((exact, suffix), ({"a.example": "One"}, [(".s.example", "One")]))


class Icons(unittest.TestCase):
    SERVICES = [("Wiki", "https://wiki.example/", ["wiki.example"]), ("Docs", "https://docs.example/", ["docs.example"])]

    def setUp(self):
        self.clock, self.cache = Clock(), MemoryIconCache()
        self.source = FakeIconSource({"Profile 1": {"wiki.example": b"png"}}, broken=["Default"])
        self.icons = SiteIcons(FakeBrowser(), self.source, self.cache, retry_seconds=900, clock=self.clock)

    def test_found_icons_are_cached_and_an_unreadable_profile_is_passed_over(self):
        self.assertEqual(self.icons.available(self.SERVICES, []), ["wiki.example"])
        self.assertEqual(self.cache.files, {"wiki.example": b"png"})
        self.assertEqual(self.icons.picture("wiki.example"), b"png")

    def test_a_missing_icon_is_looked_for_again_only_after_a_while(self):
        self.icons.available(self.SERVICES, [])
        asked = len(self.source.asked)
        self.icons.available(self.SERVICES, [])
        self.assertEqual(len(self.source.asked), asked)             # nothing new to look for yet
        self.clock.now += 901
        self.icons.available(self.SERVICES, [])
        self.assertEqual(self.source.asked[-1], ("Profile 1", ["docs.example"]))

    def test_nothing_is_looked_for_without_chrome(self):
        icons = SiteIcons(FakeBrowser(available=False), self.source, self.cache)
        self.assertEqual(icons.available(self.SERVICES, []), [])
        self.assertEqual(self.source.asked, [])

    def test_picture_checks_the_name_before_looking(self):
        self.cache.files["../../secret"] = b"never"
        for host in ("../../secret", "missing.example", ""):
            with self.assertRaisesRegex(NotFound, "No icon for this site."):
                self.icons.picture(host)
