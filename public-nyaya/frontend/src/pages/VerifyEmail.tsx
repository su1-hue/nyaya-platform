import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";

/**
 * Email verification — the token arrives by email (30-min TTL, single use).
 * The user pastes it here; unknown/consumed/expired all map to the same
 * 404 `auth.token_invalid` (no oracle, arch §21.1).
 */
export function VerifyEmail() {
  const { t } = useTranslation();
  const [token, setToken] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.verifyEmail(token.trim());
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
          <h1>{t("verify.successTitle")}</h1>
          <p>{t("verify.successBody")}</p>
          <Link className="btn btn-primary" to="/login">
            {t("verify.goLogin")}
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="page-narrow">
      <h1>{t("verify.title")}</h1>
      <form className="card form" onSubmit={onSubmit}>
        <p className="hint">{t("verify.hint")}</p>
        <label className="field">
          <span>{t("verify.tokenLabel")}</span>
          <input
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="0123456789abcdef…"
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("common.submitting") : t("verify.submit")}
        </button>
      </form>
    </div>
  );
}
