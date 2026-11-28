import json
import unittest

from accounts_dash.domain import hosts, icons, registry, validation
from accounts_dash.domain.catalog import BUILTIN_SERVICES, SWITCHERS, all_services, switcher
from accounts_dash.domain.matching import ServiceIndex
from accounts_dash.domain.errors import UserError

from .fakes import FILLED, HOME, WORK, account, stored

PROFILES = [WORK, HOME]


class CleanAccount(unittest.TestCase):
    def test_trims_text_and_lowers_the_environment(self):
        acc = validation.clean_account(account(service="  GitHub ", env="PROD", label=" main "), PROFILES)
        self.assertEqual((acc["service"], acc["env"], acc["label"]), ("GitHub", "prod", "main"))
        self.assertEqual(acc["notes"], "")
        self.assertNotIn("groups", acc)     # only set when the request names them
        self.assertNotIn("tags", acc)

    def test_rejections(self):
        cases = [
            ("not an object", "Expected an account object."),
            (account(service=" "), "Service is required."),
            (account(service=7), "service must be text."),
            (account(label="x" * 81), "label is longer than 80 characters."),
            (account(profile="Nobody"), "Pick one of the Chrome profiles as the identity."),
            (account(url="javascript:alert(1)"), "URL must start with http:// or https://."),
            (account(url="file:///etc/passwd"), "URL must start with http:// or https://."),
            (account(url="https://"), "URL must start with http:// or https://."),
            (account(url="http://["), "URL must start with http:// or https://."),       # urlsplit raises on this one
            (account(url="--load-extension=/tmp/x"), "URL must start with http:// or https://."),
            (account(via="--load-extension=/tmp/x"), "The address to open through must start with http:// or https://."),
            (account(via="https://x.example/" + "y" * 2000), "via is longer than 2000 characters."),
            (account(switch_to="x" * 81), "switch_to is longer than 80 characters."),
            (account(switch_to=["second.account"]), "switch_to must be text."),
            (account(groups="g1"), "groups must be a list of ids."),
            (account(tags="a,b"), "tags must be a list."),
        ]
        for raw, message in cases:
            with self.subTest(message=message), self.assertRaises(UserError) as caught:
                validation.clean_account(raw, PROFILES)
            self.assertEqual(str(caught.exception), message)

    def test_what_counts_as_a_web_address(self):
        for url in ("https://github.com/", "http://127.0.0.1:8377/go/a?t=1", "HTTPS://Example.com", "https://[::1]:8080/",
                    "https://a.example/?q=1&r=$(id)"):
            self.assertTrue(validation.is_web_url(url), url)
        for url in ("", "github.com", "//github.com/", "http:/x", "https://", "http://[", "https://[::1", "ftp://x/",
                    "file:///etc/passwd", "javascript:alert(1)", "chrome://settings", "data:text/html,x", "-x",
                    "--load-extension=/tmp/x", "--app=https://x.example/", None, 7, ["https://x.example/"], b"https://x.example/"):
            self.assertFalse(validation.is_web_url(url), url)

    def test_the_address_to_open_through_is_optional(self):
        switch = "https://www.youtube.com/channel_switcher?next=https%3A%2F%2Fstudio.youtube.com%2F"
        self.assertEqual(validation.clean_account(account(), PROFILES)["via"], "")
        self.assertEqual(validation.clean_account(account(via=f" {switch} "), PROFILES)["via"], switch)

    def test_the_name_to_switch_to_is_optional_and_one_line(self):
        self.assertEqual(validation.clean_account(account(), PROFILES)["switch_to"], "")
        self.assertEqual(validation.clean_account(account(switch_to=" second.account\n"), PROFILES)["switch_to"], "second.account")
        self.assertEqual(validation.clean_account(account(switch_to="Small\r\n  Print"), PROFILES)["switch_to"], "Small Print")

    def test_keeps_known_groups_once_and_in_order(self):
        acc = validation.clean_account(account(groups=["b", "gone", "a", "b"]), PROFILES, {"a", "b"})
        self.assertEqual(acc["groups"], ["b", "a"])


class Tags(unittest.TestCase):
    def test_lower_case_single_spaces_no_repeats_no_empties(self):
        self.assertEqual(validation.clean_tags(["  Billing  Team ", "billing team", "", "Ops"]),
                         ["billing team", "ops"])

    def test_rejections(self):
        for value, message in [(["a,b"], "A tag cannot contain a comma."),
                               ([3], "A tag must be text."),
                               (["x" * 25], f"The tag “{'x' * 25}” is longer than 24 characters."),
                               ([str(i) for i in range(13)], "An account can have at most 12 tags.")]:
            with self.subTest(message=message), self.assertRaises(UserError) as caught:
                validation.clean_tags(value)
            self.assertEqual(str(caught.exception), message)


class Names(unittest.TestCase):
    def test_service_cannot_repeat_a_built_in_or_an_own_one(self):
        data = registry.upgrade({"accounts": [], "services": [{"id": "s1", "name": "Wiki", "url": "https://w.example/"}]})
        with self.assertRaisesRegex(UserError, "already a built-in service"):
            validation.clean_service({"name": "github", "url": "https://x.example/"}, data)
        with self.assertRaisesRegex(UserError, "already a service called “wiki”"):
            validation.clean_service({"name": "wiki", "url": "https://x.example/"}, data)
        # The service being edited may keep its own name.
        self.assertEqual(validation.clean_service({"name": " Wiki ", "url": " https://w2.example/ "}, data, skip_id="s1"),
                         ("Wiki", "https://w2.example/"))

    def test_group_name(self):
        groups = [{"id": "g1", "name": "Client A"}]
        with self.assertRaisesRegex(UserError, "already a group called “client a”"):
            validation.clean_group_name({"name": "client a"}, groups)
        self.assertEqual(validation.clean_group_name({"name": " client a "}, groups, skip_id="g1"), "client a")
        with self.assertRaisesRegex(UserError, "Give the group a name."):
            validation.clean_group_name({"name": "  "}, groups)

    def test_short_name(self):
        self.assertEqual(validation.clean_nick("  My   work "), "My work")
        with self.assertRaises(UserError):
            validation.clean_nick("x" * 41)

    def test_count_accepts_only_whole_numbers_from_zero(self):
        self.assertEqual([validation.count(v, 9) for v in (5, 0, -1, True, "5", 1.5, None)],
                         [5, 0, 9, 9, 9, 9, 9])


class Registry(unittest.TestCase):
    def test_upgrade_fills_what_older_versions_did_not_write(self):
        data = registry.upgrade({"accounts": [stored()], "groups": [{"id": "1", "name": "b"}, {"id": "2", "name": "A"}]})
        self.assertEqual(data["version"], 2)
        self.assertEqual([g["name"] for g in data["groups"]], ["A", "b"])   # the order that was shown
        self.assertEqual(data["accounts"][0], dict(stored(), **FILLED))
        self.assertEqual((data["services"], data["identities"]), ([], {}))

    def test_upgrade_refuses_what_is_not_a_registry_and_says_why(self):
        group, service = {"id": "g", "name": "G"}, {"id": "s", "name": "S", "url": "https://s.example/"}
        for data, reason in [
            ({}, "It has no list of accounts."),
            ([], "It has no list of accounts."),
            ({"accounts": {}}, "It has no list of accounts."),
            ({"accounts": [], "version": "2"}, "Its version is not a whole number."),
            ({"accounts": [], "groups": 3}, "Its groups and services must be lists."),
            ({"accounts": [], "groups": [group, "g"]}, "Group 2 is not an object."),
            ({"accounts": [], "groups": [{"id": "g"}]}, "Group 1 has no text for “name”."),
            ({"accounts": [], "services": [service, {"id": "s", "name": "S"}]}, "Service 2 has no text for “url”."),
            ({"accounts": [], "services": [dict(service, url="--load-extension=/tmp/x")]},
             "Service 1 has an address that does not start with http:// or https://."),
            ({"accounts": [stored(), "a"]}, "Account 2 is not an object."),
            ({"accounts": [{"id": "x"}]}, "Account 1 has no text for “service”."),
            ({"accounts": [stored(profile=["Default"])]}, "Account 1 has no text for “profile”."),
            ({"accounts": [stored(notes=5)]}, "Account 1 has no text for “notes”."),
            ({"accounts": [stored(via="file:///etc/passwd")]},
             "Account 1 is opened through an address that does not start with http:// or https://."),
            ({"accounts": [stored(tags="billing")]}, "Account 1 has something other than a list of text for “tags”."),
            ({"accounts": [stored(groups=[1])]}, "Account 1 has something other than a list of text for “groups”."),
            ({"accounts": [stored(open_count="3")]}, "Account 1 has something other than a whole number for “open_count”."),
            ({"accounts": [], "identities": {"Default": 5}}, "A short name of an identity is not text."),
            *(({"accounts": [stored(), stored(id="b", url=url)]}, "Account 2 has an address that does not start with http:// or https://.")
              for url in ("", "--load-extension=/tmp/x", "file:///etc/passwd", "javascript:alert(1)", "https://", "http://[")),
        ]:
            with self.assertRaises(UserError, msg=data) as caught:
                registry.upgrade(data)
            self.assertEqual(str(caught.exception), reason)

    def test_upgrade_accepts_a_whole_current_registry_as_it_is(self):
        whole = {"version": 2, "accounts": [dict(stored(tags=["billing"], groups=["g"]), **{**FILLED, "tags": ["billing"], "groups": ["g"]})],
                 "groups": [{"id": "g", "name": "G"}], "services": [{"id": "s", "name": "S", "url": "https://s.example/"}],
                 "identities": {"Default": "Work"}}
        self.assertEqual(registry.upgrade(json.loads(json.dumps(whole))), whole)

    def test_upgrade_leaves_the_lane_order_of_a_current_registry(self):
        data = registry.upgrade({"version": 2, "accounts": [], "groups": [{"id": "1", "name": "b"}, {"id": "2", "name": "A"}]})
        self.assertEqual([g["name"] for g in data["groups"]], ["b", "A"])

    def test_set_members_makes_the_group_exactly_these_accounts(self):
        data = {"accounts": [{"id": "a", "groups": ["g"]}, {"id": "b", "groups": []}, {"id": "c", "groups": ["g", "h"]}]}
        registry.set_members(data, "g", ["b", "c"])
        self.assertEqual([a["groups"] for a in data["accounts"]], [[], ["g"], ["g", "h"]])

    def test_account_title(self):
        self.assertEqual(registry.account_title({"service": "AWS", "label": "prod"}), "AWS · prod")
        self.assertEqual(registry.account_title({"service": "AWS", "label": ""}), "AWS")


class Hosts(unittest.TestCase):
    def test_url_host(self):
        self.assertEqual(hosts.url_host("https://App.Example.com:8443/x?y"), "app.example.com")
        for bad in (None, "", "nonsense", "http://[bad", "https://exa_mple.com/", "https://../x"):
            self.assertEqual(hosts.url_host(bad), "", bad)

    def test_the_host_and_the_path_of_an_address_as_chrome_stores_it(self):
        for url, page in [("https://GitHub.com:8443/Org/repo?tab=a/b#L1", ("github.com", "Org/repo")),
                          ("https://github.com/", ("github.com", "")), ("https://github.com", ("github.com", "")),
                          ("https://a.example/x/#/y?z", ("a.example", "x/")), ("https://a.example/x#y?z/w", ("a.example", "x"))]:
            self.assertEqual(hosts.https_page(url), page, url)
            self.assertEqual(hosts.https_host(url), page[0], url)

    def test_a_page_under_an_address(self):
        base = "https://acme.atlassian.net/wiki"
        for url in (base, base + "/", base + "/spaces/ENG?x=1#y", "http://ACME.atlassian.net:443//wiki/x"):
            self.assertTrue(hosts.is_under(url, base), url)
        for url in ("https://acme.atlassian.net/", "https://acme.atlassian.net/wikis", "https://acme.atlassian.net/jira/wiki",
                    "https://other.atlassian.net/wiki", "https://acme.atlassian.net/Wiki", "nonsense", "", "http://["):
            self.assertFalse(hosts.is_under(url, base), url)
        self.assertTrue(hosts.is_under("https://a.example/x", "https://a.example/"))
        self.assertFalse(hosts.is_under("nonsense", "nonsense"))

    def test_a_host_name_can_never_be_a_path(self):
        for bad in ("../../etc/passwd", "a/b", "a..b", ".a", "a.", "A.com", "", "x" * 254):
            self.assertFalse(hosts.is_host(bad), bad)
        self.assertTrue(hosts.is_host("a-b.example.com"))


class Catalog(unittest.TestCase):
    def test_own_services_come_after_the_built_in_ones(self):
        data = {"services": [{"id": "s", "name": "Wiki", "url": "https://wiki.example.com/start"}]}
        self.assertEqual(all_services(data)[-1], ("Wiki", "https://wiki.example.com/start", ["wiki.example.com"]))
        self.assertEqual(len(all_services(data)), len(BUILTIN_SERVICES) + 1)

    def test_built_in_names_are_unique_and_urls_are_https(self):
        names = [n.lower() for n, _u, _h in BUILTIN_SERVICES]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(u.startswith("https://") and hosts.url_host(u) for _n, u, _h in BUILTIN_SERVICES))

    def test_a_channel_is_opened_through_the_list_of_channels(self):
        # Studio refuses a channel's address while another channel of the sign-in is in use.
        channel = "https://studio.youtube.com/channel/UC" + "a" * 22
        self.assertEqual(switcher("YouTube Studio", channel),
                         "https://www.youtube.com/channel_switcher?next=https%3A%2F%2Fstudio.youtube.com%2Fchannel%2FUC" + "a" * 22)
        self.assertEqual(switcher("GitHub", "https://github.com/acme"), "")
        self.assertLessEqual(set(SWITCHERS), {name for name, _u, _h in BUILTIN_SERVICES})


class Matching(unittest.TestCase):
    SERVICES = [
        ("One", "", ["a.example", ".s.example", ""]),
        ("Two", "", ["a.example", ".s.example/docs", "a.example/team/([a-z]+)", "b.example/x/y"]),
        ("Three", "", ["a.example/team/([a-z]+)/board/(\\d+)", "a.example/team/([a-z]+)", "t.s.example", ".s.example/docs"]),
    ]

    def test_the_longest_path_that_fits_wins_then_the_service_listed_first(self):
        index = ServiceIndex(self.SERVICES)
        for page, match in [
            (("a.example", ""), ("One", "", "")),                                       # a built-in keeps its host
            (("a.example", "other/page"), ("One", "", "")),
            (("a.example", "team/red/list"), ("Two", "https://a.example/team/red", "red")),
            (("a.example", "team/red/board/7/card/1"), ("Three", "https://a.example/team/red/board/7", "red 7")),
            (("a.example", "team/red/board/x"), ("Two", "https://a.example/team/red", "red")),
            (("a.example", "team/RED"), ("One", "", "")),                               # the whole part must match
            (("a.example", "x/team/red"), ("One", "", "")),                             # and from the start of the path
            (("b.example", "x/y/z"), ("Two", "https://b.example/x/y", "")),
            (("b.example", "x"), None), (("b.example", ""), None),
            (("u.s.example", "docs/a"), ("Two", "https://u.s.example/docs", "u")),
            (("u.s.example", "//docs//a"), ("Two", "https://u.s.example/docs", "u")),
            (("v.u.s.example", "docs"), ("Two", "https://v.u.s.example/docs", "v.u")),
            (("u.s.example", "doc"), ("One", "", "")),
            (("t.s.example", "docs/a"), ("Three", "", "")),                             # an exact host before an ending
            (("s.example", "docs"), None), (("elsewhere.example", "docs"), None),
        ]:
            self.assertEqual(index.match(*page), match, page)
        self.assertEqual(index.match("a.example"), ("One", "", ""))

    def test_the_built_in_entries_are_hosts_and_patterns_that_can_be_read(self):
        index = ServiceIndex(BUILTIN_SERVICES)
        for _name, _url, entries in BUILTIN_SERVICES:
            for entry in entries:
                self.assertTrue(hosts.is_host(entry.partition("/")[0].lstrip(".")), entry)
        channel = "UC" + "x" * 20 + "-_"
        for page, match in [
            (("studio.youtube.com", f"channel/{channel}/videos"), ("YouTube Studio", f"https://studio.youtube.com/channel/{channel}", channel)),
            (("studio.youtube.com", "channel/UC"), ("YouTube Studio", "", "")),
            (("studio.youtube.com", f"channel/{channel}x"), ("YouTube Studio", "", "")),
            (("www.youtube.com", f"channel/{channel}"), ("YouTube", "", "")),
            (("acme.atlassian.net", "wiki/spaces"), ("Confluence", "https://acme.atlassian.net/wiki", "acme")),
            (("acme.atlassian.net", "browse/A-1"), ("Atlassian", "", "")),
            (("home.atlassian.com", "wiki"), ("Atlassian", "", "")),
            (("eu.console.aws.amazon.com", "s3"), ("AWS", "", "")), (("bitbucket.org", "a/b"), ("Bitbucket", "", "")),
            (("old.reddit.com", "r/linux"), ("Reddit", "", "")), (("twitter.com", "home"), ("X", "", "")),
            (("br.pinterest.com", "pin/1"), ("Pinterest", "", "")), (("pinterest.com", ""), ("Pinterest", "", "")),
            (("www.threads.net", "@a"), ("Threads", "", "")), (("news.ycombinator.com", "item"), ("Hacker News", "", "")),
            (("pt.stackoverflow.com", "questions"), ("Stack Overflow", "", "")),
        ]:
            self.assertEqual(index.match(*page), match, page)
        # Someone's blog or newsletter under the site's name is not the site's own page.
        for host in ("someone.substack.com", "someone.medium.com", "someone.tumblr.com", "www.ycombinator.com"):
            self.assertIsNone(index.match(host, ""), host)


class Icons(unittest.TestCase):
    PNG = icons.PNG_MAGIC

    def test_targets(self):
        targets = icons.icon_targets([("AWS", "https://console.aws.amazon.com/", ["console.aws.amazon.com", ".console.aws.amazon.com"]),
                                      # A host the service has only a path of is not where its icon comes from.
                                      ("Docs", "https://docs.example/", [".shared.example/docs", "shared.example/docs/(x)", "d.example"])],
                                     [{"url": "https://wiki.example.com/x"}, {"url": "nonsense"}])
        self.assertEqual(targets, {"console.aws.amazon.com": {".console.aws.amazon.com"}, "docs.example": {"d.example"},
                                   "wiki.example.com": set()})

    def test_a_direct_match_beats_a_more_used_alias(self):
        votes = icons.IconVotes({"a.example": {"b.example", ".c.example"}})
        for _ in range(3):
            votes.add("b.example", "alias-icon")
        votes.add("x.c.example", "suffix-icon")
        votes.add("a.example", "own-icon")
        votes.add("elsewhere.example", "ignored")
        self.assertEqual(list(votes.ranked()), [("a.example", ["own-icon", "alias-icon", "suffix-icon"])])

    def test_pick_the_smallest_sharp_picture(self):
        small, sharp, big = self.PNG + b"16", self.PNG + b"32", self.PNG + b"64"
        self.assertEqual(icons.pick_bitmap([(16, small), (64, big), (32, sharp)]), sharp)
        self.assertEqual(icons.pick_bitmap([(16, small), (None, self.PNG)]), small)     # none sharp: the largest
        self.assertIsNone(icons.pick_bitmap([(32, b"GIF89a"), (32, None), (32, self.PNG + b"x" * icons.ICON_BYTES)]))
