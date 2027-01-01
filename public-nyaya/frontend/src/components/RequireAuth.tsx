/**
 * Route guard for authenticated pages.
 *
 * Checks the zustand auth store (hydrated from `/users/me` at app boot).
 * Anonymous users are redirected to /login; the loading state renders a
 * spinner so a slow first fetch never flashes the login screen.
 */

import { useEffect } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuthStore } from "../state/auth";

export function RequireAuth() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { status, refresh } = useAuthStore();

  useEffect(() => {
    if (status === "loading") {
      void refresh();
    }
  }, [status, refresh]);

  useEffect(() => {
    if (status === "anonymous") {
      navigate("/login", { replace: true });
    }
  }, [status, navigate]);

  if (status !== "authenticated") {
    return (
      <div className="page-narrow">
        <p className="muted">{t("common.loading")}</p>
      </div>
    );
  }

  return <Outlet />;
}
