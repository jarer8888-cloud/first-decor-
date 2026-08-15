"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { ErrorNote, Field, buttonClass, inputClass } from "@/components/ui";

/**
 * Sign-in / registration. Posted client-side through the Next.js rewrite so the
 * browser receives the session cookie directly.
 */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const t = useTranslations("auth");
  const errors = useTranslations("errors");
  const locale = useLocale();
  const router = useRouter();

  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);

    const form = new FormData(event.currentTarget);
    const body =
      mode === "register"
        ? {
            organization_name: String(form.get("organization_name") ?? ""),
            full_name: String(form.get("full_name") ?? ""),
            email: String(form.get("email") ?? ""),
            password: String(form.get("password") ?? ""),
            preferred_locale: locale,
          }
        : {
            email: String(form.get("email") ?? ""),
            password: String(form.get("password") ?? ""),
          };

    try {
      const response = await fetch(`/api/v1/auth/${mode}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      });

      if (response.ok) {
        router.replace("/cases");
        router.refresh();
        return;
      }
      if (response.status === 401) {
        setError(errors("invalidCredentials"));
      } else if (response.status === 409) {
        setError(String((await response.json()).detail ?? errors("generic")));
      } else if (response.status === 422) {
        setError(mode === "register" ? t("passwordHint") : errors("generic"));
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
    <form onSubmit={submit} className="space-y-4" noValidate>
      {mode === "register" ? (
        <>
          <Field label={t("organizationName")}>
            <input name="organization_name" required minLength={2} className={inputClass} />
          </Field>
          <Field label={t("fullName")}>
            <input name="full_name" required minLength={2} className={inputClass} />
          </Field>
        </>
      ) : null}

      <Field label={t("email")}>
        <input
          name="email"
          type="email"
          required
          autoComplete="email"
          dir="ltr"
          className={inputClass}
        />
      </Field>

      <Field label={t("password")} hint={mode === "register" ? t("passwordHint") : undefined}>
        <input
          name="password"
          type="password"
          required
          minLength={mode === "register" ? 10 : 1}
          autoComplete={mode === "register" ? "new-password" : "current-password"}
          dir="ltr"
          className={inputClass}
        />
      </Field>

      {error ? <ErrorNote>{error}</ErrorNote> : null}

      <button type="submit" disabled={pending} className={`${buttonClass} w-full`}>
        {pending ? t("loginAction") + "…" : mode === "register" ? t("registerAction") : t("loginAction")}
      </button>
    </form>
  );
}
