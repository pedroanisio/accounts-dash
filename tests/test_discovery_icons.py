import unittest

from accounts_dash.domain.errors import NotFound, UserError
from accounts_dash.usecases import accounts, services
from accounts_dash.usecases.discovery import discover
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
            {"profile": "Default", "service": "Wiki", "label": "", "url": "https://wiki.example/", "via": "", "visits": 9, "last_visit": 50},
            {"profile": "Default", "service": "AWS", "label": "", "url": "https://console.aws.amazon.com/", "via": "", "visits": 4, "last_visit": 300},
        ])

    def test_a_profile_whose_history_cannot_be_read_is_listed_not_fatal(self):
        result = discover(MemoryStore(), FakeBrowser(), FakeHistory({"Profile 1": [("github.com", 3, 1)]}, broken=["Default"]))
        self.assertEqual(result["skipped"], [{"profile": "Default", "error": "file is not a database"}])
        self.assertEqual([s["profile"] for s in result["suggestions"]], ["Profile 1"])

    def test_needs_chrome(self):
        with self.assertRaisesRegex(UserError, "Chrome was not found"):
            discover(MemoryStore(), FakeBrowser(available=False), FakeHistory())

    def test_a_service_with_an_account_per_address_is_suggested_once_for_each(self):
        store, browser = MemoryStore(), FakeBrowser()
        one, two = "UC" + "a" * 22, "UC" + "b" * 22
        studio = "https://studio.youtube.com/channel/"
        history = FakeHistory({"Default": [
            ("studio.youtube.com", 6, 10, f"channel/{one}/videos/upload"), ("studio.youtube.com", 4, 30, f"channel/{one}"),
            ("studio.youtube.com", 5, 20, f"channel/{two}/analytics"),
            ("studio.youtube.com", 2, 40, f"channel/UC{'c' * 22}"),            # fewer than 3 visits
            ("studio.youtube.com", 9, 50, "channel/UC"), ("studio.youtube.com", 30, 60, "video/x/edit"),    # no channel's address
        ]})

        def suggested():
            return [(s["service"], s["label"], s["url"], s["visits"], s["last_visit"])
                    for s in discover(store, browser, history)["suggestions"]]
        self.assertEqual(suggested(), [("YouTube Studio", one, studio + one, 10, 30), ("YouTube Studio", two, studio + two, 5, 20)])
        # An account under one of the addresses takes that one away, whatever its service is called, and no other.
        accounts.add_accounts(store, browser, [account(service="My channel", url=studio + one + "/videos")])
        self.assertEqual(suggested(), [("YouTube Studio", two, studio + two, 5, 20)])
        accounts.add_accounts(store, browser, [account(service="YouTube Studio", url=studio + two, profile="Profile 1")])
        self.assertEqual(suggested(), [("YouTube Studio", two, studio + two, 5, 20)])     # that one is another identity's

    def test_a_service_is_suggested_as_a_whole_only_when_none_of_its_addresses_was_found(self):
        store, browser = MemoryStore(), FakeBrowser()
        history = FakeHistory({"Default": [("studio.youtube.com", 30, 60, "video/x/edit"), ("studio.youtube.com", 9, 50, "channel/UC")]})
        self.assertEqual(discover(store, browser, history)["suggestions"], [
            {"profile": "Default", "service": "YouTube Studio", "label": "", "url": "https://studio.youtube.com/", "via": "", "visits": 39, "last_visit": 60},
        ])
        accounts.add_accounts(store, browser, [account(service="youtube studio", url="https://studio.youtube.com/")])
        self.assertEqual(discover(store, browser, history)["suggestions"], [])

    def test_two_services_on_one_host_are_told_apart_by_the_path(self):
        # Jira and Confluence are both on <site>.atlassian.net. Confluence is what is under /wiki there.
        history = FakeHistory({"Default": [
            ("acme.atlassian.net", 40, 100, "jira/software/projects/A/boards/1"), ("home.atlassian.com", 2, 50),
            ("acme.atlassian.net", 7, 90, "wiki/spaces/ENG/overview"), ("acme.atlassian.net", 1, 95, "wiki"),
            ("other.atlassian.net", 3, 80, "wiki/home"), ("acme.atlassian.net", 5, 70, "wikis"),
        ]})
        result = discover(MemoryStore(), FakeBrowser(), history)
        self.assertEqual([(s["service"], s["label"], s["url"], s["visits"]) for s in result["suggestions"]], [
            ("Atlassian", "", "https://home.atlassian.com/", 47),
            ("Confluence", "acme", "https://acme.atlassian.net/wiki", 8),
            ("Confluence", "other", "https://other.atlassian.net/wiki", 3),
        ])

    def test_what_is_suggested_can_be_added_as_it_is(self):
        store, browser = MemoryStore(), FakeBrowser()
        long = ".".join(["x" * 60] * 3)
        history = FakeHistory({"Default": [(long + ".atlassian.net", 3, 1, "wiki"), ("a_b.atlassian.net", 3, 1, "wiki/" + "y" * 3000)]})
        found = discover(store, browser, history)["suggestions"]
        self.assertEqual([(s["label"], s["url"]) for s in found], [
            (long[:80], f"https://{long}.atlassian.net/wiki"), ("a_b", "https://a_b.atlassian.net/wiki")])
        accounts.add_accounts(store, browser, [dict(account(), service=s["service"], label=s["label"], url=s["url"]) for s in found])
        self.assertEqual(discover(store, browser, history)["suggestions"], [])

    def test_a_channel_is_suggested_with_the_address_that_switches_to_it(self):
        store, browser = MemoryStore(), FakeBrowser()
        channel = "UC" + "a" * 22
        history = FakeHistory({"Default": [("studio.youtube.com", 5, 1, f"channel/{channel}"), ("acme.atlassian.net", 5, 1, "wiki")]})
        found = {s["service"]: s for s in discover(store, browser, history)["suggestions"]}
        self.assertEqual(found["YouTube Studio"]["via"],
                         f"https://www.youtube.com/channel_switcher?next=https%3A%2F%2Fstudio.youtube.com%2Fchannel%2F{channel}")
        self.assertEqual(found["Confluence"]["via"], "")
        added = accounts.add_accounts(store, browser, [dict(account(), **{k: s[k] for k in ("service", "label", "url", "via")})
                                                       for s in found.values()])
        self.assertEqual([acc["via"] for acc in added], [s["via"] for s in found.values()])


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
