// @ts-check
// The sign-in page of a dashboard that is reached through a tunnel (./accounts-dash serve --tunnel).
//
// The link the server prints ends in “#key=…”. A browser sends that part of an address to nobody,
// so the key is in no log on the way. This script reads it, takes it out of the address bar, and
// gives it to the server in exchange for a session, which the browser keeps where scripts cannot
// read it. Without a key in the address, the page asks for one.

export {};       // a module: its names are its own

/**
 * @template {HTMLElement} T
 * @param {string} id
 * @param {new () => T} kind
 * @returns {T}
 */
function $(id, kind) {
  const el = document.getElementById(id);
  if (!(el instanceof kind)) throw new Error(`The page has no ${kind.name} called “${id}”.`);
  return el;
}

const note = $('status', HTMLElement);
const form = $('form', HTMLFormElement);
const input = $('key', HTMLInputElement);

/** @param {string} message */
function ask(message) {
  note.textContent = message;
  form.hidden = false;
  input.focus();
}

/** @param {string} key */
async function signIn(key) {
  form.hidden = true;
  note.textContent = 'Signing in…';
  let res;
  try {
    res = await fetch('/api/enter', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Accounts-Dash': '1' },
      body: JSON.stringify({ key }),
    });
  } catch {
    ask('The server did not answer. Is it still running?');
    return;
  }
  if (res.ok) {
    location.replace('/');      // and this page is not kept in the history
    return;
  }
  const data = await res.json().catch(() => ({}));
  ask(typeof data.error === 'string' ? data.error : `Request failed (${res.status})`);
}

const given = new URLSearchParams(location.hash.slice(1)).get('key');
history.replaceState(null, '', location.pathname);
form.addEventListener('submit', (e) => {
  e.preventDefault();
  signIn(input.value.trim());
});
if (given) signIn(given);
else ask('Enter the key the server printed when it started.');
