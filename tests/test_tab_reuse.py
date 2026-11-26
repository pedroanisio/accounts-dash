import unittest

from accounts_dash.domain.errors import Conflict, NotFound
from accounts_dash.usecases.tab_reuse import TabReuse

from .fakes import Clock, FakeBrowser, MemoryHelperLog

ACC = {"id": "a1", "profile": "Default", "url": "https://github.com/org"}
SWITCHED = {"id": "a4", "profile": "Default", "url": "https://site.example/four", "via": "https://id.example/switch?to=4"}


class Tabs(unittest.TestCase):
    def setUp(self):
        self.browser, self.log, self.clock = FakeBrowser(), MemoryHelperLog(), Clock()
        self.timers, self.notes = [], []
        self.tabs = TabReuse(self.browser, self.log, notify=self.notes.append, clock=self.clock,
                             start_timer=lambda seconds, action: self.timers.append((seconds, action)))

    def test_without_the_helper_the_address_forwards_to_the_account(self):
        token = self.tabs.issue(ACC, [ACC])
        self.assertEqual(self.tabs.arrive("a1", token, helper=False), "https://github.com/org")
        self.assertEqual(self.log.profiles, {"Default": False})
        self.assertEqual(self.timers, [])

    def test_with_the_helper_the_tab_waits_and_the_helper_claims_it(self):
        token = self.tabs.issue(ACC, [ACC])
        self.assertIsNone(self.tabs.arrive("a1", token, helper=True))
        self.assertEqual(self.log.profiles, {"Default": True})
        ticket = self.tabs.claim("a1", token, helper=True)
        self.assertEqual((ticket.url, ticket.strict), ("https://github.com/org", False))
        self.timers[0][1]()                         # the timer fires after the claim: nothing to do
        self.assertEqual((self.browser.launched, self.notes), ([], []))

    def test_a_helper_that_does_not_answer_gets_a_new_tab_once(self):
        token = self.tabs.issue(ACC, [ACC])
        self.tabs.arrive("a1", token, helper=True)
        self.tabs.arrive("a1", token, helper=True)  # a reload does not start a second timer
        self.assertEqual([seconds for seconds, _ in self.timers], [3])
        self.timers[0][1]()
        self.assertEqual(self.browser.launched, [("Default", "https://github.com/org", False, False)])
        self.assertEqual(self.notes, ["helper did not answer; opened a new tab"])
        with self.assertRaises(Conflict):           # too late: it would open the account twice
            self.tabs.claim("a1", token, helper=True)

    def test_a_ticket_is_for_one_account_for_a_short_time(self):
        token = self.tabs.issue(ACC, [ACC])
        for account_id, tok in (("other", token), ("a1", "guess"), ("a1", None)):
            with self.assertRaises(NotFound):
                self.tabs.arrive(account_id, tok, helper=False)
        with self.assertRaises(NotFound):           # only the helper may claim
            self.tabs.claim("a1", token, helper=False)
        self.clock.now += 31
        with self.assertRaises(NotFound):
            self.tabs.arrive("a1", token, helper=False)
        self.assertEqual(self.log.profiles, {})

    def test_strict_when_another_account_shares_the_site_and_identity(self):
        same_site = {"id": "a2", "profile": "Default", "url": "https://github.com/other"}
        other_identity = {"id": "a3", "profile": "Profile 1", "url": "https://github.com/"}
        strict = lambda others: self.tabs.claim("a1", self.tabs.issue(ACC, [ACC, *others]), helper=True).strict
        self.assertTrue(strict([same_site]))
        self.assertFalse(strict([other_identity]))

    def test_a_new_tab_starts_at_the_address_the_account_is_opened_through(self):
        # A tab is still compared with the account's own address.
        token = self.tabs.issue(SWITCHED, [SWITCHED])
        self.assertEqual(self.tabs.arrive("a4", token, helper=False), "https://id.example/switch?to=4")
        token = self.tabs.issue(SWITCHED, [SWITCHED])
        self.tabs.arrive("a4", token, helper=True)
        ticket = self.tabs.claim("a4", token, helper=True, knows_start=True)
        self.assertEqual((ticket.url, ticket.start), ("https://site.example/four", "https://id.example/switch?to=4"))
        token = self.tabs.issue(SWITCHED, [SWITCHED])
        self.tabs.arrive("a4", token, helper=True)
        self.timers[-1][1]()                        # the helper did not answer
        self.assertEqual(self.browser.launched, [("Default", "https://id.example/switch?to=4", False, False)])

    def test_a_helper_that_would_load_the_accounts_own_address_gets_a_new_tab_instead(self):
        token = self.tabs.issue(SWITCHED, [SWITCHED])
        self.tabs.arrive("a4", token, helper=True)
        with self.assertRaises(Conflict):           # the helper closes its empty tab on this
            self.tabs.claim("a4", token, helper=True)
        self.assertEqual(self.browser.launched, [("Default", "https://id.example/switch?to=4", False, False)])
        self.assertEqual(self.notes, ["the helper is an older version; opened a new tab"])
        self.timers[-1][1]()                        # and the timer does not open it a second time
        self.assertEqual(len(self.browser.launched), 1)
        # An account without such an address is the same for every helper.
        token = self.tabs.issue(ACC, [ACC])
        self.assertEqual(self.tabs.claim("a1", token, helper=True).start, "https://github.com/org")

    def test_expired_tickets_are_dropped_when_a_new_one_is_issued(self):
        self.tabs.issue(ACC, [ACC])
        self.clock.now += 31
        self.tabs.issue(ACC, [ACC])
        self.assertEqual(len(self.tabs._tickets), 1)
