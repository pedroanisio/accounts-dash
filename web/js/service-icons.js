// @ts-check
// The small picture next to a service's name.

/** @import { IconHit, ServiceIcons } from './types.js' */
import { $, h } from './dom.js';
import { hostOf, iconTone, pickIcon, svcKey } from './logic.js';
import { serviceOf, state } from './store.js';

/** @type {ServiceIcons} */
const ICONS = window.SERVICE_ICONS || { icons: {}, names: {} };
const SVG_NS = 'http://www.w3.org/2000/svg';
const BLANK_ICON = 'M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z';

/**
 * @param {string} name
 * @param {string} url  the account's own address, tried after the service's
 * @returns {IconHit | null}
 */
function findIcon(name, url) {
  const known = serviceOf(svcKey(name));
  return pickIcon(name, [known ? hostOf(known.url) : '', hostOf(url)], ICONS.names, state.site_icons);
}

/** @param {string} d  path data for a 24×24 box */
function svgIcon(d) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  const path = document.createElementNS(SVG_NS, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

// Some sites save an icon drawn in one flat white or black, made for the other theme's
// tab strip. It is marked so the style sheet can flip it where it would not show.
/** @type {Map<string, string>} */
const flatArt = new Map();   // host -> 'light-art', 'dark-art' or ''

/**
 * @param {HTMLImageElement} img  the loaded site icon
 * @param {HTMLElement} box
 * @param {string} host
 */
function markFlatArt(img, box, host) {
  if (!flatArt.has(host)) {
    let kind = '';
    try {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 16;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) throw new Error('no canvas to draw on');
      ctx.drawImage(img, 0, 0, 16, 16);
      const px = ctx.getImageData(0, 0, 16, 16).data;
      let solid = 0;
      let light = 0;
      let dark = 0;
      for (let i = 0; i < px.length; i += 4) {
        if (px[i + 3] < 128) continue;
        solid += 1;
        const lum = (0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]) / 255;
        if (lum > 0.8) light += 1; else if (lum < 0.2) dark += 1;
      }
      // A filled square shows on any background, so only cut-out shapes are marked.
      if (solid && solid <= 256 * 0.85) {
        kind = light >= solid * 0.95 ? 'light-art' : dark >= solid * 0.95 ? 'dark-art' : '';
      }
    } catch { /* the picture is shown as it is */ }
    flatArt.set(host, kind);
  }
  const kind = flatArt.get(host);
  if (kind) box.classList.add(kind);
}

/**
 * The icon for a service: its brand icon, else its site's icon, else its first letter.
 * @param {string} name
 * @param {string} [url]
 * @param {'' | 'lg' | 'xl'} [size]  '' (inline, 18px), 'lg' (list rows) or 'xl' (page head)
 */
export function serviceIcon(name, url, size) {
  const label = (name || '').trim();
  const box = h('span', { class: 'sico' + (size ? ` ${size}` : ''), 'aria-hidden': 'true' });
  const letter = () => {
    box.replaceChildren();
    box.classList.add('letter');
    // Drawn by the style sheet, so the letter never ends up in copied or read-out text.
    box.dataset.letter = ((label.match(/[\p{L}\p{N}]/u) || [''])[0]).toUpperCase();
  };
  const hit = label ? findIcon(label, url || '') : null;
  if (!label) {
    box.append(svgIcon(BLANK_ICON));   // nothing chosen yet
    box.classList.add('blank');
  } else if (hit && hit.slug !== undefined) {
    const [hex, d] = ICONS.icons[hit.slug];
    box.append(svgIcon(d));
    box.style.setProperty('--ic', `#${hex}`);
    const tone = iconTone(hex);
    if (tone) box.classList.add(tone);
  } else if (hit) {
    const { host } = hit;
    const img = h('img', {
      src: `/api/icon/${host}`, alt: '', onerror: letter,
      onload: () => markFlatArt(img, box, host),
    });
    box.append(img);
  } else {
    letter();
  }
  return box;
}

/**
 * Put the icon inside a service name field, so you see what the name will look like.
 * @param {string} id  the element that holds the icon
 * @param {string} name
 * @param {string} url
 */
export function showFieldIcon(id, name, url) {
  $(id).replaceChildren(serviceIcon(name, url));
}
