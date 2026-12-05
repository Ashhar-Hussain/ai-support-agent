// The agent's tools: JSON-schema specs (sent to an LLM) and the code that runs them.
// Guardrails live here, in code, so they hold whatever model drives the agent:
//  - order details only when the order number AND the email on the order match
//  - actions that change something (return, booking, ticket) run only after the
//    customer has seen a summary and said yes in their latest message
import { PRODUCTS, SERVICES, TIMES, HELP, STORE, addDays, daysBetween, weekday, prettyDate } from './store.js';
import { normalizeOrderId, findProduct, findService, parseDate, parseTime, maskEmail, maskPhone } from './nlu.js';

const S = (type, description) => ({ type, description });
export const TOOL_SPECS = [
  { name: 'search_help', description: 'Search the store help articles: shipping, returns, exchanges, warranty, price match, store hours, workshop prices, gift cards, payment.', parameters: { type: 'object', properties: { query: S('string', 'The customer question in a few words') }, required: ['query'] } },
  { name: 'check_stock', description: 'Price and stock by size for a product.', parameters: { type: 'object', properties: { product: S('string', 'Product name or kind, e.g. "rain jacket"'), size: S('string', 'Optional size, e.g. "M" or "10"') }, required: ['product'] } },
  { name: 'get_order', description: 'Look up an order. Needs the order number (like SL-10482) and the email on the order.', parameters: { type: 'object', properties: { order_id: S('string', 'Order number'), email: S('string', 'Email on the order') }, required: ['order_id', 'email'] } },
  { name: 'start_return', description: 'Start a return for one item of a delivered order. First call without confirmed to get a summary; call again with confirmed=true only after the customer says yes.', parameters: { type: 'object', properties: { order_id: S('string', 'Order number'), email: S('string', 'Email on the order'), item: S('string', 'The product to return'), reason: S('string', 'Why it is being returned'), confirmed: S('boolean', 'true only after the customer said yes to the summary') }, required: ['order_id', 'email', 'item', 'reason'] } },
  { name: 'list_slots', description: 'Free appointment times for a workshop service (bike tune-up or ski boot fitting) on a date.', parameters: { type: 'object', properties: { service: S('string', 'Service name'), date: S('string', 'Date as YYYY-MM-DD') }, required: ['service', 'date'] } },
  { name: 'book_appointment', description: 'Book a workshop appointment. First call without confirmed to get a summary; call again with confirmed=true only after the customer says yes.', parameters: { type: 'object', properties: { service: S('string', 'Service name'), date: S('string', 'YYYY-MM-DD'), time: S('string', 'HH:MM, 24-hour'), name: S('string', 'Customer name'), phone: S('string', 'Customer phone'), confirmed: S('boolean', 'true only after the customer said yes') }, required: ['service', 'date', 'time', 'name', 'phone'] } },
  { name: 'create_ticket', description: 'Open a support ticket for the team: defects, warranty claims, price match, anything the other tools cannot solve. First call without confirmed; call again with confirmed=true after the customer says yes.', parameters: { type: 'object', properties: { topic: S('string', 'Short topic'), details: S('string', 'What happened, in the customer words'), email: S('string', 'Where the team should reply'), order_id: S('string', 'Optional order number'), confirmed: S('boolean', 'true only after the customer said yes') }, required: ['topic', 'details', 'email'] } },
  { name: 'handoff_to_human', description: 'Pass the conversation to a person on the team: the customer asks for a person, is very upset, or raises a legal or safety issue.', parameters: { type: 'object', properties: { reason: S('string', 'Why a person is needed') }, required: ['reason'] } },
];
export const SIDE_EFFECT_TOOLS = new Set(['start_return', 'book_appointment', 'create_ticket']);

const productOf = sku => PRODUCTS.find(p => p.sku === sku);
const EMAIL_OK = e => /^[\w.+-]+@[\w-]+(\.[\w-]+)+$/.test(String(e || '').trim());

// ---------- help search (BM25) ----------
const tok = s => String(s).toLowerCase().replace(/[^a-z0-9$ ]+/g, ' ').split(/\s+/).filter(w => w && !STOP.has(w)).map(w => w.replace(/(ies|es|s)$/, m => (m === 'ies' ? 'y' : '')));
const STOP = new Set('a an the is are do does i you we my your our of to in on for and or it can how what when much many with at by be there this that me any get'.split(' '));
const DOCS = HELP.map(h => ({ ...h, toks: tok(h.title + ' ' + h.title + ' ' + h.text) }));
const AVG = DOCS.reduce((s, d) => s + d.toks.length, 0) / DOCS.length;
export function searchHelp(query, k = 2) {
  const q = tok(query);
  const scored = DOCS.map(d => {
    let s = 0;
    for (const w of new Set(q)) {
      const tf = d.toks.filter(x => x === w).length;
      if (!tf) continue;
      const df = DOCS.filter(x => x.toks.includes(w)).length;
      const idf = Math.log(1 + (DOCS.length - df + 0.5) / (df + 0.5));
      s += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * d.toks.length / AVG));
    }
    return { id: d.id, title: d.title, text: d.text, score: +s.toFixed(3) };
  }).filter(d => d.score > 0).sort((a, b) => b.score - a.score);
  return scored.slice(0, k);
}

// ---------- helpers ----------
const sameArgs = (a, b, keys) => keys.every(k => String(a[k] ?? '').trim().toLowerCase() === String(b[k] ?? '').trim().toLowerCase());
function verify(store, order_id, email) {
  const id = normalizeOrderId(order_id);
  const o = store.orders.find(x => x.id === id);
  if (!o || o.email !== String(email || '').trim().toLowerCase()) return null;
  return o;
}
function freeTimes(store, serviceId, date) {
  return TIMES.filter(t => !store.taken.has(`${serviceId}|${date}|${t}`));
}
function checkDate(store, date) {
  const d = parseDate(String(date || ''), store.today);
  if (!d) return { error: 'bad_date', message: 'I could not read that date.' };
  if (d <= store.today) return { error: 'past', message: 'Appointments start from tomorrow.' };
  if (daysBetween(store.today, d) > 30) return { error: 'too_far', message: 'We take bookings up to 30 days ahead.' };
  if (weekday(d) === 'Sunday') return { error: 'closed', message: 'The store is closed on Sundays.' };
  return { date: d };
}
function nextId(store, prefix) { store.counter += 1; return `${prefix}-${store.counter}`; }
function needConfirm(ctx, name, args, keys, summary) {
  ctx.pending = { name, args: Object.fromEntries(keys.map(k => [k, args[k]])) };
  return { needs_confirmation: true, summary, note: 'Show this summary to the customer and ask them to confirm. Call again with confirmed=true only after they say yes.' };
}
function confirmedOk(ctx, name, args, keys) {
  return ctx.pending && ctx.pending.name === name && sameArgs(ctx.pending.args, args, keys) && ctx.userConfirmed === true;
}

// ---------- run a tool ----------
export function runTool(name, args, ctx) {
  const store = ctx.store;
  const spec = TOOL_SPECS.find(t => t.name === name);
  if (!spec) return { error: 'unknown_tool', message: `There is no tool called ${name}.` };
  args = args || {};
  const missing = spec.parameters.required.filter(k => args[k] == null || String(args[k]).trim() === '');
  if (missing.length) return { error: 'missing', fields: missing, message: `Still needed: ${missing.join(', ')}.` };

  switch (name) {
    case 'search_help': {
      const hits = searchHelp(args.query);
      return hits.length ? { results: hits.map(h => ({ title: h.title, text: h.text })) } : { results: [], message: 'No help article matches.' };
    }
    case 'check_stock': {
      const p = findProduct(args.product);
      if (!p) return { error: 'not_found', message: `No product matches "${args.product}".`, products: PRODUCTS.map(x => x.name) };
      const sizes = Object.entries(p.sizes);
      const res = { product: p.name, price: p.price, sizes: Object.fromEntries(sizes), in_stock: sizes.filter(([, n]) => n > 0).map(([s]) => s), sold_out: sizes.filter(([, n]) => n === 0).map(([s]) => s) };
      if (p.restockDays) res.restock = Object.fromEntries(Object.entries(p.restockDays).map(([s, n]) => [s, addDays(store.today, n)]));
      if (p.finalSale) res.final_sale = true;
      if (args.size) {
        const key = Object.keys(p.sizes).find(s => s.toLowerCase() === String(args.size).toLowerCase());
        res.size = key || String(args.size);
        res.size_known = !!key;
        res.size_qty = key ? p.sizes[key] : 0;
      }
      return res;
    }
    case 'get_order': {
      const o = verify(store, args.order_id, args.email);
      if (!o) return { error: 'not_verified', message: 'No order matches that order number and email together.' };
      return {
        order_id: o.id, status: o.status, placed: o.placed, carrier: o.carrier, tracking: o.tracking, shipped: o.shipped, eta: o.eta, delivered: o.delivered,
        items: o.items.map(i => ({ product: productOf(i.sku).name, size: i.size, qty: i.qty, price: i.price, final_sale: !!productOf(i.sku).finalSale })),
        returned: store.returns.filter(r => r.order_id === o.id).map(r => r.item),
      };
    }
    case 'start_return': {
      const o = verify(store, args.order_id, args.email);
      if (!o) return { error: 'not_verified', message: 'No order matches that order number and email together.' };
      if (o.status !== 'delivered') return { error: 'not_delivered', message: `This order is ${o.status}; returns start after delivery.`, status: o.status };
      const p = findProduct(args.item);
      const line = o.items.find(i => p && i.sku === p.sku) || (o.items.length === 1 && !p ? o.items[0] : null);
      if (!line) return { error: 'item_not_in_order', message: 'That item is not in this order.', items: o.items.map(i => productOf(i.sku).name) };
      const prod = productOf(line.sku);
      if (prod.finalSale) return { error: 'final_sale', message: `${prod.name} is final sale and cannot be returned.`, item: prod.name };
      const age = daysBetween(o.delivered, store.today);
      if (age > STORE.returnDays) return { error: 'window_closed', message: `Delivered ${age} days ago; returns are accepted within ${STORE.returnDays} days.`, delivered: o.delivered, days_since_delivery: age, item: prod.name };
      if (store.returns.some(r => r.order_id === o.id && r.item === prod.name)) return { error: 'already_returned', message: `A return for ${prod.name} is already open.` };
      const refund = line.price * line.qty;
      const keys = ['order_id', 'email', 'item'];
      const norm = { ...args, order_id: o.id, email: o.email, item: prod.name };
      if (args.confirmed !== true) return needConfirm(ctx, name, norm, keys, `Return ${prod.name}${line.size !== 'One size' ? ' (size ' + line.size + ')' : ''} from order ${o.id}, reason "${args.reason}". Refund ${'$' + refund.toFixed(2)} to the original payment method; a free prepaid label goes to ${maskEmail(o.email)}.`);
      if (!confirmedOk(ctx, name, norm, keys)) return { error: 'not_confirmed', message: 'The customer has not confirmed this return yet. Show the summary and ask first.' };
      const id = nextId(store, 'RT');
      store.returns.push({ id, order_id: o.id, item: prod.name, reason: args.reason });
      ctx.pending = null;
      return { ok: true, return_id: id, item: prod.name, refund: refund, label_sent_to: maskEmail(o.email), refund_days: 5 };
    }
    case 'list_slots': {
      const svc = findService(args.service);
      if (!svc) return { error: 'unknown_service', message: `We offer: ${SERVICES.map(s => s.name).join(', ')}.`, services: SERVICES.map(s => s.name) };
      const c = checkDate(store, args.date);
      if (c.error) return c;
      return { service: svc.name, date: c.date, day: prettyDate(c.date), free: freeTimes(store, svc.id, c.date), price: svc.price, minutes: svc.minutes };
    }
    case 'book_appointment': {
      const svc = findService(args.service);
      if (!svc) return { error: 'unknown_service', message: `We offer: ${SERVICES.map(s => s.name).join(', ')}.` };
      const c = checkDate(store, args.date);
      if (c.error) return c;
      const time = parseTime(String(args.time)) || (/^\d{2}:\d{2}$/.test(args.time) ? args.time : null);
      const free = freeTimes(store, svc.id, c.date);
      if (!time || !free.includes(time)) return { error: 'slot_taken', message: `${args.time} is not free on ${prettyDate(c.date)}.`, free };
      if (String(args.phone).replace(/\D/g, '').length < 7) return { error: 'bad_phone', message: 'That phone number looks too short.' };
      const keys = ['service', 'date', 'time', 'name', 'phone'];
      const norm = { ...args, service: svc.name, date: c.date, time, phone: String(args.phone).replace(/\D/g, '') };
      if (args.confirmed !== true) return needConfirm(ctx, name, norm, keys, `${svc.name} on ${prettyDate(c.date)} at ${time} for ${args.name}, phone ${maskPhone(args.phone)}. Price $${svc.price}, about ${svc.minutes} minutes.`);
      if (!confirmedOk(ctx, name, norm, keys)) return { error: 'not_confirmed', message: 'The customer has not confirmed this booking yet. Show the summary and ask first.' };
      store.taken.add(`${svc.id}|${c.date}|${time}`);
      const id = nextId(store, 'BK');
      store.bookings.push({ id, service: svc.name, date: c.date, time, name: args.name });
      ctx.pending = null;
      return { ok: true, booking_id: id, service: svc.name, date: c.date, day: prettyDate(c.date), time, price: svc.price };
    }
    case 'create_ticket': {
      if (!EMAIL_OK(args.email)) return { error: 'bad_email', message: 'That email address does not look right.' };
      const keys = ['email'];
      const norm = { ...args, email: String(args.email).trim().toLowerCase() };
      if (args.confirmed !== true) return needConfirm(ctx, name, norm, keys, `Open a ticket about "${args.topic}"${args.order_id ? ' for order ' + normalizeOrderId(args.order_id) : ''}. The team replies to ${maskEmail(norm.email)} within 1 business day.`);
      if (!confirmedOk(ctx, name, norm, keys)) return { error: 'not_confirmed', message: 'The customer has not confirmed this ticket yet. Show the summary and ask first.' };
      const id = nextId(store, 'TK');
      store.tickets.push({ id, topic: args.topic, details: args.details, email: norm.email });
      ctx.pending = null;
      return { ok: true, ticket_id: id, reply_within: '1 business day', reply_to: maskEmail(norm.email) };
    }
    case 'handoff_to_human': {
      const id = nextId(store, 'HO');
      store.handoffs.push({ id, reason: args.reason });
      return { ok: true, handoff_id: id, wait: 'a team member replies here within 1 business hour (Mon to Sat, 10:00 to 18:00)' };
    }
  }
  return { error: 'unknown_tool' };
}
