export function report(rows: { name: string; amount: number }[], title: string) {
  const names = rows.map((r) => r.name.trim()).filter((n) => n.length > 0);
  const sorted = [...names].sort();
  const unique = sorted.filter((n, i) => n !== sorted[i - 1]);
  let sum = 0;
  for (const row of rows) {
    if (row.amount > 0) {
      sum += row.amount;
    }
  }
  const heading = title.toUpperCase();
  return `${heading}: ${unique.join(", ")} (${sum})`;
}
