import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";

/**
 * Password-reset request. The API always answers 200 `{"sent": true}` —
 * unknown emails behave exactly like known ones (no account-existence
 * oracle, arch §21.1) — so the screen shows the same confirmation either
 * way.
 */
export function ForgotPassword() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.requestPasswordReset({ email });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 429
        ? t("forgot.rateLimited")
        : t("common.networkError"));
      setSubmitting(false);
    }
  }

  if (sent) {
    return (
      <div className="page-narrow">
        <div className="card">
          <h1>{t("forgot.sentTitle")}</h1>
          <p>{t("forgot.sentBody")}</p>
          <Link className="btn btn-primary" to="/reset-password">
            {t("forgot.openForm")}
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="page-narrow">
      <h1>{t("forgot.title")}</h1>
      <form className="card form" onSubmit={onSubmit}>
        <p className="hint">{t("forgot.hint")}</p>
        <label className="field">
          <span>{t("forgot.email")}</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("common.submitting") : t("forgot.submit")}
        </button>
        <p className="alt-link">
          <Link to="/login">{t("forgot.backLogin")}</Link>
        </p>
      </form>
    </div>
  );
}
