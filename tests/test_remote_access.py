"""Who may use a dashboard that a tunnel made public: the key, the sessions, and wrong keys."""
import unittest

from accounts_dash.domain.errors import Conflict, UserError
from accounts_dash.usecases.remote_access import CLOSED_SECONDS, MAX_SESSIONS, MAX_WRONG, RemoteAccess

from .fakes import Clock


class Keys(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.remote = RemoteAccess(now=self.clock)

    def wrong(self, key="guess"):
        with self.assertRaises(UserError) as refused:
            self.remote.enter(key)
        return type(refused.exception), str(refused.exception)

    def test_every_server_makes_a_key_of_its_own_that_cannot_be_guessed(self):
        other = RemoteAccess()
        self.assertNotEqual(self.remote.key, other.key)
        self.assertGreaterEqual(len(self.remote.key), 32)
        self.assertRegex(self.remote.key, r"^[A-Za-z0-9_-]+$")      # nothing an address would have to escape

    def test_the_link_carries_the_key_where_no_request_sends_it(self):
        self.assertEqual(self.remote.host, "")
        self.remote.publish("Some-Words.TryCloudflare.com")
        self.assertEqual(self.remote.host, "some-words.trycloudflare.com")
        self.assertEqual(self.remote.link, f"https://some-words.trycloudflare.com/enter#key={self.remote.key}")

    def test_the_key_buys_a_session_and_each_session_is_another(self):
        one, two = self.remote.enter(self.remote.key), self.remote.enter(self.remote.key)
        self.assertNotEqual(one, two)
        self.assertNotIn(self.remote.key, (one, two))
        self.assertTrue(self.remote.allows(one) and self.remote.allows(two))

    def test_what_is_not_a_session(self):
        self.remote.enter(self.remote.key)
        for text in ("", "x", self.remote.key, "ça"):
            self.assertFalse(self.remote.allows(text), text)

    def test_anything_but_the_key_is_refused(self):
        for key in ("", "guess", self.remote.key[:-1], self.remote.key + "x", None, 7, ["x"], "chave não"):
            self.remote = RemoteAccess(now=self.clock)
            self.assertEqual(self.wrong(key), (UserError, "That is not the key."), key)

    def test_a_few_wrong_keys_close_sign_in_for_a_minute_even_to_the_right_one(self):
        for _ in range(MAX_WRONG):
            self.assertEqual(self.wrong(), (UserError, "That is not the key."))
        self.assertEqual(self.wrong(self.remote.key), (Conflict, "Too many wrong keys. Try again in a minute."))
        self.clock.now += CLOSED_SECONDS - 1
        self.assertEqual(self.wrong(self.remote.key)[0], Conflict)
        self.clock.now += 1
        session = self.remote.enter(self.remote.key)
        self.assertTrue(self.remote.allows(session))

    def test_the_right_key_forgets_the_wrong_ones_before_it(self):
        for _ in range(3):
            for _ in range(MAX_WRONG - 1):
                self.wrong()
            self.remote.enter(self.remote.key)

    def test_a_session_given_before_sign_in_closed_goes_on(self):
        session = self.remote.enter(self.remote.key)
        for _ in range(MAX_WRONG):
            self.wrong()
        self.assertTrue(self.remote.allows(session))

    def test_only_the_newest_sessions_are_kept(self):
        sessions = [self.remote.enter(self.remote.key) for _ in range(MAX_SESSIONS + 2)]
        self.assertEqual([self.remote.allows(s) for s in sessions], [False, False] + [True] * MAX_SESSIONS)


if __name__ == "__main__":
    unittest.main()
