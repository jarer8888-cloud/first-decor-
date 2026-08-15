import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { LocaleSwitcher } from "@/components/LocaleSwitcher";
import { LogoutButton } from "@/components/LogoutButton";
import type { Session } from "@/lib/api";

/**
 * Page chrome. The disclaimer is part of the shell rather than an individual page,
 * so no screen in the product can appear without it (CLAUDE.md rules 5 and 6).
 */
export async function AppShell({
  locale,
  session,
  children,
}: {
  locale: string;
  session?: Session;
  children: ReactNode;
}) {
  const t = await getTranslations({ locale, namespace: "app" });
  const nav = await getTranslations({ locale, namespace: "nav" });
  const auth = await getTranslations({ locale, namespace: "auth" });

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-4 px-6 py-4">
          <a
            href={`/${locale}/cases`}
            className="flex items-center gap-2.5 text-base font-semibold text-ink"
          >
            <span
              aria-hidden="true"
              className="grid size-8 place-items-center rounded-md bg-brand text-sm font-bold text-white"
            >
              ج
            </span>
            {t("shortName")}
          </a>

          {session ? (
            <nav className="text-sm text-muted">
              <a
                href={`/${locale}/cases`}
                className="rounded px-2 py-1 transition hover:bg-brand-tint hover:text-brand-dark"
              >
                {nav("cases")}
              </a>
            </nav>
          ) : null}

          <div className="ms-auto flex flex-wrap items-center gap-3">
            {session ? (
              <span className="text-sm text-muted">
                {auth("signedInAs")}{" "}
                <strong className="font-medium text-ink">{session.user.full_name}</strong>
                <span className="text-muted"> · {session.organization.name}</span>
              </span>
            ) : null}
            <LocaleSwitcher />
            {session ? <LogoutButton /> : null}
          </div>
        </div>
      </header>

      <div className="border-b border-amber-200 bg-amber-50">
        <p className="mx-auto w-full max-w-6xl px-6 py-2.5 text-xs leading-relaxed text-amber-900">
          {t("disclaimer")}
        </p>
      </div>

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-8">{children}</main>

      <footer className="border-t border-line bg-surface">
        <p className="mx-auto w-full max-w-6xl px-6 py-4 text-xs text-muted">
          {t("phaseNotice")}
        </p>
      </footer>
    </div>
  );
}
