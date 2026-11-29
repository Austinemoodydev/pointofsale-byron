import {
  isRouteErrorResponse,
  Links,
  Link,
  Meta,
  Outlet,
  Scripts,
  ScrollRestoration,
} from "react-router";

import type { Route } from "./+types/root";
import "./app.css";
import { PWAStatus } from "./components/pwa/PWAStatus";
import { AuthProvider } from "./context/AuthContext";
import { PWAProvider } from "./context/PWAContext";
import { ConfirmProvider } from "./components/ui/ConfirmDialog";
import { ToastProvider } from "./components/ui/Toast";
import { Button } from "./components/ui/Button";
export const links: Route.LinksFunction = () => [
  { rel: "manifest", href: "/manifest.webmanifest" },
  { rel: "icon", type: "image/png", sizes: "192x192", href: "/icons/dukaos-192.png" },
  { rel: "apple-touch-icon", sizes: "192x192", href: "/icons/dukaos-192.png" },
  { rel: "preconnect", href: "https://fonts.googleapis.com" },
  {
    rel: "preconnect",
    href: "https://fonts.gstatic.com",
    crossOrigin: "anonymous",
  },
  {
    rel: "stylesheet",
    href: "https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,100..900;1,14..32,100..900&display=swap",
  },
];

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="theme-color" content="#2563eb" />
        <meta name="application-name" content="DukaOS" />
        <meta name="apple-mobile-web-app-capable" content="yes" />
        <meta name="apple-mobile-web-app-status-bar-style" content="default" />
        <meta name="apple-mobile-web-app-title" content="DukaOS" />
        <meta name="mobile-web-app-capable" content="yes" />
        <Meta />
        <Links />
      </head>
      <body>
        {children}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <ConfirmProvider>
        <PWAProvider>
          <AuthProvider>
            <Outlet />
            <PWAStatus />
          </AuthProvider>
        </PWAProvider>
      </ConfirmProvider>
    </ToastProvider>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  let message = "Something went wrong";
  let details = "An unexpected error occurred.";
  let stack: string | undefined;

  if (isRouteErrorResponse(error)) {
    message = error.status === 404 ? "Page not found" : "We hit a problem";
    details =
      error.status === 404
        ? "The requested page could not be found."
        : error.statusText || details;
  } else if (import.meta.env.DEV && error && error instanceof Error) {
    details = error.message;
    stack = error.stack;
  }

  return (
    <main className="grid min-h-screen place-items-center bg-slate-50 p-4">
      <section className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-brand-50 text-xl font-bold text-brand-700">D</div>
        <p className="mt-5 text-sm font-semibold text-brand-700">DukaOS</p>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{message}</h1>
        <p className="mt-2 text-sm text-slate-600">{details}</p>
        <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
          <Button variant="secondary" onClick={() => window.location.reload()}>Try again</Button>
          <Link to="/" className="inline-flex h-10 items-center justify-center rounded-lg border border-brand-600 bg-brand-600 px-4 text-sm font-medium text-white shadow-sm hover:border-brand-700 hover:bg-brand-700">Back to dashboard</Link>
        </div>
        {stack && <pre className="mt-6 max-h-72 w-full overflow-auto rounded-lg bg-slate-950 p-4 text-left text-xs text-slate-100"><code>{stack}</code></pre>}
      </section>
    </main>
  );
}
