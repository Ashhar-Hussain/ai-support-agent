// Demo data for a made-up outdoor-gear store. Dates are relative to "today",
// so the live demo always has recent orders and future appointment slots.

export const STORE = {
  name: 'Summit Lark Outfitters',
  address: '42 Alder Street',
  hours: 'Monday to Saturday, 10:00 to 18:00 (closed Sunday)',
  returnDays: 30,
};

export const PRODUCTS = [
  { sku: 'RJ-100', name: 'Ridgeline Rain Jacket', price: 129, aliases: ['ridgeline rain jacket', 'rain jacket', 'ridgeline', 'raincoat', 'rain coat', 'jacket'], sizes: { S: 4, M: 0, L: 7, XL: 2 }, restockDays: { M: 9 } },
  { sku: 'HB-200', name: 'Granite Peak Hiking Boots', price: 159, aliases: ['granite peak hiking boots', 'granite peak', 'hiking boots', 'hiking shoes', 'boots'], sizes: { 7: 2, 8: 5, 9: 0, 10: 3, 11: 1, 12: 0 }, restockDays: { 9: 6 } },
  { sku: 'DP-300', name: 'Summit 30L Daypack', price: 89, aliases: ['summit 30l daypack', 'summit 30l', '30l daypack', 'daypack', 'day pack', 'backpack', 'rucksack'], sizes: { 'One size': 12 } },
  { sku: 'TP-400', name: 'Trailblazer Trekking Poles', price: 59, aliases: ['trailblazer trekking poles', 'trekking poles', 'hiking poles', 'walking poles', 'trailblazer', 'poles'], sizes: { 'One size': 0 }, restockDays: { 'One size': 9 } },
  { sku: 'DV-500', name: 'Alpine Down Vest', price: 119, aliases: ['alpine down vest', 'down vest', 'puffer vest', 'gilet', 'vest'], sizes: { S: 0, M: 3, L: 5 } },
  { sku: 'TN-600', name: 'Basecamp 2-Person Tent', price: 249, aliases: ['basecamp 2-person tent', 'basecamp tent', '2-person tent', 'two person tent', 'basecamp', 'tent'], sizes: { 'One size': 4 } },
  { sku: 'SK-700', name: 'Merino Crew Socks', price: 19, aliases: ['merino crew socks', 'merino socks', 'wool socks', 'crew socks', 'socks'], sizes: { S: 20, M: 15, L: 0 }, finalSale: true },
  { sku: 'WF-800', name: 'Cascade Water Filter', price: 39, aliases: ['cascade water filter', 'water filter', 'cascade', 'filter'], sizes: { 'One size': 25 } },
];

export const SERVICES = [
  { id: 'bike-tune-up', name: 'Bike tune-up', minutes: 60, price: 65, aliases: ['bike tune-up', 'bike tune up', 'tune-up', 'tune up', 'tuneup', 'bike service', 'bicycle', 'bike'] },
  { id: 'ski-boot-fitting', name: 'Ski boot fitting', minutes: 45, price: 40, aliases: ['ski boot fitting', 'boot fitting', 'ski boots', 'ski fitting', 'fitting', 'ski'] },
];

export const TIMES = ['10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00', '17:00'];

export const HELP = [
  { id: 'shipping', title: 'Shipping', text: 'Standard shipping is free on orders over $75 and takes 3 to 5 business days; under $75 it costs $6.95. Express shipping costs $15 and arrives in 2 business days. Orders placed before 2 pm ship the same business day.' },
  { id: 'returns', title: 'Returns and refunds', text: 'You can return unworn items with their tags within 30 days of delivery for a full refund to the original payment method. Return shipping is free with our prepaid label. Final-sale items, such as socks, cannot be returned. Refunds arrive within 5 business days after we receive the return.' },
  { id: 'exchanges', title: 'Exchanges', text: 'To exchange for a different size or colour, start a return for the item and place a new order; this is the fastest way to get the new item. If the new item costs the same, we refund the new order\'s shipping.' },
  { id: 'warranty', title: 'Warranty', text: 'All gear has a 1-year warranty against manufacturing defects. Tent poles and trekking poles have a 3-year warranty. Normal wear and accidental damage are not covered. To claim, open a ticket with photos of the problem.' },
  { id: 'price-match', title: 'Price match', text: 'We match the price of an identical, in-stock item at a major retailer within 14 days of your purchase. Open a ticket with a link to the lower price.' },
  { id: 'store', title: 'Store hours and location', text: 'Our store at 42 Alder Street is open Monday to Saturday from 10:00 to 18:00 and closed on Sunday. Workshop services are by appointment.' },
  { id: 'workshop', title: 'Workshop services', text: 'Bike tune-up: $65, about 60 minutes. Ski boot fitting: $40, about 45 minutes. Book a time Monday to Saturday between 10:00 and 17:00.' },
  { id: 'gift-cards', title: 'Gift cards', text: 'Gift cards come in amounts from $25 to $500, never expire and can be used online or in the store.' },
  { id: 'payment', title: 'Payment methods', text: 'We accept Visa, Mastercard, American Express, PayPal and gift cards. Orders over $100 can be paid in 4 interest-free instalments.' },
];

export function addDays(iso, n) {
  const d = new Date(iso + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
export function daysBetween(a, b) {
  return Math.round((new Date(b + 'T12:00:00Z') - new Date(a + 'T12:00:00Z')) / 86400000);
}
export function weekday(iso) {
  return ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'][new Date(iso + 'T12:00:00Z').getUTCDay()];
}
export function prettyDate(iso) {
  const d = new Date(iso + 'T12:00:00Z');
  return `${weekday(iso).slice(0, 3)} ${d.getUTCDate()} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()]}`;
}
export function localToday() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

// A small deterministic hash so the same slots are taken every time for a given day.
function hash(s) { let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }

export function createStore(today) {
  const d = n => addDays(today, n);
  const orders = [
    { id: 'SL-10482', email: 'maya.chen@example.com', name: 'Maya Chen', placed: d(-5), status: 'shipped', carrier: 'UPS', tracking: '1Z84A9X60312345678', shipped: d(-3), eta: d(2), items: [{ sku: 'RJ-100', size: 'L', qty: 1, price: 129 }] },
    { id: 'SL-10477', email: 'omar.farooq@example.com', name: 'Omar Farooq', placed: d(-17), status: 'delivered', delivered: d(-12), items: [{ sku: 'HB-200', size: '10', qty: 1, price: 159 }] },
    { id: 'SL-10391', email: 'lena.ortiz@example.com', name: 'Lena Ortiz', placed: d(-52), status: 'delivered', delivered: d(-46), items: [{ sku: 'TN-600', size: 'One size', qty: 1, price: 249 }] },
    { id: 'SL-10501', email: 'sam.taylor@example.com', name: 'Sam Taylor', placed: d(-1), status: 'processing', eta: d(5), items: [{ sku: 'DP-300', size: 'One size', qty: 1, price: 89 }] },
    { id: 'SL-10455', email: 'maya.chen@example.com', name: 'Maya Chen', placed: d(-9), status: 'delivered', delivered: d(-6), items: [{ sku: 'SK-700', size: 'M', qty: 3, price: 19 }, { sku: 'WF-800', size: 'One size', qty: 1, price: 39 }] },
    { id: 'SL-10512', email: 'priya.nair@example.com', name: 'Priya Nair', placed: d(-2), status: 'cancelled', items: [{ sku: 'DV-500', size: 'M', qty: 1, price: 119 }] },
  ];
  const taken = new Set();
  for (let k = 1; k <= 30; k++) {
    const day = d(k);
    for (const s of SERVICES) for (const t of TIMES) if (hash(`${day}|${t}|${s.id}`) % 100 < 38) taken.add(`${s.id}|${day}|${t}`);
  }
  return { today, orders, taken, bookings: [], tickets: [], returns: [], handoffs: [], counter: 4100 };
}
