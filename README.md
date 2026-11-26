# accounts-dash

A local dashboard that shows which Google identity owns which service account, and opens each account in the Chrome profile signed in as that identity.

This is a proof of concept. It uses the Chrome profiles you already have: one profile per Google identity, each with its own sessions. Nothing is installed in Chrome and nothing leaves the machine.

## Run it

```sh
./accounts-dash          # start the server if needed and open the dashboard window
./accounts-dash stop     # stop the background server
```

The dashboard is at http://127.0.0.1:8377/. It needs Python 3 and Chrome, nothing else.

## Use it

The sidebar has five independent lists. Pick an entry to see its accounts. Click a list's heading to fold it.

- **Projects** come from the project you set on each account. An account has one project and one environment. The list, and the project headings on the pages, appear once an account has a project.
- **Groups** are sets you name yourself, such as a client or a daily routine. A group can hold accounts from several projects, and an account can be in several groups. "New group" creates one; "Edit group" renames it, changes its accounts or deletes it.
- **Tags** are short labels you type on an account, separated by commas. They are stored in lower case and shown on the account's card. "Rename tag" on a tag's page renames it everywhere, merges it into another tag, or removes it.
- **Identities** are your Chrome profiles. "Give it a short name" on an identity's page sets a name such as "Personal" that is shown on cards and in lists in place of the email. The email stays in the sidebar tooltip, on the identity's page and in the dialogs, and search finds either. The name is kept in the registry; the Chrome profile is not renamed.
- **Services** lists the services that have accounts. "New service" adds one of your own with a start URL; it is then offered when you add an account and looked for by "Suggest from history". A service you only typed on an account can be saved with "Add to services". Renaming a service you added renames it on its accounts.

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
- Search finds accounts by service, name, project, group, tag, environment or identity. Press Enter to open the selected result.
- **Add account** registers one by hand. It starts with the project, group, tag, identity or service of the page you are on. Service, Project and Environment each open a list as you type: names that start with what you typed come first, ↑ and ↓ move, Enter picks, Esc closes the list. You can still type a name that is not in the list.
- **Suggest from history** lists the known services each identity has visited, so you can register them in one go. It reads a temporary copy of each profile's history and keeps only visit counts for the built-in services and the ones you added.

### Icons

Each service shows an icon on its cards, in the sidebar, in search results and in the dialogs. Nothing is fetched from the internet for this.

1. A service with a well-known name gets a brand icon bundled in `web/icons.js` (235 of them, from [Simple Icons](https://simpleicons.org), released under CC0). The logos are trademarks of their owners and are used only to identify each service.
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
- Shift+click still opens a new window, and a profile without the helper keeps opening new tabs.

An identity's page shows "reuses open tabs" once an account was opened there through the helper, and `./accounts-dash helper` lists every profile. The helper only compares tab addresses inside Chrome; it sends none of them anywhere. It asks for the "tabs" permission to read those addresses and for access to `http://127.0.0.1` to talk to the dashboard. If the helper does not answer within 3 seconds, the dashboard opens a new tab as before.

From a terminal:

```sh
./accounts-dash list atlas                 # matches project, group, tag, service, identity or its short name
./accounts-dash open digitalocean prod     # opens only if exactly one account matches
./accounts-dash open atlas claude -w       # in a new window
./accounts-dash helper                     # where the tab helper is, and which profiles have it
```

## Export and import

**Export** at the bottom of the sidebar downloads one JSON file with every account (including its tags), every group in lane order, the services you added and the short names of your identities. Use it as a backup or to move the registry to another computer.

**Import** reads such a file and first shows what it would do: how many accounts, groups and services it adds, which are already here, and which accounts it cannot import and why. Nothing changes until you press Import.

- Accounts are matched to this computer's Chrome profiles by identity email, so the profile folders do not have to be the same. An account whose identity has no profile here is skipped.
- "Keep it and add the file" adds what is new. An account with the same service, name, identity and URL as one already here is not added twice. Groups are matched by name; groups that are new go after the ones already here.
- A short name is matched to the identity by email. An identity that already has a short name here keeps it, unless you replace.
- "Replace it with the file" removes everything here first.
- Before any import changes the registry, the registry as it was is copied to `accounts.before-import.json` next to it. Each import overwrites the previous copy.

The export file is plain, unencrypted JSON, readable by you only when written by the command-line tool. It holds the account map (services, identities, URLs, sign-in names, notes), not passwords or sessions.

```sh
./accounts-dash export backup.json             # or no file name, to print it
./accounts-dash import backup.json --dry-run   # report only
./accounts-dash import backup.json             # add what is new
./accounts-dash import backup.json --replace   # remove what is here first
```

## What it does not do

- It does not know whether you are signed in. "Opened 2 h ago" means opened from here, not that the session is still valid.
- In a profile without the tab helper it opens a new tab each time (see "Reuse open tabs").
- Two accounts on the same service under the same identity share one session. Use a team or organization URL to land in the right one, where the service has such a URL.

## Files

| Path | What it holds |
|---|---|
| `accounts-dash` | Server and command-line tool (Python standard library) |
| `web/` | Dashboard page, with the bundled brand icons in `web/icons.js` |
| `tools/gen-icons.py` | Rebuilds `web/icons.js` |
| `extension/` | The tab helper for Chrome. With the Flatpak Chrome, `./accounts-dash helper` copies it to `~/.var/app/com.google.Chrome/config/accounts-dash-helper`, where that Chrome can read it; run the command again after changing the extension |
| `~/.local/state/accounts-dash/helper.json` | Which profiles last opened an account through the helper |
| `~/.cache/accounts-dash/icons/` | Site icons copied from Chrome, one picture per site |
| `~/.config/accounts-dash/accounts.json` | The registry: accounts with their tags, groups in lane order, the services you added, short names of identities, and when each account was last opened |
| `~/.config/accounts-dash/accounts.before-import.json` | The registry as it was before the last import |
| `~/.local/state/accounts-dash/server.log` | Server log |

The server listens on 127.0.0.1 only, rejects requests from other websites, and can only open accounts that are in the registry.
