export function total(prices: number[], discount: number): number {
  return prices.reduce((sum, p) => sum + p, 0) * (1 - discount);
}

export async function fetchTotal(id: string): Promise<number> {
  return id.length;
}

function hidden() {
  return 1;
}

export default hidden;
