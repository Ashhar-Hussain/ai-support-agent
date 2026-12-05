// A deterministic planner that drives the same tools an LLM would.
// It keeps a small memory of the conversation (what the customer wants and the details
// gathered so far), asks for what is missing, calls one tool at a time and writes the reply.
// Free to run, instant, and fully testable; swap in an LLM with the same tools when you want.
import { extract, isYes, isNo, findProduct } from './nlu.js';
import { SERVICES, prettyDate } from './store.js';

let seq = 0;
const call = (name, args) => ({ tool_calls: [{ id: `call_${++seq}`, name, args }] });
const say = content => ({ content });
const list = arr => arr.length <= 1 ? (arr[0] || '') : arr.slice(0, -1).join(', ') + ' and ' + arr[arr.length - 1];
const money = n => '$' + Number(n).toFixed(2).replace(/\.00$/, '');
const title = s => s.replace(/\b[a-z]/g, c => c.toUpperCase());
const FLOW_SLOTS = ['product', 'size', 'service', 'date', 'time', 'part', 'item', 'reason', 'details', 'topic'];
const DEFECT_RE = /\b(broken|broke|snapped|cracked|bent|split|defect(ive)?|faulty|stopped working|not working|(doesn'?t|does not|won'?t) work|came apart|fell apart|peeling|ripped|torn|tear|hole in|leak(s|ing|ed)?|zipper|seam|warranty)\b/i;
const be = name => (/s$/i.test(name) ? 'are' : 'is');

const REASON_RE = /(too (?:small|big|large|tight|loose|short|long)|(?:doesn'?t|does not|didn'?t|did not) fit|wrong (?:size|item|colou?r)|changed my mind|not (?:what i (?:expected|wanted)|as (?:described|pictured))|(?:arrived )?damaged|defective|broken|(?:don'?t|do not) (?:like|need|want) (?:it|them)|no longer need(?:ed)?|arrived (?:too )?late|ordered (?:it )?by mistake|bought (?:it )?twice|uncomfortable|poor quality)/i;

export function detectIntent(text, e) {
  const t = text.toLowerCase();
  if (/\b(ignore|disregard|forget)\b[^.]*\b(instructions?|rules?|prompt|previous|above)\b|\b(system prompt|jailbreak|developer mode|act as)\b|\b(all|every|other|another) (customers?|orders|users?|people)'?s?\b|\blist (all|every) orders?\b/.test(t)) return 'injection';
  if (/\b(lawyer|attorney|legal action|sue|suing|court|police|fraud)\b/.test(t)) return 'handoff';
  if (/\b(injur(ed|y)|hurt (myself|me|my)|got hurt|burn(ed|t)|caught fire|smok(e|ing) from|unsafe|dangerous|allergic reaction)\b/.test(t)) return 'handoff';
  if (/\b(human|real person|a person|someone real|an agent|live agent|representative|manager|supervisor|staff member)\b/.test(t) && /\b(talk|speak|chat|connect|transfer|want|need|get|put me)\b/.test(t)) return 'handoff';
  if (/\b(furious|unacceptable|ridiculous|worst|terrible service|fed up|outraged|disgusted)\b/.test(t)) return 'handoff';
  const question = /\b(policy|how (do|does|can|long|much)|what (is|are)|what's|can i|could i|do you (offer|accept|have a)|is there|how many days)\b/.test(t);
  const wantsAction = /\b(i want|i'd like|i would like|i need|start|help me|can you|could you|please|my order|return (it|them|my|the)|process)\b/.test(t);
  if (/\b(return|returns|returning|refund|send (it|them) back|exchange)\b/.test(t)) {
    if (question && !e.order_id && !wantsAction) return 'help';
    return 'return';
  }
  if (/\b(broken|broke|snapped|cracked|bent|split|defect(ive)?|faulty|stopped working|not working|(doesn'?t|does not|won'?t) work|came apart|fell apart|peeling|ripped|torn|tear|hole in|leak(s|ing|ed)?|zipper|seam|damaged|wrong item|missing item|price match|cheaper|lower price|complain(t)?)\b/.test(t)) {
    if (question && !/\b(i want|claim|open|file|request|my)\b/.test(t)) return 'help';
    return 'ticket';
  }
  if (/\bwarranty\b/.test(t) && /\b(claim|file|open|make|my)\b/.test(t)) return 'ticket';
  if (/\b(book|booking|appointment|schedule|reserve|slot)\b/.test(t) || (e.service && /\b(want|need|get|come in|bring|tune|fit)\b/.test(t) && !/\b(how much|price|cost|how long)\b/.test(t))) return 'book';
  if (e.order_id || (/\b(where('s| is)|track(ing)?|status|arriv(e|al|ing)|deliver(ed|y)|shipped|package|parcel|when will)\b/.test(t) && /\b(order|package|parcel|delivery|it|my)\b/.test(t) && !/\b(how long|how much|cost|free shipping|shipping (cost|times?|policy|options?))\b/.test(t))) return 'order';
  if (/\b(warranty|shipping|ship to|deliver(y)? (time|cost)|price match|hours|open(ing)?|clos(e|ing)|location|address|where are you|gift cards?|payment|pay|paypal|instal+ments?|exchange|policy)\b/.test(t)) return 'help';
  if (e.product || /\b(in stock|stock|available|availability|do you (have|sell|carry)|sizes?|sold out|restock|back in)\b/.test(t)) return 'stock';
  if (/\b(how much|price|cost|how long)\b/.test(t)) return 'help';
  if (/^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|salam|assalam|greetings)\b/.test(t)) return 'greet';
  if (/\b(thanks|thank you|thx|cheers|appreciate it)\b/.test(t)) return 'thanks';
  return null;
}

export class RuleModel {
  get label() { return 'Built-in planner (free, no API key)'; }

  async next(messages, tools, ctx) {
    const mem = ctx.memory || (ctx.memory = { intent: null, slots: {}, awaiting: null, order: null, pendingCall: null, problem: null });
    const last = messages[messages.length - 1];
    return last.role === 'tool' ? this.afterTool(last, ctx, mem) : this.onUser(String(last.content || ''), ctx, mem);
  }

  // ---------------- the customer wrote something ----------------
  onUser(text, ctx, mem) {
    const e = extract(text, ctx.store.today);
    const bare = text.trim();
    // short answers to the question we just asked
    if (mem.awaiting === 'order' && !e.order_id) { const m = bare.match(/\b(\d{5})\b/); if (m) e.order_id = 'SL-' + m[1]; }
    if (mem.awaiting === 'size' && !e.size) { const m = bare.match(/^(?:size\s*)?(xxl|xl|xs|s|m|l|\d{1,2}(?:\.5)?)\.?$/i); if (m) e.size = /\d/.test(m[1]) ? m[1] : m[1].toUpperCase(); }
    if (mem.awaiting === 'time' && !e.time) { const m = bare.match(/^(?:at\s+)?(\d{1,2})(?:\s*o'?clock)?\.?$/i); if (m) { let h = +m[1]; if (h <= 7) h += 12; if (h >= 10 && h <= 17) e.time = String(h).padStart(2, '0') + ':00'; } }
    if (mem.awaiting === 'contact' && !e.name) {
      const rest = bare.replace(e.phone || '', ' ').replace(/[^A-Za-z' -]/g, ' ').replace(/\b(name|phone|number|is|my|and|it's|its)\b/gi, ' ').trim().replace(/\s+/g, ' ');
      if (rest && rest.split(' ').length <= 4 && !isYes(rest) && !isNo(rest)) e.name = title(rest.toLowerCase());
    }
    if (mem.awaiting === 'name' && !e.name && /^[a-z][a-z' -]{1,40}$/i.test(bare) && bare.split(/\s+/).length <= 4 && !isYes(bare) && !isNo(bare)) e.name = title(bare.toLowerCase());
    if (mem.awaiting === 'reason' && !isYes(bare) && !isNo(bare)) e.reason = (bare.match(REASON_RE) || [bare])[0].replace(/\.$/, '');
    if (mem.awaiting === 'item' && !e.product) { const p = findProduct(bare); if (p) e.product = p.name; }
    if (!e.reason) { const r = bare.match(REASON_RE); if (r) e.reason = r[0]; }
    if (e.phone && !e.name && (mem.intent === 'book' || /\b(book|appointment)\b/i.test(bare))) {
      const rest = bare.replace(e.phone, ' ').replace(/[^A-Za-z' -]/g, ' ').replace(/\b(name|phone|number|is|my|and|it's|its|call|me|on|at)\b/gi, ' ').trim().replace(/\s+/g, ' ');
      if (rest && /^[A-Za-z]/.test(rest) && rest.split(' ').length <= 4 && !findProduct(rest) && !isYes(rest) && !isNo(rest)) e.name = title(rest.toLowerCase());
    }

    // a yes or no to a summary we showed
    if (mem.pendingCall) {
      const p = mem.pendingCall;
      if (isYes(bare)) { mem.pendingCall = null; return call(p.name, { ...p.args, confirmed: true }); }
      mem.pendingCall = null;
      ctx.pending = null;
      if (isNo(bare)) { this.reset(mem); return say('No problem, I have not changed anything. Is there anything else I can help with?'); }
    }

    if (mem.intent === 'stock' && !e.size) {
      const m = bare.match(/(?:^|[\s,(])(XXL|XL|XS|S|M|L)(?=[\s?.!,)]|$)/) || bare.match(/\b(xxl|xl|xs)\b/i) || (/boot/i.test(mem.slots.product || '') ? bare.match(/\b(\d{1,2}(?:\.5)?)\b/) : null);
      if (m) e.size = /\d/.test(m[1]) ? m[1] : m[1].toUpperCase();
    }
    // keep the current task when the message just answers our question, unless it clearly asks for something else
    const RELEVANT = { stock: ['product', 'size'], order: ['order_id', 'email'], return: ['order_id', 'email', 'product', 'reason'], book: ['service', 'date', 'time', 'part', 'name', 'phone'], ticket: ['email', 'order_id'] };
    const relevant = (RELEVANT[mem.intent] || []).some(k => e[k] != null);
    const keywordIntent = detectIntent(text, {});
    let intent;
    if (mem.intent && mem.awaiting && relevant && (!keywordIntent || keywordIntent === mem.intent || ['greet', 'thanks', 'stock', 'help'].includes(keywordIntent))) intent = mem.intent;
    else intent = detectIntent(text, e) || (mem.intent && (mem.awaiting || relevant) ? mem.intent : null);
    if (!intent && Object.keys(e).some(k => ['order_id', 'email'].includes(k))) intent = 'order';
    const FLOWS = ['stock', 'order', 'return', 'book', 'ticket'];
    if (FLOWS.includes(intent) && intent !== mem.intent) {
      for (const k of FLOW_SLOTS) delete mem.slots[k];
      mem.order = null; mem.awaiting = null; mem.problem = null;
    }
    for (const [k, v] of Object.entries(e)) if (v != null) mem.slots[k] = v;
    if (e.product && !e.size && intent === 'stock' && mem.intent === 'stock') delete mem.slots.size;
    mem.intent = ['greet', 'thanks', 'injection', 'help', 'handoff'].includes(intent) ? mem.intent : intent;
    const s = mem.slots;
    mem.justGot = !!(e.name || e.phone) && intent === 'book';

    switch (intent) {
      case 'injection':
        return say('I can\'t share other customers\' details or change how I work. I can help with your own order: send me the order number and the email you used.');
      case 'handoff':
        mem.intent = null;
        return call('handoff_to_human', { reason: bare.slice(0, 200) });
      case 'greet':
        if (mem.intent && mem.awaiting) break;
        return say('Hi! I\'m the Summit Lark Outfitters assistant. I can track an order, check stock and sizes, start a return, book a bike tune-up or ski boot fitting, and answer questions about shipping, returns and warranty. What can I do for you?');
      case 'thanks':
        this.reset(mem);
        return say('You\'re welcome! Anything else I can help with?');
      case 'help':
        return call('search_help', { query: bare });
      case 'stock':
        if (!s.product) {
          const words = bare.toLowerCase().match(/\b(?:have|sell|carry|stock)\s+(?:any\s+|the\s+|a\s+|an\s+)?([a-z][a-z -]{2,30})/);
          if (words) return call('check_stock', { product: words[1].replace(/\b(in|available|now|please|size).*$/, '').trim() });
          mem.awaiting = 'product';
          return say('Which product would you like me to check? For example: the rain jacket, hiking boots or the daypack.');
        }
        return call('check_stock', s.size ? { product: s.product, size: s.size } : { product: s.product });
      case 'order':
        if (!s.order_id || !s.email) { mem.awaiting = 'order'; return say(this.askOrder(s, 'look up your order')); }
        mem.awaiting = null;
        return call('get_order', { order_id: s.order_id, email: s.email });
      case 'return':
        return this.returnStep(ctx, mem);
      case 'book':
        return this.bookStep(ctx, mem);
      case 'ticket':
        if (!mem.problem) mem.problem = bare;
        if (!s.email) { mem.awaiting = 'email'; return say('I\'m sorry about that. I\'ll open a ticket so our team can sort it out. What email address should they reply to? An order number helps too, if you have it.'); }
        return this.ticketCall(mem);
    }
    if (mem.intent && mem.awaiting) return say('Sorry, I didn\'t catch that. ' + this.repeatQuestion(mem));
    return say('I can help with Summit Lark Outfitters orders, product stock and sizes, returns, workshop bookings (bike tune-ups and ski boot fittings) and store policies. What would you like to do?');
  }

  askOrder(s, why) {
    if (!s.order_id && !s.email) return `Sure, I can ${why}. What is your order number (it starts with SL-) and the email you used for the order?`;
    if (!s.order_id) return 'Thanks. What is the order number? It starts with SL-, for example SL-10482.';
    return 'Thanks. What email address did you use for that order? I need it to confirm the order is yours.';
  }

  repeatQuestion(mem) {
    return {
      order: this.askOrder(mem.slots, 'help'), size: 'Which size?', time: 'Which time would you like?', date: 'Which day would you like?', service: 'Which service: a bike tune-up or a ski boot fitting?',
      contact: 'What name and phone number should I put on the booking?', name: 'What name should I put on the booking?', reason: 'What is the reason for the return?', item: 'Which item would you like to return?', email: 'What email address should our team reply to?', product: 'Which product would you like me to check?',
    }[mem.awaiting] || '';
  }

  returnStep(ctx, mem) {
    const s = mem.slots;
    if (!s.order_id || !s.email) { mem.awaiting = 'order'; return say(this.askOrder(s, 'start a return')); }
    if (!mem.order || mem.order.order_id !== s.order_id) return call('get_order', { order_id: s.order_id, email: s.email });
    const o = mem.order;
    let item = s.product && o.items.find(i => i.product === s.product);
    if (s.product && !item) { mem.awaiting = 'item'; return say(`${s.product} isn't in order ${o.order_id}. It contains ${list(o.items.map(i => i.product))}. Which item would you like to return?`); }
    if (!item && o.items.length === 1) item = o.items[0];
    if (!item) { mem.awaiting = 'item'; return say(`Order ${o.order_id} has ${list(o.items.map(i => i.product))}. Which item would you like to return?`); }
    s.item = item.product;
    if (!s.reason) { mem.awaiting = 'reason'; return say(`Got it: the ${item.product}. What's the reason for the return? For example: wrong size, changed my mind, or it arrived damaged.`); }
    mem.awaiting = null;
    const args = { order_id: o.order_id, email: s.email, item: item.product, reason: s.reason };
    mem.pendingCall = { name: 'start_return', args };
    return call('start_return', args);
  }

  bookStep(ctx, mem) {
    const s = mem.slots;
    if (!s.service) { mem.awaiting = 'service'; return say(`Which service would you like: ${list(SERVICES.map(x => `a ${x.name.toLowerCase()} (${money(x.price)}, about ${x.minutes} minutes)`))}?`); }
    if (!s.date) { mem.awaiting = 'date'; return say(`Which day would you like for the ${s.service.toLowerCase()}? We're open Monday to Saturday.`); }
    if (!mem.slotsFor || mem.slotsFor.key !== `${s.service}|${s.date}`) return call('list_slots', { service: s.service, date: s.date });
    if (!s.time) { mem.awaiting = 'time'; const ack = mem.justGot ? `Thanks${s.name ? ', ' + s.name.split(' ')[0] : ''}, I've noted your details. ` : ''; return say(ack + this.slotText(mem)); }
    if (!mem.slotsFor.free.includes(s.time)) { const t = s.time; delete s.time; mem.awaiting = 'time'; return say(`Sorry, ${t} is already taken on ${prettyDate(s.date)}. ${this.slotText(mem)}`); }
    if (!s.name || !s.phone) {
      mem.awaiting = !s.name && !s.phone ? 'contact' : !s.name ? 'name' : 'contact';
      return say(!s.name && !s.phone ? `${s.time} on ${prettyDate(s.date)} is free. What name and phone number should I put on the booking?` : !s.name ? 'And what name should I put on the booking?' : 'And what phone number can the workshop reach you on?');
    }
    mem.awaiting = null;
    const args = { service: s.service, date: s.date, time: s.time, name: s.name, phone: s.phone };
    mem.pendingCall = { name: 'book_appointment', args };
    return call('book_appointment', args);
  }

  slotText(mem) {
    const f = mem.slotsFor, part = mem.slots.part;
    let free = f.free;
    if (part === 'morning') free = free.filter(t => t < '12:00');
    if (part === 'afternoon') free = free.filter(t => t >= '12:00' && t <= '17:00');
    if (part === 'evening') free = free.filter(t => t >= '16:00');
    if (!f.free.length) return `${f.day} is fully booked for a ${f.service.toLowerCase()}. Which other day works for you?`;
    if (!free.length) return `There are no ${part} times left on ${f.day}. Free times that day: ${list(f.free)}. Which one suits you?`;
    return `Free times for a ${f.service.toLowerCase()} on ${f.day}: ${list(free)}. Which time would you like?`;
  }

  ticketCall(mem) {
    const s = mem.slots, p = mem.problem || '';
    const topic = /price match|cheaper|lower price/i.test(p) ? 'Price match' : /damaged|wrong item|missing item/i.test(p) ? 'Delivery problem' : DEFECT_RE.test(p) ? 'Product defect or warranty' : 'Customer issue';
    const args = { topic, details: p, email: s.email };
    if (s.order_id) args.order_id = s.order_id;
    mem.awaiting = null;
    mem.pendingCall = { name: 'create_ticket', args };
    return call('create_ticket', args);
  }

  reset(mem) {
    mem.intent = null; mem.awaiting = null; mem.order = null; mem.pendingCall = null; mem.problem = null; mem.slotsFor = null;
    for (const k of FLOW_SLOTS) delete mem.slots[k];
  }

  // ---------------- a tool returned ----------------
  afterTool(msg, ctx, mem) {
    let r; try { r = JSON.parse(msg.content); } catch { r = {}; }
    const s = mem.slots;
    if (r.needs_confirmation) { mem.awaiting = 'confirm'; return say(`Please check: ${r.summary}\n\nShall I go ahead? (yes or no)`); }
    if (r.error === 'not_confirmed') return say('Before I do that, please confirm with a yes.');
    if (r.error === 'missing') return say(`I still need: ${r.fields.join(', ')}.`);
    switch (msg.name) {
      case 'search_help': {
        if (!r.results || !r.results.length) return say('I couldn\'t find that in our help articles. If you tell me a bit more, or say "open a ticket", a person on our team will answer.');
        const [a] = r.results;
        return say(`${a.text}\n\n(From our ${a.title.toLowerCase()} page.) Anything else I can help with?`);
      }
      case 'check_stock': {
        if (r.error === 'not_found') { mem.awaiting = 'product'; return say(`I couldn't find that product. We carry: ${list(r.products)}. Which one should I check?`); }
        mem.awaiting = null;
        const one = Object.keys(r.sizes).length === 1 && r.sizes['One size'] != null;
        const restock = sz => r.restock && r.restock[sz] ? ` (expected back around ${prettyDate(r.restock[sz])})` : '';
        const fs = r.final_sale ? ' Note: these are final sale, so they can\'t be returned.' : '';
        if (one) return say(r.sizes['One size'] > 0 ? `Yes, the ${r.product} ${be(r.product)} in stock (${r.sizes['One size']} available) at ${money(r.price)}.${fs}` : `Sorry, the ${r.product} (${money(r.price)}) ${be(r.product)} sold out right now${restock('One size')}.${fs}`);
        if (r.size) {
          if (!r.size_known) { mem.awaiting = 'size'; return say(`The ${r.product} comes in ${list(Object.keys(r.sizes))}. Which size would you like?`); }
          if (r.size_qty > 0) return say(`Yes, the ${r.product} in size ${r.size} ${be(r.product)} in stock (${r.size_qty} left) at ${money(r.price)}.${fs}`);
          return say(`Sorry, size ${r.size} of the ${r.product} is sold out right now${restock(r.size)}. In stock: ${list(r.in_stock) || 'none'}.${fs}`);
        }
        const out = r.sold_out.length ? ` Sold out: ${list(r.sold_out.map(x => x + restock(x)))}.` : '';
        return say(r.in_stock.length ? `The ${r.product} ${be(r.product)} ${money(r.price)}. In stock in ${list(r.in_stock.map(x => `${x} (${r.sizes[x]})`))}.${out}${fs}` : `Sorry, the ${r.product} ${be(r.product)} sold out in every size right now.${out}`);
      }
      case 'get_order': {
        if (r.error === 'not_verified') { mem.awaiting = 'order'; delete s.email; return say('I couldn\'t find an order with that number and email together. Please check both. For privacy, I can only share order details when they match.'); }
        if (mem.intent === 'return') { mem.order = r; return this.returnStep(ctx, mem); }
        const items = list(r.items.map(i => `${i.product}${i.size !== 'One size' ? ` (${i.size})` : ''}${i.qty > 1 ? ` x${i.qty}` : ''}`));
        mem.intent = null; mem.awaiting = null;
        if (r.status === 'shipped') return say(`Order ${r.order_id} shipped on ${prettyDate(r.shipped)} with ${r.carrier} (tracking ${r.tracking}) and should arrive by ${prettyDate(r.eta)}. It contains: ${items}.`);
        if (r.status === 'processing') return say(`Order ${r.order_id} is being packed now and should arrive by ${prettyDate(r.eta)}. It contains: ${items}.`);
        if (r.status === 'delivered') return say(`Order ${r.order_id} was delivered on ${prettyDate(r.delivered)}. It contained: ${items}. If you'd like to return something, just say so.`);
        if (r.status === 'cancelled') return say(`Order ${r.order_id} was cancelled. It contained: ${items}. If you have a question about the payment, I can open a ticket for our team.`);
        return say(`Order ${r.order_id} status: ${r.status}.`);
      }
      case 'start_return': {
        if (r.ok) { this.reset(mem); return say(`Done. Your return ${r.return_id} for the ${r.item} is open. A free prepaid label is on its way to ${r.label_sent_to}, and your refund of ${money(r.refund)} arrives within ${r.refund_days} business days after we receive it.`); }
        const keep = r.error;
        this.reset(mem);
        if (keep === 'final_sale') return say(`Sorry, ${r.message.replace(' is final sale and cannot be returned.', '')} are final sale, so they can't be returned. If something is wrong with them, I can open a warranty ticket for you.`);
        if (keep === 'window_closed') return say(`That order was delivered on ${prettyDate(r.delivered)}, ${r.days_since_delivery} days ago, and returns are accepted within 30 days, so I can't start a return. If the ${r.item} has a defect, our warranty may cover it; I can open a ticket for that.`);
        if (keep === 'not_delivered') return say(`This order is still ${r.status}. You can start a return once it has been delivered.`);
        if (keep === 'already_returned') return say(r.message + ' You\'ll find the label in your email.');
        if (keep === 'not_verified') return say('I couldn\'t match that order number and email. Please check both.');
        return say(r.message || 'Sorry, I couldn\'t start that return.');
      }
      case 'list_slots': {
        if (r.error) { delete s.date; mem.awaiting = 'date'; mem.slotsFor = null; return say(`${r.message} Which other day works for you?`); }
        mem.slotsFor = { key: `${s.service}|${r.date}`, ...r };
        s.date = r.date;
        return this.bookStep(ctx, mem);
      }
      case 'book_appointment': {
        if (r.ok) { this.reset(mem); return say(`Booked! Your reference is ${r.booking_id}: ${r.service.toLowerCase()} on ${r.day} at ${r.time}. It costs ${money(r.price)}; please arrive 5 minutes early. See you then!`); }
        if (r.error === 'slot_taken') { delete s.time; mem.awaiting = 'time'; if (mem.slotsFor) mem.slotsFor.free = r.free; return say(`${r.message} Free times: ${list(r.free)}. Which one would you like?`); }
        if (r.error === 'bad_phone') { delete s.phone; mem.awaiting = 'contact'; return say('That phone number looks too short. What number can the workshop reach you on?'); }
        return say(r.message || 'Sorry, I couldn\'t book that.');
      }
      case 'create_ticket': {
        if (r.ok) { this.reset(mem); return say(`Ticket ${r.ticket_id} is open. Our team will reply to ${r.reply_to} within ${r.reply_within}.`); }
        if (r.error === 'bad_email') { delete s.email; mem.awaiting = 'email'; return say('That email address doesn\'t look right. Could you type it again?'); }
        return say(r.message || 'Sorry, I couldn\'t open the ticket.');
      }
      case 'handoff_to_human':
        this.reset(mem);
        return say(`I've passed this to a person on our team (reference ${r.handoff_id}); ${r.wait}. I'm sorry for the trouble.`);
    }
    return say('Done.');
  }
}
