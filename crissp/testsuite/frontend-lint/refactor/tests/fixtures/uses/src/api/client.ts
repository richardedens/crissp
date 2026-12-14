export const api = {
  orders: { list: (customer: string) => fetch(`/api/orders/${customer}`).then((r) => r.json()) },
};
