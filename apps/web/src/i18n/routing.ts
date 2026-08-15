import { defineRouting } from "next-intl/routing";

export const locales = ["ar", "en"] as const;
export type AppLocale = (typeof locales)[number];

/** Arabic is the default locale; English is the second. */
export const routing = defineRouting({
  locales,
  defaultLocale: "ar",
  // Always prefix so the active locale is unambiguous in every URL (/ar/..., /en/...).
  localePrefix: "always",
});

export function directionOf(locale: string): "rtl" | "ltr" {
  return locale === "ar" ? "rtl" : "ltr";
}
