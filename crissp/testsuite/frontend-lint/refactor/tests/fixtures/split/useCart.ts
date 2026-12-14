import { useQuery } from "@tanstack/react-query";

export function useCart(owner: string) {
  const { data } = useQuery({ queryKey: ["carts", owner], queryFn: () => fetch(`/api/carts/${owner}`) });
  return data;
}
