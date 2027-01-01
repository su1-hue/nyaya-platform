import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError, TERMS_VERSION } from "../api/client";
import type { ConsentPurpose, Language } from "../api/types";

const OPTIONAL_PURPOSES: ConsentPurpose[] = [
  "ai_processing",
  "drive_access",
  "lawyer_contact",
  "marketing",
];

const LANGUAGES: Language[] = ["en", "ta", "fr", "hi"];

export function Register() {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<Language>("en");
  const [role, setRole] = useState<"citizen" | "lawyer">("citizen");
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [granted, setGranted] = useState<Set<ConsentPurpose>>(new Set());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggle(purpose: ConsentPurpose) {
    setGranted((prev) => {
      const next = new Set(prev);
      if (next.has(purpose)) next.delete(purpose);
      else next.add(purpose);
      return next;
    });
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!termsAccepted) {
      setError(t("register.termsRequired"));
      return;
    }
    setSubmitting(true);
    try {
      await api.register({
        email,
        password,
        language,
        role,
        terms_version_accepted: TERMS_VERSION,
        consents: [
          { purpose: "platform_terms", granted: true },
          ...OPTIONAL_PURPOSES.filter((p) => granted.has(p)).map((purpose) => ({
            purpose,
            granted: true,
          })),
        ],
      });
      navigate("/verify-email");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "auth.terms_outdated") {
          setError(t("register.termsOutdated"));
        } else if (err.code === "auth.email_exists") {
          setError(t("register.emailExists"));
        } else if (err.status === 429) {
          setError(t("register.rateLimited"));
        } else {
          setError(err.message);
        }
      } else {
        setError(t("common.networkError"));
      }
      setSubmitting(false);
    }
  }

  return (
    <div className="page-narrow">
      <h1>{t("register.title")}</h1>
      <form className="card form" onSubmit={onSubmit} noValidate>
        <label className="field">
          <span>{t("register.email")}</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
        </label>
        <label className="field">
          <span>{t("register.password")}</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
          <small className="hint">{t("register.passwordHint")}</small>
        </label>
        <label className="field">
          <span>{t("register.language")}</span>
          <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
            {LANGUAGES.map((l) => (
              <option key={l} value={l}>
                {t(`languages.${l}`)}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="field">
          <legend>{t("register.role")}</legend>
          <label>
            <input
              type="radio"
              name="role"
              checked={role === "citizen"}
              onChange={() => setRole("citizen")}
            />{" "}
            {t("register.roleCitizen")}
          </label>
          <label>
            <input
              type="radio"
              name="role"
              checked={role === "lawyer"}
              onChange={() => setRole("lawyer")}
            />{" "}
            {t("register.roleLawyer")}
          </label>
        </fieldset>

        <div className="consent-block">
          <label className="consent-row required">
            <input
              type="checkbox"
              checked={termsAccepted}
              onChange={(e) => setTermsAccepted(e.target.checked)}
            />
            <span>
              {t("register.terms")} <code>{TERMS_VERSION}</code>
            </span>
          </label>
          <p className="hint">{t("register.optionalConsents")}</p>
          {OPTIONAL_PURPOSES.map((purpose) => (
            <label key={purpose} className="consent-row">
              <input
                type="checkbox"
                checked={granted.has(purpose)}
                onChange={() => toggle(purpose)}
              />
              <span>
                {t(`consents.purposes.${purpose}`)} —{" "}
                <em>{t(`consents.effects.${purpose}`)}</em>
              </span>
            </label>
          ))}
        </div>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("common.submitting") : t("register.submit")}
        </button>
        <p className="alt-link">
          {t("register.haveAccount")}{" "}
          <a href="/login">{t("register.signIn")}</a>
        </p>
      </form>
    </div>
  );
}
