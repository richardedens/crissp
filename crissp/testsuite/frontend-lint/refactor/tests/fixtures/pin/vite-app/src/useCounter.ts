import { useState } from "react";

export function useCounter(start: number, step = 1) {
  const [count, setCount] = useState(start);
  return { count, up: () => setCount((c) => c + step) };
}
