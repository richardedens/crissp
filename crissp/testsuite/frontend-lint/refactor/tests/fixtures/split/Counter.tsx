import { useState } from "react";

export function Counter({ step }: { step: number }) {
  const [count, setCount] = useState(0);
  const label = `${count} of ${step}`;
  const add = () => setCount(count + step);
  return <button onClick={add}>{label}</button>;
}
