import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";

/**
 * Password-reset confirmation (single-use token, 30-min TTL).
 * On success the backend kills every session of the account (§22.2), so
 * the user lands on the login screen with their new password.
 */
export function ResetPassword() {
  const { t } = useTranslation();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError(t("reset.mismatch"));
      return;
    }
    setSubmitting(true);
    try {
      await api.confirmPasswordReset({ token: token.trim(), new_password: password });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("common.networkError"));
      setSubmitting(false);
    }
  }

  if (done) {
    return (
      <div className="page-narrow">
        <div className="card">
          <h1>{t("reset.successTitle")}</h1>
          <p>{t("reset.successBody")}</p>
          <Link className="btn btn-primary" to="/login">
            {t("reset.goLogin")}
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="page-narrow">
      <h1>{t("reset.title")}</h1>
      <form className="card form" onSubmit={onSubmit}>
        <label className="field">
          <span>{t("reset.tokenLabel")}</span>
          <input
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="0123456789abcdef…"
            required
          />
        </label>
        <label className="field">
          <span>{t("reset.newPassword")}</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            minLength={8}
            maxLength={128}
            required
          />
        </label>
        <label className="field">
          <span>{t("reset.confirm")}</span>
          <input
            type="password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            autoComplete="new-password"
            minLength={8}
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("common.submitting") : t("reset.submit")}
        </button>
        <p className="alt-link">
          <Link to="/forgot-password">{t("reset.resend")}</Link>
        </p>
      </form>
    </div>
  );
}
