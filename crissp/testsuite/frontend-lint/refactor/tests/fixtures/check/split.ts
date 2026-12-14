function part1(kind: string, amount: number): number | null {
  if (kind === "a") {
    return amount;
  }
  return kind === "b" ? amount * 2 : null;
}

function part2(kind: string, amount: number): number {
  return kind === "c" ? amount * 3 : 0;
}

export function price(kind: string, amount: number): number {
  return part1(kind, amount) ?? part2(kind, amount);
}
