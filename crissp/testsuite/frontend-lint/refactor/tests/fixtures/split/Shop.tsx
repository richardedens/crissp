import { useEffect, useState } from "react";

type Order = { id: string; title: string; price: number; qty: number };

export function Shop({ customer, onPick }: { customer: string; onPick: (id: string) => void }) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    setLoading(true);
    fetch(`/api/customers/${customer}/orders`)
      .then((r) => r.json())
      .then((found: Order[]) => {
        setOrders(found);
        setLoading(false);
      });
  }, [customer]);
  const reload = () => setOrders([]);

  const total = orders.reduce((sum, o) => {
    const line = o.price * o.qty;
    return line > 100 ? sum + line * 0.9 : sum + line;
  }, 0);

  return (
    <section>
      <h1>{customer}</h1>
      {loading ? <p>Loading</p> : null}
      <ul>
        {orders.map((order) => (
          <li key={order.id} onClick={() => onPick(order.id)}>
            {order.title}
            <span>{order.qty > 1 ? `${order.qty} x` : ""}</span>
          </li>
        ))}
      </ul>
      <p>Total {total}</p>
      <button onClick={reload}>Reload</button>
    </section>
  );
}
