"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { ErrorNote, Field, buttonClass, inputClass } from "@/components/ui";
import type { DocumentKind } from "@/lib/api";

const KINDS: DocumentKind[] = [
  "commercial_invoice",
  "packing_list",
  "bill_of_lading",
  "certificate_of_origin",
  "product_catalog",
  "technical_datasheet",
  "other",
];

const ACCEPT = [
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/tiff",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-excel",
  "text/csv",
].join(",");

export function DocumentUpload({ caseId }: { caseId: string }) {
  const t = useTranslations("documents");
  const errors = useTranslations("errors");
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);

  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const form = new FormData(event.currentTarget);
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) {
      setError(errors("noFileSelected"));
      return;
    }

    setPending(true);
    try {
      // Multipart posted through the Next.js rewrite; the session cookie rides along
      // because the request is same-origin.
      const response = await fetch(`/api/v1/cases/${caseId}/documents`, {
        method: "POST",
        body: form,
      });

      if (response.ok) {
        formRef.current?.reset();
        router.refresh();
        return;
      }

      const status = response.status;
      if (status === 409) setError(errors("duplicateFile"));
      else if (status === 415) setError(errors("unsupportedFileType"));
      else if (status === 413) setError(errors("fileTooLarge"));
      else if (status === 400) setError(errors("emptyFile"));
      else if (status === 401) setError(errors("sessionExpired"));
      else setError(errors("generic"));
    } catch {
      setError(errors("generic"));
    } finally {
      setPending(false);
    }
  }

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-4">
      <Field label={t("chooseKind")}>
        <select name="kind" required className={inputClass} defaultValue="commercial_invoice">
          {KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {t(`kinds.${kind}`)}
            </option>
          ))}
        </select>
      </Field>

      <Field label={t("chooseFile")} hint={t("allowedTypes")}>
        <input
          name="file"
          type="file"
          required
          accept={ACCEPT}
          className="block w-full cursor-pointer rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink file:me-3 file:rounded file:border-0 file:bg-brand-tint file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-brand-dark"
        />
      </Field>

      {error ? <ErrorNote>{error}</ErrorNote> : null}

      <button type="submit" disabled={pending} className={`${buttonClass} w-full`}>
        {pending ? t("uploading") : t("upload")}
      </button>
    </form>
  );
}
