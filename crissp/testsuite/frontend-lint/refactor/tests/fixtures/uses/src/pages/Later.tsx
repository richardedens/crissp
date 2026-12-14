import { lazy } from "react";

const LazyCard = lazy(() => import("../ui/Card"));

export function Later() {
  return <LazyCard title="Lazy" />;
}
