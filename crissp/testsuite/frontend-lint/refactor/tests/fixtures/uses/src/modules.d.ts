// the little of React and a query client the fixture needs (a fixture has no node_modules)
declare module "react" {
  export function lazy<T>(load: () => Promise<{ default: T }>): T;
  export function useState<T>(first: T): [T, (next: T) => void];
  export function useEffect(run: () => void, deps: unknown[]): void;
}
declare module "@tanstack/react-query" {
  export function useQuery<T>(options: { queryKey: unknown[]; queryFn: () => Promise<T> }): { data?: T };
}
