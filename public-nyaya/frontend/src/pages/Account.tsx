import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";
import type { Language } from "../api/types";
import { useAuthStore } from "../state/auth";

const LANGUAGES: Language[] = ["en", "ta", "fr", "hi"];

/**
 * Account settings — identity overview, profile edit (display name, phone,
 * language) and password change (arch §21.2).
 *
 * Home state/city/locality are intentionally absent from the form in Phase
 * 1: there is no public gazetteer lookup endpoint yet, so the UI cannot
 * offer valid ids (the API still validates and persists them once a
 * gazetteer API exists — later phase).
 */
export function Account() {
  const { t } = useTranslation();
  const { me, refresh } = useAuthStore();

  // RequireAuth guarantees `me` is populated before this mounts, so the
  // form initializes straight from the store; after a save the fields
  // already hold the values the user typed, so no re-sync is needed.
  const [displayName, setDisplayName] = useState(() => me?.profile?.full_name ?? "");
  const [phone, setPhone] = useState(() => me?.profile?.phone ?? "");
  const [language, setLanguage] = useState<Language>(() => me?.profile?.preferred_language ?? "en");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMsg, setProfileMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordMsg, setPasswordMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(
    null,
  );

  if (!me) return null;

  async function onSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setProfileMsg(null);
    setSavingProfile(true);
    try {
      await api.updateProfile({
        display_name: displayName,
        phone: phone.trim() === "" ? null : phone.trim(),
        language,
      });
      await refresh();
      setProfileMsg({ kind: "ok", text: t("account.profileSaved") });
    } catch (err) {
      setProfileMsg({
        kind: "err",
        text: err instanceof ApiError ? err.message : t("common.networkError"),
      });
    } finally {
      setSavingProfile(false);
    }
  }

  async function onChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPasswordMsg(null);
    setSavingPassword(true);
    try {
      await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setPasswordMsg({ kind: "ok", text: t("account.passwordChanged") });
    } catch (err) {
      setPasswordMsg({
        kind: "err",
        text: err instanceof ApiError ? err.message : t("common.networkError"),
      });
    } finally {
      setSavingPassword(false);
    }
  }

  return (
    <div className="page-narrow">
      <h1>{t("account.title")}</h1>

      <section className="card">
        <h2>{t("account.identity")}</h2>
        <dl className="kv">
          <dt>{t("account.userId")}</dt>
          <dd>{me.user.id}</dd>
          <dt>{t("account.email")}</dt>
          <dd>
            {me.user.email}{" "}
            {me.user.email_verified ? (
              <span className="badge badge-ok">{t("account.verified")}</span>
            ) : (
              <span className="badge badge-warn">{t("account.unverified")}</span>
            )}
          </dd>
          <dt>{t("account.role")}</dt>
          <dd>{t(`roles.${me.user.role}`)}</dd>
          <dt>{t("account.memberSince")}</dt>
          <dd>{new Date(me.user.created_at).toLocaleString()}</dd>
        </dl>
        <nav className="account-links">
          <Link to="/account/sessions">{t("account.sessions")}</Link>
          <Link to="/account/consents">{t("account.consents")}</Link>
        </nav>
      </section>

      <section className="card">
        <h2>{t("account.profile")}</h2>
        <form className="form" onSubmit={onSaveProfile}>
          <label className="field">
            <span>{t("account.displayName")}</span>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              minLength={1}
              maxLength={120}
              required
            />
          </label>
          <label className="field">
            <span>{t("account.phone")}</span>
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91…"
              pattern="\+[1-9]\d{7,14}"
            />
            <small className="hint">{t("account.phoneHint")}</small>
          </label>
          <label className="field">
            <span>{t("account.language")}</span>
            <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
              {LANGUAGES.map((l) => (
                <option key={l} value={l}>
                  {t(`languages.${l}`)}
                </option>
              ))}
            </select>
          </label>
          {profileMsg && (
            <p className={profileMsg.kind === "ok" ? "success" : "error"} role="alert">
              {profileMsg.text}
            </p>
          )}
          <button className="btn btn-primary" type="submit" disabled={savingProfile}>
            {savingProfile ? t("common.submitting") : t("account.saveProfile")}
          </button>
        </form>
      </section>

      <section className="card">
        <h2>{t("account.changePassword")}</h2>
        <form className="form" onSubmit={onChangePassword}>
          <label className="field">
            <span>{t("account.currentPassword")}</span>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          <label className="field">
            <span>{t("account.newPassword")}</span>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              required
            />
          </label>
          {passwordMsg && (
            <p className={passwordMsg.kind === "ok" ? "success" : "error"} role="alert">
              {passwordMsg.text}
            </p>
          )}
          <button className="btn btn-primary" type="submit" disabled={savingPassword}>
            {savingPassword ? t("common.submitting") : t("account.changePasswordSubmit")}
          </button>
        </form>
      </section>
    </div>
  );
}
