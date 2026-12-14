export function price(kind: string, amount: number): number {
  if (kind === "a") {
    return amount;
  }
  if (kind === "b") {
    return amount * 2;
  }
  if (kind === "c") {
    return amount * 3;
  }
  return 0;
}
