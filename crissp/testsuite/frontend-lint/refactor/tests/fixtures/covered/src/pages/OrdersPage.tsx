function total(prices: number[]) {
  return prices.reduce((sum, price) => sum + price, 0);
}

export function OrdersPage() {
  return <h1>Orders: {total([1, 2])}</h1>;
}
