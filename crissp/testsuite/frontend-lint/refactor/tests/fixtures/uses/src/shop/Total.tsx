import { cost } from ".";
import { price as raw } from "../money/price";

export function Total({ amount }: { amount: number }) {
  return (
    <p>
      {cost(amount, "USD")} {raw(3)}
    </p>
  );
}
