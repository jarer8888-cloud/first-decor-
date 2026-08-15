"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { ErrorNote, Field, buttonClass, inputClass } from "@/components/ui";
import type { Country } from "@/lib/api";

export function NewCaseForm({ destinations }: { destinations: Country[] }) {
  const t = useTranslations("cases");
  const common = useTranslations("common");
  const errors = useTranslations("errors");
  const locale = useLocale();
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);

  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);

    const form = new FormData(event.currentTarget);
    const taxId = String(form.get("importer_tax_id") ?? "").trim();
    const notes = String(form.get("notes") ?? "").trim();

    try {
      const response = await fetch("/api/v1/cases", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          reference: String(form.get("reference") ?? "").trim(),
          importer_name: String(form.get("importer_name") ?? "").trim(),
          importer_tax_id: taxId || null,
          destination_country: String(form.get("destination_country") ?? ""),
          notes: notes || null,
        }),
      });

      if (response.ok) {
        formRef.current?.reset();
        router.refresh();
        return;
      }
      if (response.status === 409) {
        setError(errors("duplicateReference"));
      } else if (response.status === 422) {
        setError(errors("unsupportedDestination"));
      } else if (response.status === 401) {
        setError(errors("sessionExpired"));
      } else {
        setError(errors("generic"));
      }
    } catch {
      setError(errors("generic"));
    } finally {
      setPending(false);
    }
  }

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-4">
      <Field label={t("reference")}>
        <input
          name="reference"
          required
          dir="ltr"
          placeholder={t("referencePlaceholder")}
          className={`${inputClass} tabular`}
        />
      </Field>

      <Field label={t("importer")}>
        <input
          name="importer_name"
          required
          minLength={2}
          placeholder={t("importerPlaceholder")}
          className={inputClass}
        />
      </Field>

      <Field label={`${t("importerTaxId")} (${common("optional")})`}>
        <input name="importer_tax_id" dir="ltr" className={`${inputClass} tabular`} />
      </Field>

      <Field label={t("destination")} hint={t("destinationHelp")}>
        {/* Options come from the API's supported-destination list, not a hardcoded set. */}
        <select name="destination_country" required className={inputClass} defaultValue="">
          <option value="" disabled>
            —
          </option>
          {destinations.map((country) => (
            <option key={country.alpha2} value={country.alpha2}>
              {locale === "ar" ? country.name_ar : country.name_en} ({country.alpha2})
            </option>
          ))}
        </select>
      </Field>

      <Field label={`${t("notes")} (${common("optional")})`}>
        <textarea name="notes" rows={2} className={inputClass} />
      </Field>

      {error ? <ErrorNote>{error}</ErrorNote> : null}

      <button type="submit" disabled={pending} className={`${buttonClass} w-full`}>
        {t("create")}
      </button>
    </form>
  );
}
