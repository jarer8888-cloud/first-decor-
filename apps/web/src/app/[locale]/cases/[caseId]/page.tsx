import { getFormatter, getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DocumentUpload } from "@/components/DocumentUpload";
import { Card, StatusBadge } from "@/components/ui";
import { ApiError, countryLabel, getCase, getCountries } from "@/lib/api";
import { directionOf } from "@/i18n/routing";
import { formatBytes, requireSession } from "@/lib/session";

export default async function CaseDetailPage({
  params,
}: {
  params: Promise<{ locale: string; caseId: string }>;
}) {
  const { locale, caseId } = await params;
  const session = await requireSession(locale);

  const [t, docs, common, format] = await Promise.all([
    getTranslations({ locale, namespace: "cases" }),
    getTranslations({ locale, namespace: "documents" }),
    getTranslations({ locale, namespace: "common" }),
    getFormatter({ locale }),
  ]);

  let customsCase;
  try {
    customsCase = await getCase(caseId);
  } catch (error) {
    // A case in another organisation is reported as not found, matching the API.
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    throw error;
  }

  const countries = await getCountries();

  const meta: Array<{ label: string; value: string; ltr?: boolean }> = [
    { label: t("reference"), value: customsCase.reference, ltr: true },
    { label: t("importer"), value: customsCase.importer_name },
    {
      label: t("importerTaxId"),
      value: customsCase.importer_tax_id ?? common("none"),
      ltr: true,
    },
    {
      label: t("destination"),
      value: countryLabel(countries, customsCase.destination_country, locale),
    },
    {
      label: t("createdAt"),
      value: format.dateTime(new Date(customsCase.created_at), { dateStyle: "medium" }),
    },
  ];

  return (
    <AppShell locale={locale} session={session}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center gap-3">
          <a href={`/${locale}/cases`} className="text-sm text-brand hover:underline">
            {/* "Back" points towards the start of the reading direction. */}
            {directionOf(locale) === "rtl" ? "→" : "←"} {t("title")}
          </a>
          <StatusBadge
            status={customsCase.status}
            label={t(`statusValues.${customsCase.status}`)}
          />
        </div>

        <Card>
          <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
            {meta.map((item) => (
              <div key={item.label}>
                <dt className="text-xs text-muted">{item.label}</dt>
                <dd
                  className={`mt-0.5 text-sm font-medium text-ink ${item.ltr ? "tabular" : ""}`}
                  dir={item.ltr ? "ltr" : undefined}
                >
                  {item.value}
                </dd>
              </div>
            ))}
          </dl>
          {customsCase.notes ? (
            <p className="mt-4 border-t border-line pt-4 text-sm text-muted">
              {customsCase.notes}
            </p>
          ) : null}
        </Card>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <Card title={docs("title")} className="overflow-hidden">
            {customsCase.documents.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted">{docs("empty")}</p>
            ) : (
              <div className="-mx-5 -my-4 overflow-x-auto">
                <table className="w-full min-w-[44rem] border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-line text-xs text-muted">
                      <th className="px-5 py-3 text-start font-medium">
                        {docs("chooseKind")}
                      </th>
                      <th className="px-5 py-3 text-start font-medium">{docs("fileName")}</th>
                      <th className="px-5 py-3 text-start font-medium">{docs("size")}</th>
                      <th className="px-5 py-3 text-start font-medium">{docs("checksum")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("status")}</th>
                      <th className="px-5 py-3 text-end font-medium">{common("actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {customsCase.documents.map((document) => (
                      <tr key={document.id} className="border-b border-line last:border-0">
                        <td className="px-5 py-3 text-ink">{docs(`kinds.${document.kind}`)}</td>
                        {/* dir=auto keeps a mixed-script filename from disturbing
                            the surrounding layout. */}
                        <td
                          className="max-w-[16rem] truncate px-5 py-3 text-ink"
                          dir="auto"
                          title={document.original_filename}
                        >
                          {document.original_filename}
                        </td>
                        <td className="whitespace-nowrap px-5 py-3 text-muted tabular">
                          {formatBytes(document.size_bytes, locale)}
                        </td>
                        {/* Truncated for scanning; the full digest is the integrity record. */}
                        <td
                          className="px-5 py-3 font-mono text-xs text-muted"
                          dir="ltr"
                          title={document.sha256}
                        >
                          {document.sha256.slice(0, 12)}…
                        </td>
                        <td className="px-5 py-3">
                          <StatusBadge
                            status={document.status}
                            label={docs(`statusValues.${document.status}`)}
                          />
                        </td>
                        <td className="whitespace-nowrap px-5 py-3 text-end">
                          <a
                            href={`/api/v1/documents/${document.id}/download`}
                            className="font-medium text-brand hover:underline"
                          >
                            {common("download")}
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title={docs("uploadTitle")}>
            <DocumentUpload caseId={customsCase.id} />
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
