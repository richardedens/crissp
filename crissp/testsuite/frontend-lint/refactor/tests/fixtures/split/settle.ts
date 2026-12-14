export function settle(entries: number[], limit: number) {
  let balance = 0;
  let carried = 0;
  let rounds = 0;
  for (const entry of entries) {
    balance += entry - carried;
    carried = balance > limit ? balance - limit : 0;
    rounds += carried > 0 ? 1 : 0;
  }
  if (carried > 0) {
    balance -= carried;
  }
  return { balance, carried, rounds };
}
