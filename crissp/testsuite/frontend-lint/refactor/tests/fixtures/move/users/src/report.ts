import { format, total } from "./money";

export const report = (prices: number[]): string => `${format(prices)} (${total(prices)})`;
