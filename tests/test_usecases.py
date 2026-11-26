import unittest

from accounts_dash.domain.errors import NotFound, UserError
from accounts_dash.usecases import accounts, groups, identities, services, tags
from accounts_dash.usecases.state import dashboard_state
from accounts_dash.usecases.icons import SiteIcons

from .fakes import (FakeBrowser, FakeIconSource, MemoryHelperLog, MemoryIconCache, MemoryStore, account)


class Case(unittest.TestCase):
    def setUp(self):
        self.store, self.browser = MemoryStore(), FakeBrowser()

    def add(self, *items):
        return accounts.add_accounts(self.store, self.browser, list(items) or [account()])


class Accounts(Case):
    def test_add_gives_each_account_an_id_and_counters(self):
        one, two = self.add(account(), account(service="AWS", url="https://console.aws.amazon.com/"))
        self.assertNotEqual(one["id"], two["id"])
        self.assertEqual((one["groups"], one["tags"], one["last_opened"], one["open_count"]), ([], [], 0, 0))
        self.assertEqual([a["service"] for a in self.store.data["accounts"]], ["GitHub", "AWS"])

    def test_add_is_all_or_nothing(self):
        with self.assertRaises(UserError):
            self.add(account(), account(service=""))
        self.assertEqual(self.store.data["accounts"], [])
        self.assertEqual(self.store.saves, 0)

    def test_update_keeps_what_the_request_does_not_name(self):
        acc = self.add(account(tags=["a"]))[0]
        updated = accounts.update_account(self.store, self.browser, acc["id"], account(label="main"))
        self.assertEqual((updated["label"], updated["tags"], updated["id"]), ("main", ["a"], acc["id"]))

    def test_update_and_delete_of_a_missing_account(self):
        with self.assertRaises(NotFound):
            accounts.update_account(self.store, self.browser, "nope", account())
        with self.assertRaises(NotFound):
            accounts.delete_account(self.store, "nope")

    def test_delete(self):
        acc = self.add()[0]
        accounts.delete_account(self.store, acc["id"])
        self.assertEqual(self.store.data["accounts"], [])

    def test_change_groups_adds_and_removes_and_leaves_the_rest(self):
        g1, g2, g3 = (groups.create_group(self.store, {"name": n})["id"] for n in "abc")
        acc = self.add(account(groups=[g1, g2]))[0]
        changed = accounts.change_groups(self.store, acc["id"], [g3, g3], [g1])
        self.assertEqual(changed["groups"], [g2, g3])
        with self.assertRaises(NotFound):
            accounts.change_groups(self.store, acc["id"], ["gone"], [])
        with self.assertRaisesRegex(UserError, "add must be a list of ids."):
            accounts.change_groups(self.store, acc["id"], "x", [])

    def test_open_launches_in_the_accounts_profile_and_counts_it(self):
        acc = self.add(account(profile="Profile 1"))[0]
        opened = accounts.open_account(self.store, self.browser, acc["id"], new_window=True)
        self.assertEqual(self.browser.launched, [("Profile 1", "https://github.com/", True, False)])
        self.assertEqual(opened["open_count"], 1)
        self.assertGreater(self.store.data["accounts"][0]["last_opened"], 0)

    def test_open_through_the_reuse_link_unless_a_new_window_is_asked_for(self):
        acc = self.add()[0]
        link = lambda acc, everyone: f"go:{acc['id']}:{len(everyone)}"
        accounts.open_account(self.store, self.browser, acc["id"], reuse_link=link)
        accounts.open_account(self.store, self.browser, acc["id"], new_window=True, reuse_link=link)
        self.assertEqual([call[1] for call in self.browser.launched], [f"go:{acc['id']}:1", "https://github.com/"])

    def test_an_account_with_an_address_to_open_through_is_opened_there(self):
        acc = self.add(account(url="https://site.example/four", via="https://id.example/switch?to=4"))[0]
        link = lambda acc, everyone: "go"
        accounts.open_account(self.store, self.browser, acc["id"])
        accounts.open_account(self.store, self.browser, acc["id"], new_window=True, reuse_link=link)
        accounts.open_account(self.store, self.browser, acc["id"], reuse_link=link)     # the ticket carries it
        self.assertEqual([call[1] for call in self.browser.launched], ["https://id.example/switch?to=4"] * 2 + ["go"])

    def test_open_refuses_what_is_not_registered_or_has_lost_its_profile(self):
        with self.assertRaisesRegex(NotFound, "no longer in the registry"):
            accounts.open_account(self.store, self.browser, "nope")
        acc = self.add(account(profile="Profile 1"))[0]
        gone = FakeBrowser(profiles=[self.browser.profiles()[0]])
        with self.assertRaisesRegex(UserError, "Chrome profile “Profile 1” no longer exists"):
            accounts.open_account(self.store, gone, acc["id"])
        self.assertEqual(gone.launched, [])

    def test_a_failed_launch_is_not_counted_as_opened(self):
        acc = self.add()[0]
        with self.assertRaises(UserError):
            accounts.open_account(self.store, FakeBrowser(available=False), acc["id"])
        self.assertEqual(self.store.data["accounts"][0]["open_count"], 0)

    def test_open_profile_only_opens_profiles_chrome_reports(self):
        accounts.open_profile(self.browser, "Default")
        for profile in ("--load-extension=/tmp/x", "", None, 7, ["Default"], {"dir": "Default"}):
            with self.assertRaisesRegex(UserError, "Unknown Chrome profile.", msg=profile):
                accounts.open_profile(self.browser, profile)
        self.assertEqual(self.browser.launched, [("Default", None, False, False)])

    def test_find_matches_every_word_across_what_describes_the_account(self):
        gid = groups.create_group(self.store, {"name": "Client A"})["id"]
        self.add(account(project="atlas", env="prod", tags=["billing"], groups=[gid]),
                 account(service="AWS", url="https://console.aws.amazon.com/", profile="Profile 1"))
        identities.set_short_name(self.store, self.browser, "Profile 1", "Personal")
        find = lambda *words: [a["service"] for a, _p in accounts.find_accounts(self.store, self.browser, words)]
        self.assertEqual(find(), ["GitHub", "AWS"])
        self.assertEqual(find("ATLAS", "prod"), ["GitHub"])
        self.assertEqual(find("client"), ["GitHub"])
        self.assertEqual(find("billing"), ["GitHub"])
        self.assertEqual(find("personal"), ["AWS"])
        self.assertEqual(find("me@example.org"), ["AWS"])
        self.assertEqual(find("github", "aws"), [])


class Groups(Case):
    def test_create_with_members_update_and_delete(self):
        a, b = self.add(account(), account(service="AWS", url="https://console.aws.amazon.com/"))
        group = groups.create_group(self.store, {"name": " Daily ", "accounts": [a["id"]]})
        self.assertEqual(group["name"], "Daily")
        groups.update_group(self.store, group["id"], {"name": "Morning", "accounts": [b["id"]]})
        self.assertEqual([acc["groups"] for acc in self.store.data["accounts"]], [[], [group["id"]]])
        self.assertEqual(self.store.data["groups"], [{"id": group["id"], "name": "Morning"}])
        groups.delete_group(self.store, group["id"])
        self.assertEqual(self.store.data["groups"], [])
        self.assertEqual([acc["groups"] for acc in self.store.data["accounts"]], [[], []])
        with self.assertRaises(NotFound):
            groups.delete_group(self.store, group["id"])

    def test_order_puts_named_groups_first_and_keeps_the_rest_in_place(self):
        ids = {n: groups.create_group(self.store, {"name": n})["id"] for n in "abcd"}
        ordered = groups.order_groups(self.store, [ids["c"], "unknown", ids["a"]])
        self.assertEqual([g["name"] for g in ordered], ["c", "a", "b", "d"])
        with self.assertRaisesRegex(UserError, "ids must be a list of ids."):
            groups.order_groups(self.store, None)


class TagsIdentitiesServices(Case):
    def test_rename_merges_into_an_existing_tag(self):
        self.add(account(tags=["old", "new"]), account(service="AWS", url="https://a.example/", tags=["old"]),
                 account(service="Wiki", url="https://w.example/", tags=["other"]))
        self.assertEqual(tags.rename_tag(self.store, " OLD ", "New"), ("new", 2))
        self.assertEqual([a["tags"] for a in self.store.data["accounts"]], [["new"], ["new"], ["other"]])
        with self.assertRaisesRegex(UserError, "Give the tag a name."):
            tags.rename_tag(self.store, "new", " ")

    def test_remove_tag(self):
        self.add(account(tags=["a", "b"]))
        self.assertEqual(tags.remove_tag(self.store, "A"), 1)
        self.assertEqual(self.store.data["accounts"][0]["tags"], ["b"])

    def test_short_name_set_and_cleared(self):
        self.assertEqual(identities.set_short_name(self.store, self.browser, "Default", " Work  box "), "Work box")
        self.assertEqual(self.store.data["identities"], {"Default": "Work box"})
        identities.set_short_name(self.store, self.browser, "Default", "")
        self.assertEqual(self.store.data["identities"], {})
        for profile in ("Nobody", None, 7, ["Default"], {"dir": "Default"}):
            with self.assertRaisesRegex(UserError, "Unknown Chrome profile.", msg=profile):
                identities.set_short_name(self.store, self.browser, profile, "x")
        self.assertEqual((self.store.data["identities"], self.store.saves), ({}, 2))

    def test_renaming_a_service_renames_it_on_its_accounts(self):
        svc = services.add_service(self.store, {"name": "Wiki", "url": "https://wiki.example/"})
        self.add(account(service="wiki", url="https://wiki.example/"),
                 account(service="Wiki", url="https://wiki.example/team"))
        services.update_service(self.store, svc["id"], {"name": "Handbook", "url": "https://hb.example/"})
        self.assertEqual([(a["service"], a["url"]) for a in self.store.data["accounts"]],
                         [("Handbook", "https://hb.example/"), ("Handbook", "https://wiki.example/team")])
        services.delete_service(self.store, svc["id"])
        self.assertEqual(self.store.data["services"], [])
        self.assertEqual(self.store.data["accounts"][0]["service"], "Handbook")     # accounts keep the name
        with self.assertRaises(NotFound):
            services.delete_service(self.store, svc["id"])


class State(Case):
    def test_everything_the_page_needs(self):
        self.add()
        identities.set_short_name(self.store, self.browser, "Default", "Work")
        log = MemoryHelperLog()
        log.note("Default", True)
        icons = SiteIcons(self.browser, FakeIconSource(), MemoryIconCache())
        state = dashboard_state(self.store, self.browser, log, icons)
        self.assertEqual(list(state), ["profiles", "accounts", "groups", "services", "site_icons", "chrome", "data_file"])
        self.assertEqual([(p["dir"], p["helper"], p["nick"]) for p in state["profiles"]],
                         [("Default", True, "Work"), ("Profile 1", None, "")])
        self.assertEqual((state["chrome"], state["data_file"]), ("Fake", "memory"))
        self.assertEqual(state["services"][0], {"name": "Gmail", "url": "https://mail.google.com/"})
