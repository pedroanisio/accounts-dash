// @ts-check
// Finding and building elements, and the two places a message is shown.

/** @import { Kid } from './types.js' */

/**
 * The attributes h() sets. `class` is the class name, `color` sets the --c style property,
 * a name starting with "on" is an event listener, true gives an empty attribute, and null
 * or false leaves the attribute out.
 * @typedef {{
 *   onclick?: (e: MouseEvent) => void,
 *   onerror?: () => void,
 *   onload?: () => void,
 *   [name: string]: string | boolean | null | undefined | ((e: any) => void),
 * }} Attrs
 */

/**
 * The element with this id. Every id asked for is in index.html, so a missing one is a
 * mistake in the code and is said so at once.
 * @template {HTMLElement} [T=HTMLElement]
 * @param {string} id
 * @param {new () => T} [type]  the kind of element it must be, e.g. HTMLInputElement
 * @returns {T}
 */
export function $(id, type) {
  const el = document.getElementById(id);
  if (!el || (type && !(el instanceof type))) {
    throw new Error(`index.html has no ${type ? type.name : 'element'} with the id “${id}”.`);
  }
  return /** @type {T} */ (el);
}

/**
 * The first element under root that matches, which must be there.
 * @param {string} selector
 * @param {ParentNode} [root]
 * @returns {HTMLElement}
 */
export function one(selector, root = document) {
  const el = root.querySelector(selector);
  if (!(el instanceof HTMLElement)) throw new Error(`Nothing on the page matches “${selector}”.`);
  return el;
}

/**
 * Every element under root that matches, in page order.
 * @param {string} selector
 * @param {ParentNode} [root]
 * @returns {HTMLElement[]}
 */
export function all(selector, root = document) {
  return /** @type {HTMLElement[]} */ ([...root.querySelectorAll(selector)]);
}

/**
 * The ticked boxes under root.
 * @param {ParentNode} root
 * @returns {HTMLInputElement[]}
 */
export function ticked(root) {
  return /** @type {HTMLInputElement[]} */ ([...root.querySelectorAll('input:checked')]);
}

/**
 * A form's field by its name.
 * @template {HTMLElement} [T=HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement]
 * @param {HTMLFormElement} form
 * @param {string} name
 * @param {new () => T} [type]  the kind of field it must be; anything with a value when left out
 * @returns {T}
 */
export function field(form, name, type) {
  const el = form.elements.namedItem(name);
  const fits = type
    ? el instanceof type
    : el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement;
  if (!fits) throw new Error(`The form “${form.id}” has no such field “${name}”.`);
  return /** @type {T} */ (el);
}

/**
 * Make an element.
 * @template {keyof HTMLElementTagNameMap} K
 * @param {K} tag
 * @param {Attrs | null} [attrs]
 * @param {...(Kid | Kid[])} kids  text and elements to put inside; null and false are skipped
 * @returns {HTMLElementTagNameMap[K]}
 */
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = String(v);
    else if (k === 'color') el.style.setProperty('--c', String(v));
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), /** @type {EventListener} */ (v));
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid);
  }
  return el;
}

/**
 * What went wrong, in words, for whatever was thrown.
 * @param {unknown} err
 */
export function reason(err) {
  return err instanceof Error ? err.message : String(err);
}

/** @type {ReturnType<typeof setTimeout> | undefined} */
let toastTimer;

/**
 * Say something at the bottom of the page for a few seconds; longer for a long message.
 * @param {string} message
 * @param {boolean} [isError]
 */
export function toast(message, isError) {
  const el = $('toast');
  el.textContent = message;
  el.className = 'toast' + (isError ? ' error' : '');
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, Math.max(isError ? 6000 : 2600, message.length * 55));
}

/**
 * Show why a save was refused, in the dialog's own error line.
 * @param {string} id  the error line's id
 * @param {unknown} err
 */
export function showError(id, err) {
  const el = $(id);
  el.textContent = reason(err);
  el.hidden = false;
}
