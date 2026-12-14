function price2(kind: string, amount: number): number {
  return kind === "c" ? amount * 3 : 0;
}

export function price(kind: string, amount: number): number {
  if (kind === "a") {
    return amount;
  }
  return kind === "b" ? amount * 2 : price2(kind, amount);
}
