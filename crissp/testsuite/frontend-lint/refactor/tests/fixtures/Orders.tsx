import { forwardRef, memo, useCallback, useState } from "react";

export function total(lines: { price: number }[]): number {
  return lines.reduce((sum, l) => sum + l.price, 0);
}

export const useOrders = () => {
  const [orders, setOrders] = useState<string[]>([]);
  const add = useCallback((id: string) => setOrders((o) => [...o, id]), []);
  return { orders, add };
};

export const Row = memo(function Row({ id }: { id: string }) {
  return <li>{id}</li>;
});

export const Field = forwardRef<HTMLInputElement>((props, ref) => <input ref={ref} {...props} />);

export default function Orders() {
  const { orders } = useOrders();
  return <ul>{orders.map((id) => <Row key={id} id={id} />)}</ul>;
}

class Store {
  load(): string[] {
    return [];
  }
}

export const store = new Store();
