export type Price = number;

const VAT = 1.21;

export function total(prices: Price[]): Price {
  return prices.reduce((sum, price) => sum + price, 0) * VAT;
}

export function format(prices: Price[]): string {
  return total(prices).toFixed(2);
}
