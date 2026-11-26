// @ts-check
// The one way the page talks to the server.

/**
 * Send a request and return the server's JSON answer. A refusal is thrown as an Error
 * whose message is the server's own explanation.
 * @param {'GET' | 'POST' | 'PUT' | 'DELETE'} method
 * @param {string} path
 * @param {unknown} [body]  sent as JSON
 * @returns {Promise<any>}  the shapes are in types.js; each caller names the one it expects
 */
export async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Accounts-Dash': '1' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}
