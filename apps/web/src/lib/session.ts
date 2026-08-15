import { redirect } from "next/navigation";

import { getSession, UnauthenticatedError, type Session } from "./api";

/** Resolve the session or send the visitor to the localised sign-in page. */
export async function requireSession(locale: string): Promise<Session> {
  try {
    return await getSession();
  } catch (error) {
    if (error instanceof UnauthenticatedError) {
      redirect(`/${locale}/login`);
    }
    throw error;
  }
}

const BYTE_STEPS: Array<[number, string]> = [
  [1024 ** 3, "gigabyte"],
  [1024 ** 2, "megabyte"],
  [1024, "kilobyte"],
  [1, "byte"],
];

/**
 * Localised file size.
 *
 * Uses Intl unit formatting rather than concatenating a Latin abbreviation: a manual
 * `${n} B` renders as "B 61" inside RTL text, whereas Intl emits a correctly ordered,
 * translated unit ("61 بايت" / "61 byte").
 */
export function formatBytes(bytes: number, locale: string): string {
  const [divisor, unit] = BYTE_STEPS.find(([step]) => bytes >= step) ?? [1, "byte"];
  return new Intl.NumberFormat(locale, {
    style: "unit",
    unit,
    // Per-locale choice of form: English narrow reads well ("61B", "1.4MB") while
    // Arabic narrow abbreviates to a bare "ب", so Arabic uses the short form
    // ("61 بايت") where the unit stays unambiguous.
    unitDisplay: locale === "ar" ? "short" : "narrow",
    maximumFractionDigits: unit === "byte" ? 0 : 1,
  }).format(bytes / divisor);
}
