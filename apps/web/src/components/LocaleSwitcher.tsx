"use client";

import { useLocale, useTranslations } from "next-intl";
import { useTransition } from "react";

import { usePathname, useRouter } from "@/i18n/navigation";
import { locales } from "@/i18n/routing";

/** Switches locale while staying on the current page. */
export function LocaleSwitcher() {
  const t = useTranslations("nav");
  const active = useLocale();
  // Returns the path without the locale prefix, with dynamic segments already
  // resolved (e.g. /cases/<id>), so switching locale keeps the current record.
  const pathname = usePathname();
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  const labels: Record<string, string> = { ar: t("arabic"), en: t("english") };

  return (
    <div
      className="inline-flex overflow-hidden rounded-md border border-line bg-surface"
      role="group"
      aria-label={t("language")}
    >
      {locales.map((locale) => {
        const isActive = locale === active;
        return (
          <button
            key={locale}
            type="button"
            lang={locale}
            disabled={isPending || isActive}
            aria-current={isActive ? "true" : undefined}
            onClick={() =>
              startTransition(() => {
                router.replace(pathname, { locale });
              })
            }
            className={`px-3 py-1.5 text-sm transition ${
              isActive
                ? "bg-brand text-white"
                : "text-muted hover:bg-brand-tint hover:text-brand-dark"
            }`}
          >
            {labels[locale]}
          </button>
        );
      })}
    </div>
  );
}
