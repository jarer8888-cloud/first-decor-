import { getTranslations } from "next-intl/server";

import { AppShell } from "@/components/AppShell";
import { AuthForm } from "@/components/AuthForm";
import { Card } from "@/components/ui";

export default async function RegisterPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "auth" });

  return (
    <AppShell locale={locale}>
      <div className="mx-auto max-w-md">
        <Card title={t("registerTitle")} description={t("registerSubtitle")}>
          <AuthForm mode="register" />
          <p className="mt-4 text-xs text-muted">
            {t("haveAccount")}{" "}
            <a href={`/${locale}/login`} className="font-medium text-brand hover:underline">
              {t("goToLogin")}
            </a>
          </p>
        </Card>
      </div>
    </AppShell>
  );
}
