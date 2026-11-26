// @ts-check
// A picker: a text field with its own list of suggestions.

/** @import { ComboItems } from './types.js' */
import { h, one } from './dom.js';

/**
 * Turn a field inside a `.combo` box into a picker.
 * @param {HTMLInputElement} input
 * @param {(q: string) => ComboItems} getItems  the suggestions for what was typed, in lower
 *   case; with q empty it lists everything
 * @param {() => void} [onPick]  runs after a choice has been put in the field
 * @returns {{ open: (all: boolean) => void, close: () => void }}
 */
export function makeCombo(input, getItems, onPick) {
  const box = input.closest('.combo');
  if (!box) throw new Error(`The field “${input.name}” is not inside a .combo box.`);
  const list = one('.combo-list', box);
  /** @type {{ value: string, el: HTMLElement }[]} */
  let options = [];
  let active = -1;

  const isOpen = () => !list.hidden;
  function close() {
    list.hidden = true;
    active = -1;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  /**
   * @param {number} i  -1 for none
   * @param {boolean} scroll
   */
  function setActive(i, scroll) {
    active = i;
    options.forEach((o, n) => o.el.setAttribute('aria-selected', String(n === i)));
    if (i < 0) return input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-activedescendant', options[i].el.id);
    if (scroll) options[i].el.scrollIntoView({ block: 'nearest' });
  }
  /** @param {number} i */
  function pick(i) {
    input.value = options[i].value;
    close();
    if (onPick) onPick();
  }
  /** @param {boolean} all  list everything, whatever the field holds */
  function open(all) {
    const typed = input.value.trim().toLowerCase();
    const q = all ? '' : typed;
    const { items, note } = getItems(q);
    // Nothing left to suggest once the field holds the only match.
    if (q && items.length === 1 && items[0].value.toLowerCase() === q) return close();
    options = [];
    const nodes = [];
    let group = '';
    for (const item of items) {
      if (item.group && item.group !== group) nodes.push(h('li', { class: 'combo-group', role: 'presentation' }, item.group));
      group = item.group || '';
      const n = options.length;
      const el = h('li', { role: 'option', id: `${list.id}-${n}`, 'aria-selected': 'false' }, item.kids || item.value);
      // pointerdown, not click, so the field keeps the focus
      el.addEventListener('pointerdown', (e) => { if (e.button === 0) { e.preventDefault(); pick(n); } });
      el.addEventListener('pointermove', () => { if (active !== n) setActive(n, false); });
      options.push({ value: item.value, el });
      nodes.push(el);
    }
    if (!items.length && q && note) nodes.push(h('li', { class: 'combo-note', role: 'presentation' }, note));
    if (!nodes.length) return close();
    list.replaceChildren(...nodes);
    list.hidden = false;
    list.scrollTop = 0;
    input.setAttribute('aria-expanded', 'true');
    const same = options.findIndex((o) => o.value.toLowerCase() === typed);
    // While typing, the best match is ready for Enter if it starts the way the text does.
    setActive(same >= 0 ? same : q && items.length && items[0].rank <= 2 ? 0 : -1, true);
    list.scrollIntoView({ block: 'nearest' });
  }

  input.addEventListener('input', () => open(false));
  input.addEventListener('click', () => { if (!isOpen()) open(true); });
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      if (!isOpen()) {
        open(true);
        if (active < 0 && options.length) setActive(step > 0 ? 0 : options.length - 1, true);
      } else if (options.length) {
        setActive(active < 0 ? (step > 0 ? 0 : options.length - 1) : (active + step + options.length) % options.length, true);
      }
    } else if (e.key === 'Enter' && isOpen()) {
      e.preventDefault();          // the first Enter settles this field; it does not save the form
      if (active >= 0) pick(active); else close();
    } else if (e.key === 'Escape' && isOpen()) {
      e.preventDefault();          // closes the list, not the dialog
      e.stopPropagation();
      close();
    }
  });
  const toggle = box.querySelector('.combo-toggle');
  if (toggle instanceof HTMLElement) {
    toggle.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      input.focus();
      if (isOpen()) close(); else open(true);
    });
  }
  const dialog = input.closest('dialog');
  if (dialog) dialog.addEventListener('cancel', (e) => { if (isOpen()) { e.preventDefault(); close(); } });
  return { open, close };
}
