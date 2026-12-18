import { formatDate, productName, products, services, today } from '@/lib/agent';
import type { StoreState } from '@/lib/types';

export function StoreData({ store, onAsk }: { store: StoreState; onAsk: (text: string) => void }) {
  const created = [
    ...store.returns.map(r => `Return ${r.id}: ${r.item} (${r.order_id})`),
    ...store.bookings.map(b => `Booking ${b.id}: ${b.service}, ${formatDate(b.date)} ${b.time}`),
    ...store.tickets.map(t => `Ticket ${t.id}: ${t.topic}`),
    ...store.handoffs.map(h => `Handoff ${h.id}`),
  ];
  return (
    <div className="data">
      <h4>
        Test orders <span className="muted small">(click an email to ask about that order)</span>
      </h4>
      <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Order</th><th>Email</th><th>Status</th><th>Items</th></tr>
        </thead>
        <tbody>
          {store.orders.map(o => (
            <tr key={o.id}>
              <td><code>{o.id}</code></td>
              <td>
                <button type="button" className="use" onClick={() => onAsk(`Where is my order ${o.id}? My email is ${o.email}`)}>
                  {o.email}
                </button>
              </td>
              <td>{o.status}</td>
              <td>{o.items.map(i => productName(i.sku)).join(', ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <h4>Products and stock</h4>
      <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Product</th><th>Price</th><th>Stock by size</th></tr>
        </thead>
        <tbody>
          {products.map(p => (
            <tr key={p.sku}>
              <td>{p.name}</td>
              <td>${p.price}</td>
              <td>
                {Object.entries(p.sizes).map(([s, n]) => `${s}: ${n}`).join(' · ')}
                {p.finalSale ? ' · final sale' : ''}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <h4>Workshop</h4>
      <p className="muted small">
        {services.map(s => `${s.name}: $${s.price}, about ${s.minutes} min`).join(' · ')}. Monday to Saturday, 10:00 to 17:00 starts; today is{' '}
        {formatDate(today)}.
      </p>
      <h4>Created in this chat</h4>
      <p className="muted small">
        {created.length ? created.map(c => <span key={c} className="line">{c}</span>) : 'Nothing yet. Returns, bookings and tickets appear here once the customer confirms.'}
      </p>
    </div>
  );
}
