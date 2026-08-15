import { getFormatter, getTranslations } from "next-intl/server";

import { AppShell } from "@/components/AppShell";
import { NewCaseForm } from "@/components/NewCaseForm";
import { Card, StatusBadge } from "@/components/ui";
import { countryLabel, getCases, getDestinationCountries } from "@/lib/api";
import { requireSession } from "@/lib/session";

export default async function CasesPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const session = await requireSession(locale);

  const [t, common, format] = await Promise.all([
    getTranslations({ locale, namespace: "cases" }),
    getTranslations({ locale, namespace: "common" }),
    getFormatter({ locale }),
  ]);
  const [cases, destinations] = await Promise.all([getCases(), getDestinationCountries()]);

  return (
    <AppShell locale={locale} session={session}>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-4">
          <div>
            <h1 className="text-lg font-semibold text-ink">{t("title")}</h1>
            <p className="mt-1 text-sm text-muted">{t("subtitle")}</p>
          </div>

          {cases.length === 0 ? (
            <Card>
              <p className="py-6 text-center text-sm text-muted">{t("empty")}</p>
            </Card>
          ) : (
            <Card className="overflow-hidden">
              <div className="-mx-5 -my-4 overflow-x-auto">
                <table className="w-full min-w-[40rem] border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-line text-start text-xs text-muted">
                      <th className="px-5 py-3 text-start font-medium">{t("reference")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("importer")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("destination")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("status")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("documentCount")}</th>
                      <th className="px-5 py-3 text-start font-medium">{t("createdAt")}</th>
                      <th className="px-5 py-3 text-end font-medium">{common("actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cases.map((customsCase) => (
                      <tr key={customsCase.id} className="border-b border-line last:border-0">
                        <td className="px-5 py-3 font-medium text-ink tabular" dir="ltr">
                          {customsCase.reference}
                        </td>
                        <td className="px-5 py-3 text-ink">{customsCase.importer_name}</td>
                        <td className="px-5 py-3 text-muted">
                          {countryLabel(destinations, customsCase.destination_country, locale)}
                        </td>
                        <td className="px-5 py-3">
                          <StatusBadge
                            status={customsCase.status}
                            label={t(`statusValues.${customsCase.status}`)}
                          />
                        </td>
                        <td className="px-5 py-3 text-muted tabular">
                          {format.number(customsCase.document_count)}
                        </td>
                        <td className="px-5 py-3 text-muted">
                          {format.dateTime(new Date(customsCase.created_at), {
                            dateStyle: "medium",
                          })}
                        </td>
                        <td className="px-5 py-3 text-end">
                          <a
                            href={`/${locale}/cases/${customsCase.id}`}
                            className="font-medium text-brand hover:underline"
                          >
                            {t("openCase")}
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>

        <Card title={t("newTitle")}>
          <NewCaseForm destinations={destinations} />
        </Card>
      </div>
    </AppShell>
  );
}
