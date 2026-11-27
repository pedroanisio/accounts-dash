# accounts-dash

A local dashboard that shows which Google identity owns which service account, and opens each account in the Chrome profile signed in as that identity.

This is a proof of concept. It uses the Chrome profiles you already have: one profile per Google identity, each with its own sessions. Nothing is installed in Chrome, and nothing leaves the machine unless you ask for a tunnel (see "Reach it from another device").

## Run it

```sh
./accounts-dash          # start the server if needed and open the dashboard window
./accounts-dash stop     # stop the background server
./accounts-dash serve    # run the server in this terminal instead of in the background
./accounts-dash serve --tunnel   # the same, and reachable from other devices; see "Reach it from another device"
```

The dashboard is at http://127.0.0.1:8377/. `--port 9000`, before or after the command, uses another port; give `stop` the same one. It needs Linux, Python 3.9 or later and Chrome, nothing else. Chrome can be the usual install or the Flatpak, and Chromium works too. There is nothing to install: `./accounts-dash` runs the code in `src/` from this folder.

## Use it

The sidebar has five independent lists. Pick an entry to see its accounts. Click a list's heading to fold it.

- **Projects** come from the project you set on each account. An account has one project and one environment. The list, and the project headings on the pages, appear once an account has a project.
- **Groups** are sets you name yourself, such as a client or a daily routine. A group can hold accounts from several projects, and an account can be in several groups. "New group" creates one; "Edit group" renames it, changes its accounts or deletes it.
- **Tags** are short labels you type on an account, separated by commas. They are stored in lower case and shown on the account's card. "Rename tag" on a tag's page renames it everywhere, merges it into another tag, or removes it.
- **Identities** are your Chrome profiles. "Give it a short name" on an identity's page sets a name such as "Personal" that is shown on cards and in lists in place of the email. The email stays in the sidebar tooltip, on the identity's page and in the dialogs, and search finds either. The name is kept in the registry; the Chrome profile is not renamed. "Open profile" opens Chrome in that profile without going to an account.
- **Services** lists the services that have accounts, and the ones you added even when they have none. "New service" adds one of your own with a start URL; it is then offered when you add an account and looked for by "Suggest from history". A service you only typed on an account can be saved with "Add to services". Renaming a service you added renames it on its accounts.

Each page shows the accounts in lanes, one lane per group, then a "No group" strip across the page for the rest. The lanes take as many columns as fit and read down each column, then across. An account that is in several groups appears in each of their lanes. When accounts have projects, every page except a project's shows one foldable section per project. A group's own page has no lanes: it lists that group's accounts side by side. A page where no account is in a group does the same.

A card shows the service and the identity, with the time it was last opened from here under them. The stripe on its left edge has the identity's colour, the same as the dot in the sidebar. The environment (production, staging, lab or your own) is a label on the card. Production cards have a red label and border. "Edit" appears when you point at a card or reach it with Tab.

The order of the lanes is yours:

- Drag a lane by its heading onto another lane to give it that place. "Edit group" has a "Lane position" list that does the same without dragging. A new group goes last.
- Drag a card onto a lane, or onto a group in the sidebar, to add the account to that group. It stays in the groups it was in. Hold Shift while dropping to move it out of the lane it came from.
- Drag a card onto "No group" to take it out of the lane it came from.
- Click a lane's name to fold it. Which lanes are folded is remembered in this browser.

**Recent**, at the top of "All accounts", has the five accounts opened last. It shows once there are more than five accounts.

- Click a card to open that account in the right profile. Shift+click opens it in a new window.
- **Open all** on a lane or on a group's page opens every account in it. It asks first when that is more than five tabs or when any of them is production.
- Search finds accounts by service, name, project, group, tag, environment, identity, sign-in name or notes. Every word you type must be somewhere in the account. Press / or start typing to get to the search box, and Esc to clear it.
- ↑ and ↓ move the selection through the search results, or through the cards of a page. Enter opens the selected account, and Shift+Enter opens it in a new window.
- **Add account** registers one by hand. It starts with the project, group, tag, identity or service of the page you are on. Service, Project and Environment each open a list as you type: names that start with what you typed come first, ↑ and ↓ move, Enter picks, Esc closes the list. You can still type a name that is not in the list.
- **Suggest from history** lists the known services each identity has visited at least three times, so you can register them in one go. The ones visited ten times or more, and in the last 90 days, start ticked. It reads a temporary copy of each profile's history and keeps only visit counts for the built-in services and the ones you added.
  - A service with one account per address is suggested once for each address visited: YouTube Studio for each channel (`studio.youtube.com/channel/UC…`), Confluence for each site (`<site>.atlassian.net/wiki`). The account gets that address as its URL, and the channel's id or the site's name as its name, to change to what you call it. History does not hold a channel's name.
  - Such an address is not suggested again once the identity has an account at it or under it, whatever service that account names.
  - YouTube Studio refuses a channel's address ("you don't have permission to view this page") while another channel of the same sign-in is in use. So a suggested channel is opened through YouTube's list of channels, where you pick it; see "Open through" below.

The page reads the registry again each time its window gets the focus, so a change made from a terminal is there when you come back to it.

### Icons

Each service shows an icon on its cards, in the sidebar, in search results and in the dialogs. Nothing is fetched from the internet for this.

1. A service with a well-known name gets a brand icon bundled in `web/icons.js` (236 of them, from [Simple Icons](https://simpleicons.org), released under CC0). The logos are trademarks of their owners and are used only to identify each service.
2. Otherwise the dashboard uses the icon Chrome already saved for the site when you visited it. This covers services you add yourself, and ChatGPT, OpenAI Platform, Outlook, AWS, Azure, Slack and Twilio, whose logos Simple Icons no longer carries. The pictures are copied to `~/.cache/accounts-dash/icons`; delete that folder to have them read again.
3. If neither exists, the service shows the first letter of its name.

`python3 tools/gen-icons.py <unpacked simple-icons package> web/icons.js` rebuilds the bundled set; the list of icons to include is at the top of that script.

### Reuse open tabs

Without help, Chrome adds a new tab every time an account is opened, because nothing outside the browser can see or switch its tabs. The tab helper, a small extension in `extension/`, fixes that: when an account's site is already open in that profile, the dashboard switches to that tab instead.

Run `./accounts-dash helper` to get the folder to install, then in each Chrome profile that should reuse tabs:

1. Open `chrome://extensions`.
2. Turn on "Developer mode" (top right).
3. Click "Load unpacked", press Ctrl+L, paste the folder the command printed, and choose it.

How it decides:

- A tab counts as the account's when it is on the same site (host and port) as the account's URL.
- If two accounts in the same profile are on the same site, only a tab under the account's own URL is reused, so give them team or organization URLs.
- When several tabs match, a tab under the account's own URL comes first, then the one you used last. Incognito tabs are never used.
- Shift+click still opens a new window, and a profile without the helper keeps opening new tabs.

An identity's page shows "reuses open tabs" once an account was opened there through the helper, and `./accounts-dash helper` lists every profile. The helper only compares tab addresses inside Chrome; it sends none of them anywhere. It asks for five things: the "tabs" permission to read those addresses, "webNavigation" to see the dashboard open an account, "declarativeNetRequestWithHostAccess" to mark that one request so the dashboard knows the helper is there, access to `http://127.0.0.1` to talk to the dashboard, and "scripting", which does nothing until you allow the helper on a site (see "Switch to" below). If the helper does not answer within 3 seconds, the dashboard opens a new tab as before.

### Open through

Some services hold several accounts under one sign-in and refuse the address of one while another is in use. YouTube Studio answers a channel's address with "you don't have permission to view this page". For such an account, fill in "Open through" with an address that switches to the account and then goes on to its URL. A new tab starts at that address. A tab already on the account's URL is reused as it is, and the URL remains what tells the accounts of a site apart.

For a YouTube Studio channel there are two such addresses:

- `https://www.youtube.com/channel_switcher?next=<the channel's Studio URL>` lists your channels and goes on once you pick one. "Suggest from history" fills this in.
- `https://www.youtube.com/signin?action_handle_signin=true&authuser=0&pageid=<number>&next=<the channel's Studio URL>&skip_identity_prompt=true` switches without asking. The number belongs to the channel: after you switch to it in YouTube, Chrome's history holds an address with `pageid=`. Leave `pageid` out for the channel of the Google account itself. `authuser` is the position of the Google account among those signed in to the profile, 0 for the first.

The tab helper loads this address from version 1.1 on. With an older one the dashboard opens a new tab for such an account; reload the helper on `chrome://extensions` to reuse tabs again.

### Switch to

Other services have no address that switches accounts: you pick the account in a list on the page. Instagram is one. For such an account, fill in "Switch to" with the account's name in that list (on Instagram, the user name), and the tab helper picks it for you when another account is in use. It needs the helper, version 1.2 or later, and it works on Instagram only.

To set it up, in each Chrome profile that has such accounts:

1. Reload the helper on `chrome://extensions` if it was installed before version 1.2.
2. Click the helper's icon in Chrome's toolbar (it may be under the puzzle-piece button) and allow it on `www.instagram.com`. Until then it opens the account without switching, and its icon shows a "!".
3. Give each Instagram account `https://www.instagram.com/` as its URL and its user name as "Switch to".

What happens when you open such an account:

- The helper uses a tab on Instagram's start page, or loads that page in the new tab. Only the start page shows which account is in use, with "Switch" beside it, so a tab elsewhere on Instagram is not reused. The window has to be wide enough for the column that holds "Switch".
- If the account is in use already, nothing more happens. Otherwise the helper clicks "Switch", then the account's name in the list that opens, and looks until the page shows that account.
- All Instagram tabs of a profile share the account in use. A tab that was open before the switch shows the other account until it is reloaded.
- The helper tells the dashboard how it went, and the dashboard writes one line to `~/.local/state/accounts-dash/server.log`, such as "switch to <name>: done" or "switch to <name>: it is not in the site's list of accounts". When the name is not in the list, the list stays open for you to pick from.

The helper finds "Switch" and the account by the words on the page, in English. When Instagram changes its page, or shows it in another language, the helper stops finding them and the log says which step failed; the account still opens. On the page it reads only that row and that list, and it reports the outcome and nothing else. Access to Instagram's pages is optional and is taken back on the helper's details page on `chrome://extensions`.

From a terminal:

```sh
./accounts-dash list                       # every account
./accounts-dash list atlas                 # the accounts that match "atlas"
./accounts-dash open digitalocean prod     # opens only if exactly one account matches
./accounts-dash open atlas claude -w       # in a new window
./accounts-dash helper                     # where the tab helper is, and which profiles have it
```

`list` and `open` match the same things as the search box, except notes. `open` asks the server to open the account when the server is running, so an open tab is reused. When it is not running, Chrome gets a new tab.

## Export and import

**Export** at the bottom of the sidebar downloads one JSON file with every account (including its tags), every group in lane order, the services you added and the short names of your identities. Use it as a backup or to move the registry to another computer.

**Import** reads such a file and first shows what it would do: how many accounts, groups and services it adds, which are already here, and which accounts it cannot import and why. Nothing changes until you press Import.

- Accounts are matched to this computer's Chrome profiles by identity email, so the profile folders do not have to be the same. An account whose identity has no profile here is skipped.
- "Keep it and add the file" adds what is new. An account with the same service, name, identity and URL as one already here is not added twice. Groups are matched by name; groups that are new go after the ones already here.
- A short name is matched to the identity by email. An identity that already has a short name here keeps it, unless you replace.
- "Replace it with the file" removes everything here first.
- Before any import changes the registry, the registry as it was is copied to `accounts.before-import.json` next to it. Each import overwrites the previous copy.
- A file larger than 2 MB, or with more than 5,000 accounts, is refused.

The export file is plain, unencrypted JSON, readable by you only when written by the command-line tool. It holds the account map (services, identities, URLs, sign-in names, notes), not passwords or sessions.

```sh
./accounts-dash export backup.json             # or no file name, to print it
./accounts-dash import backup.json --dry-run   # report only
./accounts-dash import backup.json             # add what is new
./accounts-dash import backup.json --replace   # remove what is here first
```

## Reach it from another device

`serve --tunnel` also gives the dashboard a public https address, through a [Cloudflare quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/). It needs Cloudflare's [`cloudflared`](https://github.com/cloudflare/cloudflared) on this computer, and no Cloudflare account. It is off unless you ask for it.

```sh
./accounts-dash stop              # the background server, if it is running: one server per port
./accounts-dash serve --tunnel
```

```
accounts-dash on http://127.0.0.1:8377  (registry: /home/you/.config/accounts-dash/accounts.json)
Also on https://<some-words>.trycloudflare.com, through a Cloudflare tunnel, until this server stops.
Whoever has this link can use the dashboard, so send it only to yourself:
  https://<some-words>.trycloudflare.com/enter#key=<key>
```

Open the link on the other device. It signs that browser in and shows the dashboard. Ctrl+C, or `./accounts-dash stop` from another terminal, stops the server and `cloudflared` with it. The address and the key are new each time the server starts, and neither is written to a file.

What to know before using it:

- **The link is the password.** Whoever has it can read and change the registry (services, identities, addresses, sign-in names, notes) and open accounts, until the server stops. The registry holds no passwords and no sessions.
- **Accounts open on this computer.** A click on a card from the other device opens the account in Chrome here, in its profile, not on that device. The other device is a remote control.
- **Cloudflare carries the traffic.** The connection is encrypted from the browser to Cloudflare and from Cloudflare to `cloudflared`, and Cloudflare can read it in between. The key is the part of the link after `#`, which a browser does not send, so the key travels only in the request that signs a browser in.
- **Quick tunnels are meant for trying things out.** Cloudflare gives them no promise of staying up, and answers 429 beyond 200 requests at a time. For an address that stays, set up a named tunnel in `cloudflared` yourself; `--tunnel` does not do that.

How a request through the tunnel is treated:

- Without a session, only the sign-in page answers. The dashboard's address leads to it, and it asks for the key when the link did not carry one. A session lasts until the server stops, and is kept in a cookie that scripts cannot read and that is sent to this address only, over https.
- Five wrong keys in a row close sign-in for a minute. The key has 192 random bits. At most 16 browsers are signed in at once; one more signs the oldest out.
- A request that changes something must come from the dashboard's own page at the tunnel's address.
- The tab helper's addresses do not answer through the tunnel. The helper talks to the dashboard on this computer only.
- A request that a proxy passed on is never taken for one made on this computer. So when the server runs without `--tunnel`, a tunnel or proxy that someone else points at its port gets "Forbidden" for everything.
- Requests made on this computer, to http://127.0.0.1:8377/, work as before and need no key.

`ACCOUNTS_DASH_CLOUDFLARED` names the program to run when `cloudflared` is not on the `PATH`. If it gives no address within 30 seconds, the server stops and prints the last lines `cloudflared` wrote.

## What it does not do

- It does not know whether you are signed in. "Opened 2 h ago" means opened from here, not that the session is still valid.
- In a profile without the tab helper it opens a new tab each time (see "Reuse open tabs").
- Two accounts on the same service under the same identity share one session. Use a team or organization URL to land in the right one, where the service has such a URL, or an address that switches to it (see "Open through"). On Instagram the tab helper can pick the account on the page (see "Switch to").

## Files

| Path | What it holds |
|---|---|
| `accounts-dash` | Starts the tool. It only adds `src/` to Python's path and calls the command line |
| `src/accounts_dash/` | Server and command-line tool (Python standard library), in layers. See "Code" below |
| `tests/` | Tests. `python3 -m unittest` runs the Python ones; the ones for the page and the tab helper are in `tests/js/` |
| `web/` | Dashboard page: `index.html`, `style.css`, the entry `app.js`, its modules in `web/js/`, and the bundled brand icons in `web/icons.js`. `enter.html`, `enter.css` and `enter.js` are the sign-in page of a tunnel, which uses nothing of the rest |
| `tools/gen-icons.py` | Rebuilds `web/icons.js` |
| `LICENSE` | The MIT licence |
| `jsconfig.json`, `types/`, `package.json` | Only for checking the JavaScript: what the type check reads, the few names it must be told about (Chrome's extension API, `window.SERVICE_ICONS`), and the two commands. The tool needs none of them |
| `extension/` | The tab helper for Chrome. With the Flatpak Chrome, `./accounts-dash helper` copies it to `~/.var/app/com.google.Chrome/config/accounts-dash-helper`, where that Chrome can read it; run the command again after changing the extension |
| `~/.local/state/accounts-dash/helper.json` | Which profiles last opened an account through the helper |
| `~/.cache/accounts-dash/icons/` | Site icons copied from Chrome, one picture per site |
| `~/.config/accounts-dash/accounts.json` | The registry: accounts with their tags, groups in lane order, the services you added, short names of identities, and when each account was last opened |
| `~/.config/accounts-dash/accounts.before-import.json` | The registry as it was before the last import |
| `~/.config/accounts-dash/accounts.lock` | An empty file that keeps two commands from writing the registry at the same time |
| `~/.local/state/accounts-dash/server.log` | Server log |
| `~/.local/state/accounts-dash/server-8377.pid` | The process number of the background server, one file per port. `stop` reads it |

The server listens on 127.0.0.1 only, rejects requests from other websites, and can only open accounts that are in the registry. With `--tunnel`, `cloudflared` connects to that same address from this computer, and what it passes on needs a session (see "Reach it from another device").

If the registry file is damaged, or is some other file, every command stops and says which file it is and what is wrong with it, for example “Account 3 has no text for “url”.” The file is never overwritten in that state. An address in the file is checked the same way as one typed into the page: it must start with http:// or https://, and Chrome is never started with anything else as the address.

## Code

`src/accounts_dash/` is split so that each part imports only the parts listed above it:

| Part | What it holds |
|---|---|
| `config.py` | Paths and the environment variables that override them |
| `domain/` | The rules, as plain functions with no files, network or Chrome: what a valid account, tag, group or service is, the built-in services, which of them a visited page belongs to, the registry's shape and its upgrade from older versions, host names, how a site icon is chosen |
| `ports.py` | The interfaces the use cases need from outside: a registry store, a browser, a history reader, an icon source, an icon cache, the helper log, a tunnel |
| `usecases/` | One function per thing the tool does (add an account, open it, import a file, suggest from history, reuse a tab). Each is given the interfaces it needs as arguments. `remote_access.py` holds a tunnel's key and sessions |
| `adapters/` | The real things behind the interfaces: the JSON file with its lock, Chrome and its profiles, Chrome's History and Favicons files, the icon folder, `helper.json`, `cloudflared` |
| `server/` | `router.py` matches a request to a function, `api.py` is the table of routes, `transport.py` is HTTP itself: who may ask, on this computer and through a tunnel, reading the body, sending the answer |
| `app.py` | Builds the adapters and hands them to the rest. The only file that names them |
| `cli.py` | The commands: `ui`, `serve`, `stop`, `list`, `open`, `helper`, `export`, `import` |

`tests/test_layers.py` fails when a part imports one it should not. It also fails when `domain/`, `ports.py` or `usecases/` import a module outside the short list it allows them, or call something that reads or writes (`open`, `print`, a path's `read_text`, `exists` and the like). It reads the source and runs none of it, so it catches the ordinary mistake and not code that builds a name while it runs. To add a route, write a function under `@route(...)` in `server/api.py` that calls a use case. To add a rule, put it in `domain/` and test it there.

### The page

`web/app.js` is the entry: it wires the buttons and the keyboard, then loads the data. The rest is in `web/js/`, as modules the browser loads as they are. Nothing is built or bundled. A module imports only modules from the rows above its own:

| Modules | What they hold |
|---|---|
| `types.js`, `logic.js` | The shapes of the data, written as JSDoc types, and the rules as plain functions that need no page: sorting, search words, tags, times, which icon, how lanes split into columns |
| `store.js`, `dom.js`, `api.js` | What the server last sent and what the page is showing, with the questions asked of it; finding and building elements; calling the server |
| `actions.js` | Load the data again, go to a page, open an account |
| `service-icons.js`, `combo.js`, `drag.js`, `selection.js` | Icons, the picker with suggestions, dragging cards and lanes, the keyboard selection |
| `account-dialog.js` and the six other `*-dialog.js` | One dialog each: its fields, saving, deleting |
| `cards.js`, `sidebar.js` | An account as a card or a row; the list of pages on the left |
| `lanes.js`, `page-head.js` | Groups as lanes packed into columns; the heading of a page and its buttons |
| `page.js` | Draws the whole page |

Types are JSDoc comments in ordinary `.js` files, and every file starts with `// @ts-check`, so an editor that knows TypeScript marks a mistake as you type. `tests/js/modules.test.js` fails when a module imports one it should not, when a file in `web/js/` has no place in the table above, and when the code asks for an element that `index.html` does not have.

The server sends `web/js/*.js` and no other file from that folder. After adding a module, give it a row in the table in `tests/js/modules.test.js`. A server that was running before `web/js/` existed must be started again.

### Tests

```sh
python3 -m unittest            # all of them, about six seconds
python3 -m unittest tests.test_server -v
```

The tests need nothing installed. They never start Chrome and never read or write your registry: the use cases run against the in-memory stand-ins in `tests/fakes.py`, the file adapters work in temporary folders, and the HTTP tests start the server on a free port with those stand-ins behind it. `tests/test_cli.py` runs each command the same way, and then runs the `./accounts-dash` file itself (`serve`, `stop`, `ui`, `list`, `open`) with a temporary home folder, a free port and `ACCOUNTS_DASH_DRY_RUN=1`, which prints the Chrome command instead of running it. No test runs `cloudflared` or reaches the internet: a small script written by `tests/fakes.py` stands in for it, and the HTTP tests send the headers Cloudflare adds.

The JavaScript has its own tests, which need Node and nothing installed (they were run with Node 24):

```sh
node --test tests/js/*.test.js   # or: npm test
npm run check                    # the type check; downloads TypeScript the first time
```

They run the rules and the store as they are, since neither needs a page, and they run `extension/worker.js` with stand-ins for Chrome's API. They do not open a browser: what a click does on the page is not tested here. Node is needed for these two commands only, never to run the tool.

The Python tests pass on Python 3.9 and on 3.14. On 3.9 one test is skipped: the check that nothing outside the standard library is imported needs the list of standard modules that Python has from 3.10.

These environment variables point the tool somewhere else, which is how to try a change without touching your own data:

| Variable | What it changes |
|---|---|
| `ACCOUNTS_DASH_DATA` | The registry file |
| `XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` | Where the registry, the log and pid files, and the icon folder go |
| `ACCOUNTS_DASH_CHROME` with `ACCOUNTS_DASH_CHROME_DIR` | The browser command and its user data folder, in place of the detected Chrome |
| `ACCOUNTS_DASH_DRY_RUN=1` | Print the browser command instead of running it |
| `ACCOUNTS_DASH_CLOUDFLARED` | The program `serve --tunnel` runs, in place of `cloudflared` |

## License

MIT. See [LICENSE](LICENSE). The bundled brand icons are from Simple Icons, released under CC0; the logos are trademarks of their owners.
