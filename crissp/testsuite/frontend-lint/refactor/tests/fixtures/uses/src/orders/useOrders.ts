import { useEffect, useState } from "react";

export function useOrders(customer: string, page = 1) {
  const [rows, setRows] = useState<string[]>([]);
  useEffect(() => {
    fetch(`/api/orders?customer=${customer}&page=${page}`).then(() => setRows([]));
  }, [customer, page]);
  return rows;
}
