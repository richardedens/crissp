function listPrice(kind: string, amount: number): number | null {
  if (kind === "a") {
    return amount;
  }
  return kind === "b" ? amount * 2 : null;
}

function bulkPrice(kind: string, amount: number): number {
  return kind === "c" ? amount * 3 : 0;
}

export function price(kind: string, amount: number): number {
  return listPrice(kind, amount) ?? bulkPrice(kind, amount);
}
