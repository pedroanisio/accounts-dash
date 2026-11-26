// @ts-check
// The shapes the page works with. Nothing in this file runs and the browser never asks
// for it: the other modules name these types in their comments, and the type check reads
// them. The server's side of the same shapes is in src/accounts_dash/domain/models.py.

/**
 * A Chrome profile and the identity signed in to it, as GET /api/state reports it.
 * @typedef {object} Profile
 * @property {string} dir       the profile's folder in Chrome's data, e.g. "Profile 1"
 * @property {string} name
 * @property {string} email
 * @property {string} domain    the organization's domain, '' for a personal identity
 * @property {boolean} managed
 * @property {boolean | null} helper  whether the tab helper answered the last time an
 *   account was opened in this profile; null when none was opened yet
 * @property {string} nick      the short name given to the identity here, or ''
 */

/**
 * @typedef {object} Account
 * @property {string} id
 * @property {string} service
 * @property {string} label
 * @property {string} project
 * @property {string} env
 * @property {string} profile   a Profile's dir; the profile itself may be gone
 * @property {string} url
 * @property {string} via       the address a new tab starts at in place of url (one that switches to the account), or ''
 * @property {string} switch_to  the account's name in the site's own list of accounts, which the tab helper picks there, or ''
 * @property {string} login
 * @property {string} notes
 * @property {string[]} groups  group ids; a group that was deleted may still be named
 * @property {string[]} tags
 * @property {number} last_opened  Unix seconds, 0 when never opened from here
 */

/**
 * @typedef {object} Group
 * @property {string} id
 * @property {string} name
 */

/**
 * A service an account can be on. One with an id was added in the dashboard and can be
 * edited; the others are built in.
 * @typedef {object} Service
 * @property {string} name
 * @property {string} url
 * @property {string} [id]
 */

/**
 * Everything the page shows: the answer to GET /api/state.
 * @typedef {object} State
 * @property {Profile[]} profiles
 * @property {Account[]} accounts
 * @property {Group[]} groups       in lane order
 * @property {Service[]} services
 * @property {string[]} site_icons  hosts whose site icon /api/icon/<host> can give
 * @property {string | null} chrome the browser accounts open in, null when none was found
 * @property {string} [data_file]
 */

/**
 * Which page the sidebar points at. kind is 'all', 'project', 'group', 'identity', 'tag'
 * or 'service'; it comes from a saved preference, so it can be anything until it is checked.
 * @typedef {object} Nav
 * @property {string} kind
 * @property {string} key
 */

/**
 * What is being dragged. A card's `from` is the lane it was taken from: a group id, '' for
 * “No group”, null outside the lanes.
 * @typedef {{ kind: 'card', id: string, from: string | null }} CardDrag
 * @typedef {{ kind: 'lane', id: string }} LaneDrag
 * @typedef {CardDrag | LaneDrag} Drag
 */

/**
 * What the page keeps between redraws, next to the server's data.
 * @typedef {object} View
 * @property {Nav} nav
 * @property {string} query       the search text; while it is not empty the page shows matches
 * @property {number} selected    which of the accounts on screen the arrow keys are on
 * @property {boolean} navigated  whether the arrow keys were used since the page changed
 * @property {Drag | null} drag
 */

/**
 * A column of cards on a page. `group` is missing for the “No group” lane.
 * @typedef {object} Lane
 * @property {Group} [group]
 * @property {string} name
 * @property {string} where   said after “Open all”: “in Daily”
 * @property {Account[]} list
 */

/**
 * What can go inside an element made with h(): text, another element, or nothing.
 * @typedef {Node | string | false | null | undefined} Kid
 */

/**
 * One suggestion in a picker's list.
 * @typedef {object} ComboItem
 * @property {string} value   what choosing it puts in the field
 * @property {number} rank    how well it answers what was typed, 0 best (see matchRank)
 * @property {Kid[]} [kids]   what the row shows; the value when left out
 * @property {string} [group] heading the row goes under
 */

/**
 * @typedef {object} ComboItems
 * @property {ComboItem[]} items
 * @property {string} [note]  shown when something was typed and nothing matches
 */

/**
 * Where a service's icon comes from: a bundled brand icon, or the site icon of a host.
 * @typedef {{ slug: string, host?: undefined } | { host: string, slug?: undefined }} IconHit
 */

/**
 * The bundled brand icons, set by icons.js.
 * @typedef {object} ServiceIcons
 * @property {Record<string, [string, string]>} icons  slug → [brand colour as six hex digits, 24×24 path data]
 * @property {Record<string, string>} names            a service name reduced by iconKey → slug
 */

/**
 * One service an identity seems to use, or one address of a service that has an account per address, from POST /api/discover.
 * @typedef {object} Suggestion
 * @property {string} profile
 * @property {string} service
 * @property {string} label  which address of the service it is (a site, a channel), or ''
 * @property {string} url
 * @property {string} via    the address such an account is opened through, or ''
 * @property {number} visits
 * @property {number} last_visit  Unix seconds
 */

/**
 * @typedef {object} Discovery
 * @property {Suggestion[]} suggestions
 * @property {{ profile: string, error: string }[]} skipped  profiles whose history could not be read
 */

/**
 * What an import did, or would do: the report from POST /api/import.
 * @typedef {object} ImportReport
 * @property {{ added: number, duplicates: number, skipped: { title: string, reason: string }[] }} accounts
 * @property {{ added: number, existing: number }} groups
 * @property {{ added: number, existing: number }} services
 * @property {{ added: number, existing: number }} [identities]
 * @property {{ accounts: number, groups: number, services: number }} [removed]  only when replacing
 * @property {string} [backup]  where the previous registry was copied to
 */

export {};
