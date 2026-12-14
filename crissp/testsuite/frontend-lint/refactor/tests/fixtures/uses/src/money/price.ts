// a plain function, used through a renamed re-export, a barrel of barrels and a renamed import
export function price(amount: number, currency = "EUR", rounding?: number) {
  return `${amount.toFixed(rounding ?? 2)} ${currency}`;
}
