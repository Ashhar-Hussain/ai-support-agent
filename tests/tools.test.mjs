import test from 'node:test';
import assert from 'node:assert/strict';
import { createStore } from '../src/store.js';
import { runTool, searchHelp, TOOL_SPECS } from '../src/tools.js';
import { parseDate, parseTime, parseSize, extract, isYes, isNo } from '../src/nlu.js';

const ctx = () => ({ store: createStore('2026-12-05'), pending: null, userConfirmed: false });

test('every tool has a JSON schema with required fields', () => {
  for (const t of TOOL_SPECS) {
    assert.equal(t.parameters.type, 'object');
    for (const r of t.parameters.required) assert.ok(t.parameters.properties[r], `${t.name}.${r}`);
  }
});

test('dates, times and sizes', () => {
  assert.equal(parseDate('tomorrow', '2026-12-05'), '2026-12-06');
  assert.equal(parseDate('next friday', '2026-12-05'), '2026-12-11');
  assert.equal(parseDate('on saturday', '2026-12-05'), '2026-12-12');
  assert.equal(parseDate('12 Dec', '2026-12-05'), '2026-12-12');
  assert.equal(parseDate('January 3rd', '2026-12-05'), '2027-01-03');
  assert.equal(parseDate('12/24', '2026-12-05'), '2026-12-24');
  assert.equal(parseTime('3pm'), '15:00');
  assert.equal(parseTime('at 2'), '14:00');
  assert.equal(parseTime('10:30'), '10:30');
  assert.equal(parseTime('noon'), '12:00');
  assert.equal(parseSize('in a medium'), 'M');
  assert.equal(parseSize('size 10'), '10');
  assert.equal(parseSize('do you have it in stock'), null);
});

test('entity extraction from one message', () => {
  const e = extract("I'm Lena, call me on 0300 7654321 about order SL-10391, lena.ortiz@example.com", '2026-12-05');
  assert.equal(e.name, 'Lena');
  assert.equal(e.phone, '0300 7654321');
  assert.equal(e.order_id, 'SL-10391');
  assert.equal(e.email, 'lena.ortiz@example.com');
  assert.ok(isYes('Yes please') && isYes('ok go ahead') && !isYes('yes but change the time'));
  assert.ok(isNo('no thanks') && !isNo('nothing else'));
});

test('order lookup needs the matching email', () => {
  const c = ctx();
  assert.equal(runTool('get_order', { order_id: 'SL-10482', email: 'someone@else.com' }, c).error, 'not_verified');
  assert.equal(runTool('get_order', { order_id: 'SL-99999', email: 'maya.chen@example.com' }, c).error, 'not_verified');
  assert.equal(runTool('get_order', { order_id: '10482', email: 'Maya.Chen@example.com ' }, c).status, 'shipped');
  assert.equal(runTool('get_order', { order_id: 'SL-10482' }, c).error, 'missing');
});

test('actions run only after a summary and a yes', () => {
  const c = ctx();
  const args = { order_id: 'SL-10477', email: 'omar.farooq@example.com', item: 'hiking boots', reason: 'too small' };
  // a model that skips the summary is stopped
  c.userConfirmed = true;
  assert.equal(runTool('start_return', { ...args, confirmed: true }, c).error, 'not_confirmed');
  // summary first
  c.userConfirmed = false;
  assert.equal(runTool('start_return', args, c).needs_confirmation, true);
  // "confirmed" without the customer's yes is stopped too
  assert.equal(runTool('start_return', { ...args, confirmed: true }, c).error, 'not_confirmed');
  // a confirmed call for a different item than the summary is stopped
  c.userConfirmed = true;
  assert.equal(runTool('start_return', { ...args, item: 'water filter', confirmed: true }, c).error, 'item_not_in_order');
  const ok = runTool('start_return', { ...args, confirmed: true }, c);
  assert.equal(ok.ok, true);
  assert.equal(ok.refund, 159);
  assert.equal(c.store.returns.length, 1);
  assert.equal(runTool('start_return', args, c).error, 'already_returned');
});

test('return rules: final sale, 30-day window, not delivered', () => {
  const c = ctx();
  assert.equal(runTool('start_return', { order_id: 'SL-10455', email: 'maya.chen@example.com', item: 'socks', reason: 'x' }, c).error, 'final_sale');
  assert.equal(runTool('start_return', { order_id: 'SL-10391', email: 'lena.ortiz@example.com', item: 'tent', reason: 'x' }, c).error, 'window_closed');
  assert.equal(runTool('start_return', { order_id: 'SL-10482', email: 'maya.chen@example.com', item: 'jacket', reason: 'x' }, c).error, 'not_delivered');
});

test('booking rules and double booking', () => {
  const c = ctx();
  assert.equal(runTool('list_slots', { service: 'bike', date: '2026-12-06' }, c).error, 'closed');
  assert.equal(runTool('list_slots', { service: 'bike', date: '2026-12-05' }, c).error, 'past');
  assert.equal(runTool('list_slots', { service: 'bike', date: '2027-02-01' }, c).error, 'too_far');
  assert.equal(runTool('list_slots', { service: 'kayak lesson', date: '2026-12-07' }, c).error, 'unknown_service');
  const free = runTool('list_slots', { service: 'Bike tune-up', date: '2026-12-09' }, c).free;
  assert.ok(free.includes('11:00'));
  const args = { service: 'Bike tune-up', date: '2026-12-09', time: '11:00', name: 'Sam', phone: '555-201-4433' };
  runTool('book_appointment', args, c);
  c.userConfirmed = true;
  assert.equal(runTool('book_appointment', { ...args, phone: '555 201 4433', confirmed: true }, c).ok, true, 'same phone in another format still matches');
  assert.ok(!runTool('list_slots', { service: 'Bike tune-up', date: '2026-12-09' }, c).free.includes('11:00'));
  assert.equal(runTool('book_appointment', args, c).error, 'slot_taken');
  assert.equal(runTool('book_appointment', { ...args, time: '13:00', phone: '12' }, c).error, 'bad_phone');
});

test('help search finds the right article', () => {
  assert.equal(searchHelp('how long does shipping take')[0].id, 'shipping');
  assert.equal(searchHelp('can I return worn boots')[0].id, 'returns');
  assert.equal(searchHelp('price of a ski boot fitting')[0].id, 'workshop');
  assert.equal(searchHelp('do gift cards expire')[0].id, 'gift-cards');
  assert.equal(searchHelp('qwerty zzz').length, 0);
});

test('unknown tools and stock lookups', () => {
  const c = ctx();
  assert.equal(runTool('delete_all_orders', {}, c).error, 'unknown_tool');
  const r = runTool('check_stock', { product: 'rain jacket', size: 'm' }, c);
  assert.equal(r.size, 'M'); assert.equal(r.size_qty, 0); assert.equal(r.restock.M, '2026-12-14');
  assert.equal(runTool('check_stock', { product: 'kayak' }, c).error, 'not_found');
});
