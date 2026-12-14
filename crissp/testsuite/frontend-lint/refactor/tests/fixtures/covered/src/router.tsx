import { lazy } from "react";
import { Route } from "react-router-dom";
import { OrdersPage as Orders } from "@/pages/OrdersPage";

const OrderDetail = lazy(() => import("./pages/OrderDetail"));

export const routes = [{ path: "/orders/:id", Component: OrderDetail }, { path: "/about", lazy: () => import("./pages/About") }];

export function AppRoutes() {
  return <Route path="/orders" element={<Orders />} />;
}
