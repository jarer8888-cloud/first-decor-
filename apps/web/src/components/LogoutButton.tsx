"use client";

import { useTranslations } from "next-intl";
import { useTransition } from "react";

import { useRouter } from "@/i18n/navigation";

export function LogoutButton() {
  const t = useTranslations("nav");
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  async function signOut() {
    // Same-origin through the Next.js rewrite, so the session cookie is sent and the
    // clearing Set-Cookie is accepted by the browser.
    await fetch("/api/v1/auth/logout", { method: "POST" });
    startTransition(() => {
      router.replace("/login");
      router.refresh();
    });
  }

  return (
    <button
      type="button"
      onClick={signOut}
      disabled={isPending}
      className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm text-muted transition hover:border-brand hover:text-brand-dark disabled:opacity-60"
    >
      {t("logout")}
    </button>
  );
}
