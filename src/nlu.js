// Small, testable text helpers: dates, times, order numbers, emails, phones, sizes, products and services.
import { PRODUCTS, SERVICES, addDays } from './store.js';

const MONTHS = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12 };
const DAYS = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];

export const YES = /^\s*(yes|yeah|yep|yup|ya|sure|ok|okay|confirm(ed)?|correct|go ahead|please do|do it|book it|that'?s (right|correct)|sounds good|perfect|y)\b/i;
export const NO = /^\s*(no|nope|nah|cancel|don'?t|do not|stop|not now|never mind|n)\b/i;
export const isYes = t => YES.test(t || '') && !/\b(but|wait|change)\b/i.test(t || '');
export const isNo = t => NO.test(t || '');

const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
function validISO(s) { const d = new Date(s + 'T12:00:00Z'); return !isNaN(d) && d.toISOString().slice(0, 10) === s ? s : null; }

export function parseDate(text, today) {
  const t = text.toLowerCase();
  if (/\bday after tomorrow\b/.test(t)) return addDays(today, 2);
  if (/\btomorrow\b/.test(t)) return addDays(today, 1);
  if (/\btoday\b/.test(t)) return today;
  let m = t.match(/\b(20\d{2})-(\d{1,2})-(\d{1,2})\b/);
  if (m) return validISO(iso(+m[1], +m[2], +m[3]));
  const year = +today.slice(0, 4);
  const nextYearIfPast = (mo, da) => { const c = validISO(iso(year, mo, da)); return c && c < today ? validISO(iso(year + 1, mo, da)) : c; };
  m = t.match(/\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?(?:\s+(20\d{2}))?\b/);
  if (m) return m[3] ? validISO(iso(+m[3], MONTHS[m[2]], +m[1])) : nextYearIfPast(MONTHS[m[2]], +m[1]);
  m = t.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d{2}))?\b/);
  if (m) return m[3] ? validISO(iso(+m[3], MONTHS[m[1]], +m[2])) : nextYearIfPast(MONTHS[m[1]], +m[2]);
  m = t.match(/\b(\d{1,2})\/(\d{1,2})(?:\/(20\d{2}))?\b/);
  if (m) {
    let mo = +m[1], da = +m[2];
    if (mo > 12) [mo, da] = [da, mo];   // US style first, unless that cannot be a month
    return m[3] ? validISO(iso(+m[3], mo, da)) : nextYearIfPast(mo, da);
  }
  for (let k = 0; k < 7; k++) {
    const re = new RegExp(`\\b(?:next\\s+|this\\s+|on\\s+)?(${DAYS[k]}|${DAYS[k].slice(0, 3)})\\b`);
    if (re.test(t)) {
      const now = new Date(today + 'T12:00:00Z').getUTCDay();
      let diff = (k - now + 7) % 7;
      if (diff === 0) diff = 7;
      return addDays(today, diff);
    }
  }
  return null;
}

export function parseTime(text) {
  const t = text.toLowerCase();
  if (/\bnoon\b/.test(t)) return '12:00';
  let m = t.match(/\b(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])/);
  if (m) {
    let h = +m[1] % 12;
    if (m[3].startsWith('p')) h += 12;
    return `${String(h).padStart(2, '0')}:${m[2] || '00'}`;
  }
  m = t.match(/\b([01]?\d|2[0-3]):([0-5]\d)\b/);
  if (m) return `${String(+m[1]).padStart(2, '0')}:${m[2]}`;
  m = t.match(/\bat\s+(\d{1,2})\b(?!\s*(?:st|nd|rd|th|\/|-|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))/);
  if (m) { let h = +m[1]; if (h >= 1 && h <= 7) h += 12; if (h >= 8 && h <= 19) return `${String(h).padStart(2, '0')}:00`; }
  return null;
}

export function partOfDay(text) {
  const t = text.toLowerCase();
  if (/\bmorning\b/.test(t)) return 'morning';
  if (/\b(afternoon|after lunch)\b/.test(t)) return 'afternoon';
  if (/\b(evening|late|after work)\b/.test(t)) return 'evening';
  return null;
}

export function normalizeOrderId(s) {
  const m = String(s || '').match(/(\d{5})/);
  return m ? `SL-${m[1]}` : null;
}

const SIZE_WORDS = { 'extra small': 'XS', 'x-small': 'XS', small: 'S', medium: 'M', large: 'L', 'extra large': 'XL', 'x-large': 'XL' };
export function parseSize(text) {
  const t = ' ' + text.toLowerCase() + ' ';
  let m = t.match(/\bsize\s*(xxl|xl|xs|s|m|l|\d{1,2}(?:\.5)?)\b/);
  if (m) return /\d/.test(m[1]) ? m[1] : m[1].toUpperCase();
  for (const [w, s] of Object.entries(SIZE_WORDS).sort((a, b) => b[0].length - a[0].length)) if (new RegExp(`\\b${w}\\b`).test(t)) return s;
  m = t.match(/\b(?:in|an?|in an?)\s+(xxl|xl|xs|s|m|l)\b(?!\s*(?:stock|store))/);
  if (m) return m[1].toUpperCase();
  m = t.match(/\b(?:in|a|in a|us|eu)\s+(\d{1,2}(?:\.5)?)\b(?!\s*(?:days?|am|pm|:|\/|items?|pairs?))/);
  if (m && +m[1] >= 4 && +m[1] <= 15) return m[1];
  return null;
}

function bestMatch(text, list) {
  const t = ' ' + text.toLowerCase().replace(/[^a-z0-9\- ]+/g, ' ').replace(/\s+/g, ' ') + ' ';
  let best = null, score = 0;
  for (const item of list) for (const a of item.aliases) {
    if (t.includes(' ' + a + ' ') || t.includes(' ' + a + 's ')) {
      if (a.length > score) { best = item; score = a.length; }
    }
  }
  return best;
}
export const findProduct = text => bestMatch(text, PRODUCTS);
export const findService = text => bestMatch(text, SERVICES);

const EMAIL_RE = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/;
export function extract(text, today) {
  const out = {};
  let rest = text;
  const em = text.match(EMAIL_RE);
  if (em) { out.email = em[0].toLowerCase().replace(/\.$/, ''); rest = rest.replace(em[0], ' '); }
  const oid = rest.match(/\bSL[\s-]?(\d{5})\b/i) || rest.match(/(?:order|#)\s*(?:no\.?|number|num|id)?\s*[:#]?\s*#?\s*(\d{5})\b/i);
  if (oid) { out.order_id = `SL-${oid[1]}`; rest = rest.replace(oid[0], ' '); }
  const date = parseDate(rest, today);
  if (date) out.date = date;
  const time = parseTime(rest);
  if (time) out.time = time;
  const part = partOfDay(rest);
  if (part) out.part = part;
  const noDates = rest.replace(/\b20\d{2}-\d{1,2}-\d{1,2}\b/g, ' ').replace(/\b\d{1,2}\/\d{1,2}(\/\d{2,4})?\b/g, ' ').replace(/\b\d{1,2}[:.]\d{2}\b/g, ' ');
  const ph = noDates.match(/(?:\+?\d[\d\s().-]{5,}\d)/);
  if (ph && ph[0].replace(/\D/g, '').length >= 7) out.phone = ph[0].trim();
  const nm = text.match(/\b(?:my name is|name is|i am|i'm|this is|name:)\s+([A-Za-z][a-z'-]+(?:\s+[A-Z][a-z'-]+)?)/i);
  if (nm && !/^(not|looking|trying|angry|upset|so|very|a|an|the|here|from|interested|wondering|after|in|on)$/i.test(nm[1].split(' ')[0])) {
    out.name = nm[1].split(' ').map(w => w[0].toUpperCase() + w.slice(1)).join(' ');
  }
  const size = parseSize(rest);
  if (size) out.size = size;
  const p = findProduct(rest);
  if (p) out.product = p.name;
  const s = findService(rest);
  if (s) out.service = s.name;
  return out;
}

export function maskEmail(e) {
  const [u, d] = String(e || '').split('@');
  return d ? `${u[0]}${'*'.repeat(Math.max(2, u.length - 1))}@${d}` : e;
}
export function maskPhone(p) {
  const digits = String(p || '').replace(/\D/g, '');
  return digits.length >= 4 ? `••• ${digits.slice(-4)}` : p;
}
