import unittest

from accounts_dash.domain.errors import UserError
from accounts_dash.usecases import accounts, groups, identities, services, transfer

from .fakes import HOME, WORK, FakeBrowser, MemoryStore, account


def filled():
    store, browser = MemoryStore(), FakeBrowser()
    gid = groups.create_group(store, {"name": "Client A"})["id"]
    services.add_service(store, {"name": "Wiki", "url": "https://wiki.example/"})
    accounts.add_accounts(store, browser, [account(groups=[gid], tags=["x"]),
                                           account(service="Wiki", url="https://wiki.example/", profile="Profile 1")])
    identities.set_short_name(store, browser, "Default", "Work")
    return store, browser


class Export(unittest.TestCase):
    def test_carries_the_identity_email_of_each_account(self):
        store, browser = filled()
        export = transfer.export_data(store, browser)
        self.assertEqual((export["app"], export["format"]), ("accounts-dash", 1))
        self.assertEqual([a["identity"] for a in export["accounts"]], ["work@example.com", "me@example.org"])
        self.assertEqual(export["identities"], [{"profile": "Default", "identity": "work@example.com", "name": "Work"}])
        self.assertTrue(transfer.export_text(export).endswith("}\n"))


class Import(unittest.TestCase):
    def test_round_trip_to_a_machine_with_other_profile_folders(self):
        export = transfer.export_data(*filled())
        there = FakeBrowser(profiles=[dict(WORK, dir="Profile 7"), dict(HOME, dir="Default")])
        store = MemoryStore()
        report = transfer.import_data(store, there, export)
        self.assertEqual(report["accounts"], {"added": 2, "duplicates": 0, "skipped": []})
        self.assertEqual((report["groups"]["added"], report["services"]["added"], report["identities"]["added"]), (1, 1, 1))
        # Matched by email, not by folder name.
        self.assertEqual([a["profile"] for a in store.data["accounts"]], ["Profile 7", "Default"])
        self.assertEqual(store.data["identities"], {"Profile 7": "Work"})
        # Group ids are new here, and the account points at the new one.
        self.assertEqual(store.data["accounts"][0]["groups"], [store.data["groups"][0]["id"]])
        self.assertNotIn("identity", store.data["accounts"][0])

    def test_importing_twice_adds_nothing_the_second_time(self):
        store, browser = filled()
        report = transfer.import_data(store, browser, transfer.export_data(store, browser))
        self.assertEqual((report["accounts"]["added"], report["accounts"]["duplicates"]), (0, 2))
        self.assertEqual((report["groups"], report["services"]), ({"added": 0, "existing": 1}, {"added": 0, "existing": 1}))
        self.assertEqual(len(store.data["accounts"]), 2)

    def test_dry_run_reports_and_changes_nothing(self):
        export = transfer.export_data(*filled())
        store = MemoryStore()
        report = transfer.import_data(store, FakeBrowser(), export, dry_run=True)
        self.assertEqual((report["applied"], report["accounts"]["added"]), (False, 2))
        self.assertNotIn("backup", report)
        self.assertEqual((store.data["accounts"], store.saves, store.backups), ([], 0, []))

    def test_replace_removes_what_is_here_after_keeping_a_copy(self):
        store, browser = filled()
        before = len(store.data["accounts"])
        report = transfer.import_data(store, browser, {"accounts": [account(service="Solo", identity="work@example.com")]}, replace=True)
        self.assertEqual(report["removed"], {"accounts": 2, "groups": 1, "services": 1})
        self.assertEqual(report["backup"], "memory.before-import")
        self.assertEqual(len(store.backups[0]["accounts"]), before)
        self.assertEqual([a["service"] for a in store.data["accounts"]], ["Solo"])
        self.assertEqual(list(report)[-2:], ["backup", "removed"])

    def test_what_cannot_be_imported_is_skipped_with_a_reason(self):
        store = MemoryStore()
        report = transfer.import_data(store, FakeBrowser(), {"accounts": [
            "junk",
            account(identity="nobody@example.net"),
            account(profile="Profile 9"),
            account(url="ftp://x", identity="work@example.com", label="bad url"),
            account(identity="WORK@example.com", created=-5, open_count="many"),
        ]})
        self.assertEqual(report["accounts"]["skipped"], [
            {"title": "?", "reason": "Not an account."},
            {"title": "GitHub", "reason": "No Chrome profile here is signed in as nobody@example.net."},
            {"title": "GitHub", "reason": "Its Chrome profile does not exist here."},
            {"title": "GitHub · bad url", "reason": "URL must start with http:// or https://."},
        ])
        added = store.data["accounts"][0]
        self.assertEqual((added["profile"], added["open_count"]), ("Default", 0))
        self.assertGreater(added["created"], 0)

    def test_a_profile_that_is_not_text_skips_the_entry_and_not_the_whole_file(self):
        store = MemoryStore()
        report = transfer.import_data(store, FakeBrowser(), {
            "accounts": [account(profile=["Default"], label="list"), account(profile={"dir": "Default"}, label="object"),
                         account(profile=7, identity="work@example.com", label="by email"), account(label="good")],
            "identities": [{"profile": ["Default"], "name": "Listed"}, {"profile": "Profile 1", "name": "Home"}]})
        self.assertEqual(report["accounts"]["skipped"], [
            {"title": "GitHub · list", "reason": "Its Chrome profile does not exist here."},
            {"title": "GitHub · object", "reason": "Its Chrome profile does not exist here."},
        ])
        # The email decides when there is one; the profile in the file is then only a hint.
        self.assertEqual([(a["label"], a["profile"]) for a in store.data["accounts"]], [("by email", "Default"), ("good", "Default")])
        self.assertEqual(store.data["identities"], {"Profile 1": "Home"})

    def test_a_short_name_set_here_is_kept_unless_replacing(self):
        store, browser = filled()
        incoming = {"accounts": [], "identities": [{"identity": "work@example.com", "name": "Office"}]}
        self.assertEqual(transfer.import_data(store, browser, incoming)["identities"], {"added": 0, "existing": 1})
        self.assertEqual(store.data["identities"]["Default"], "Work")
        self.assertEqual(transfer.import_data(store, browser, incoming, replace=True)["identities"], {"added": 1, "existing": 0})
        self.assertEqual(store.data["identities"]["Default"], "Office")

    def test_files_that_are_not_exports(self):
        store, browser = MemoryStore(), FakeBrowser()
        for incoming, message in [([], "no list of accounts"), ({"accounts": {}}, "no list of accounts"),
                                  ({"accounts": [], "groups": {}}, "groups and services must be lists"),
                                  ({"accounts": [{}] * 5001}, "more than 5000 accounts")]:
            with self.subTest(message=message), self.assertRaisesRegex(UserError, message):
                transfer.import_data(store, browser, incoming)
        self.assertEqual(store.saves, 0)
