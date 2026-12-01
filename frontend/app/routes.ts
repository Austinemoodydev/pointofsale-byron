import {
  type RouteConfig,
  index,
  layout,
  route,
} from "@react-router/dev/routes";

export default [
  route("staff-login", "routes/staff-login.tsx"),
    route("login", "routes/login.tsx"),
  route("register", "routes/register.tsx"),
  route("terms", "routes/terms.tsx"),
  route("privacy", "routes/privacy.tsx"),
  route("cookies", "routes/cookies.tsx"),
  route("acceptable-use", "routes/acceptable-use.tsx"),
  route("pwa-help", "routes/pwa-help.tsx"),

  layout("components/ProtectedRoute.tsx", [
    route("onboarding", "routes/onboarding.tsx"),
    index("routes/home.tsx"),

    route("products", "routes/products.tsx"),
    route(
      "products/new",
      "routes/products.new.tsx",
    ),

    route(
      "products/settings",
      "routes/product-settings.tsx",
    ),
    route("products/operations", "routes/product-operations.tsx"),

    route(
      "products/:id",
      "routes/products.view.tsx",
    ),

    route(
      "products/:id/edit",
      "routes/products.edit.tsx",
    ),
    route("inventory", "routes/inventory.tsx"),
    route("inventory/operations", "routes/inventory-operations.tsx"),
    route("pos", "routes/pos.tsx"),
    route("sales", "routes/sales.tsx"),
    route("promotions", "routes/promotions.tsx"),
    route("suppliers", "routes/suppliers.tsx"),
    route("customers", "routes/customers.tsx"),
    route("money", "routes/money.tsx"),
    route("accounting", "routes/accounting.tsx"),
    route("payment-settlements", "routes/payment-settlements.tsx"),
    route("payment-audit", "routes/payment-audit.tsx"),
    route("payment-approvals", "routes/payment-approvals.tsx"),
    route("hr", "routes/hr.tsx"),
    route("staff", "routes/staff.tsx"),
    route("reports", "routes/reports.tsx"),
    route("settings", "routes/settings.tsx"),
    route("platform", "routes/platform.tsx"),

  ]),
] satisfies RouteConfig;
