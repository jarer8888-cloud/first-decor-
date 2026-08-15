import { getTranslations } from "next-intl/server";

import { AppShell } from "@/components/AppShell";
import { AuthForm } from "@/components/AuthForm";
import { Card } from "@/components/ui";

export default async function LoginPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "auth" });

  return (
    <AppShell locale={locale}>
      <div className="mx-auto max-w-md">
        <Card title={t("loginTitle")} description={t("loginSubtitle")}>
          <AuthForm mode="login" />
          <p className="mt-4 text-xs text-muted">
            {t("noAccount")}{" "}
            <a href={`/${locale}/register`} className="font-medium text-brand hover:underline">
              {t("goToRegister")}
            </a>
          </p>
        </Card>
      </div>
    </AppShell>
  );
}
