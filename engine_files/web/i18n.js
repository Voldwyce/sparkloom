// Sparkloom · idiomas para juegos web. Lee i18n/<idioma>.json (lo genera `sparkloom i18n export`).
//   import { setLocale, t } from './i18n.js';
//   await setLocale('es', '/i18n');  t('MENU_PLAY')  t('HELLO_NAME', { nombre: 'Ana' })  // "Hola, {nombre}"
let dict = {};
let current = 'es';

export async function setLocale(lang, base = '/i18n') {
  const res = await fetch(`${base.replace(/\/$/, '')}/${lang}.json`);
  if (!res.ok) throw new Error(`Sparkloom i18n: no hay ${lang}.json`);
  dict = await res.json();
  current = lang;
  document.documentElement.lang = lang;
  return dict;
}

export const locale = () => current;

export function t(key, vars = {}) {
  const s = dict[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
}

/** Idioma preferido del navegador entre los disponibles. */
export function bestLocale(available, fallback = 'es') {
  for (const l of navigator.languages || [navigator.language]) {
    const short = l.slice(0, 2).toLowerCase();
    if (available.includes(short)) return short;
  }
  return fallback;
}
