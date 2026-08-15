import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

/**
 * Locale negotiation and redirects.
 *
 * Next 16 renamed the `middleware` file convention to `proxy`; next-intl's
 * `createMiddleware` returns a handler with the same signature, so it slots in here
 * unchanged.
 */
export default createMiddleware(routing);

export const config = {
  // Everything except the API (rewritten to FastAPI), Next internals, and static files.
  matcher: ["/((?!api|_next|_vercel|health|.*\\..*).*)"],
};
