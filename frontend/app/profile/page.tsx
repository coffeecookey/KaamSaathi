// Profile screen: the technician's onboarding answers, a link back to
// onboarding to edit them, and the logout button.
"use client";

import Link from "next/link";
import LogoutButton from "@/components/LogoutButton";
import { t } from "@/lib/i18n";
import type { Technician } from "@/lib/types";
import { useAuthGuard } from "@/lib/useAuthGuard";

export default function ProfilePage() {
  const { profile, ready, logout } = useAuthGuard();

  if (!ready || !profile) return null;

  return (
    <main className="auth-page">
      <h1>{t("profile.heading")}</h1>
      <ProfileSummary profile={profile} />
      <Link className="upload-form__submit profile__edit" href="/onboarding">
        {t("profile.edit")}
      </Link>
      <div className="profile__actions">
        <Link className="new-problem-button" href="/">
          {t("profile.backToChat")}
        </Link>
        <LogoutButton onLogout={() => void logout()} />
      </div>
    </main>
  );
}

/** The four onboarding answers plus the account email, as labelled rows. */
function ProfileSummary({ profile }: { profile: Technician }) {
  const languages = profile.other_languages.map((tag) => t(`lang.${tag}`)).join(", ");
  return (
    <dl className="profile__summary">
      <ProfileRow label={t("profile.name")} value={profile.name ?? "—"} />
      <ProfileRow label={t("profile.age")} value={profile.age ? String(profile.age) : "—"} />
      <ProfileRow
        label={t("profile.preferredLanguage")}
        value={profile.preferred_language ? t(`lang.${profile.preferred_language}`) : "—"}
      />
      <ProfileRow label={t("profile.otherLanguages")} value={languages || t("profile.noneSelected")} />
      <ProfileRow label={t("profile.email")} value={profile.email} />
    </dl>
  );
}

/** One label/value row of the profile summary. */
function ProfileRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="profile__row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
