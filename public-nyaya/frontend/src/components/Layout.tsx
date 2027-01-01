import { useState } from "react";
import { Link, Outlet, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";
import { LangToggle } from "../i18n/LangToggle";
import { useAuthStore } from "../state/auth";

export function Layout() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { status, me, clear } = useAuthStore();
  const [loggingOut, setLoggingOut] = useState(false);

  async function onLogout() {
    setLoggingOut(true);
    try {
      await api.logout();
    } catch (err) {
      // Even if the API call fails, the local session is gone client-side;
      // a dead cookie will 401 on the next request anyway.
      if (!(err instanceof ApiError) && import.meta.env.DEV) {
        console.warn("logout failed", err);
      }
    } finally {
      clear();
      navigate("/");
    }
  }

  return (
    <div className="layout">
      <header className="site-header">
        <span className="brand">
          <Link to="/" className="brand-link">
            {t("brand")}
          </Link>
        </span>
        <div className="header-right">
          <LangToggle />
          {status === "authenticated" && me ? (
            <nav className="header-nav">
              <Link to="/account">{me.user.email}</Link>
              <button className="link-btn" onClick={onLogout} disabled={loggingOut}>
                {t("nav.logout")}
              </button>
            </nav>
          ) : status === "anonymous" ? (
            <nav className="header-nav">
              <Link to="/login">{t("nav.signIn")}</Link>
              <Link to="/register" className="btn btn-primary btn-sm">
                {t("nav.register")}
              </Link>
            </nav>
          ) : null}
        </div>
      </header>
      <main>
        <Outlet />
      </main>
      <footer className="site-footer">{t("footer")}</footer>
    </div>
  );
}
