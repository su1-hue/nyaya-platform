import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";
import { useAuthStore } from "../state/auth";

export function Login() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useAuthStore((s) => s.refresh);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.login({ email, password });
      await refresh();
      navigate("/account");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "auth.locked") {
          setError(t("login.locked"));
        } else if (err.status === 429) {
          setError(t("login.rateLimited"));
        } else {
          // 401 auth.invalid_credentials — deliberately generic (no oracle).
          setError(t("login.invalidCredentials"));
        }
      } else {
        setError(t("common.networkError"));
      }
      setSubmitting(false);
    }
  }

  return (
    <div className="page-narrow">
      <h1>{t("login.title")}</h1>
      <form className="card form" onSubmit={onSubmit}>
        <label className="field">
          <span>{t("login.email")}</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
        </label>
        <label className="field">
          <span>{t("login.password")}</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("common.submitting") : t("login.submit")}
        </button>
        <p className="alt-link">
          <a href="/forgot-password">{t("login.forgot")}</a>
        </p>
        <p className="alt-link">
          {t("login.noAccount")} <Link to="/register">{t("login.register")}</Link>
        </p>
      </form>
    </div>
  );
}
