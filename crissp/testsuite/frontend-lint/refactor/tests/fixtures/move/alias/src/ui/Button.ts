import { total } from "../money/total";

export function button(label: string): string {
  return `${label} ${total([1, 2])}`;
}
