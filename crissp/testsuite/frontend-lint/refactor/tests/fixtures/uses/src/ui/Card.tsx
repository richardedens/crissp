import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useOrders } from "../orders/useOrders";

export type CardProps = { title: string; tone?: string; footer?: string; onOpen?: () => void };

export function Card({ title, tone, footer, onOpen }: CardProps) {
  const [open, setOpen] = useState(false);
  const orders = useOrders(title);
  const { data } = useQuery({ queryKey: [title], queryFn: () => api.orders.list(title) });
  const toggle = () => {
    setOpen(!open);
    onOpen?.();
  };
  return (
    <section className={tone} onClick={toggle}>
      {title} {orders.length} {String(data)} {footer}
    </section>
  );
}

export default Card;
