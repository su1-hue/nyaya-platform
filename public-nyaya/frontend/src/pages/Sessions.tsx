import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";
import { useAuthStore } from "../state/auth";

/**
 * Active sessions (arch §21.2) — list, revoke one, or log out everywhere.
 * `ip_range` is always null: only a salted hash of the IP is stored
 * (§22.4), so no raw address is ever displayed.
 */
export function Sessions() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const clear = useAuthStore((s) => s.clear);

  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: sessions, isLoading } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api.listSessions(),
  });

  const invalidate = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["sessions"] });
  }, [queryClient]);

  async function kill(sessionId: string) {
    setBusyId(sessionId);
    setError(null);
    try {
      await api.killSession(sessionId);
      invalidate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("common.networkError"));
    } finally {
      setBusyId(null);
    }
  }

  async function logoutAll() {
    setError(null);
    try {
      await api.logoutAll();
      clear();
      navigate("/login");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("common.networkError"));
    }
  }

  return (
    <div className="page-narrow">
      <h1>{t("sessions.title")}</h1>
      <p className="hint">
        <Link to="/account">{t("sessions.back")}</Link>
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="card">
        {isLoading ? (
          <p className="muted">{t("common.loading")}</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>{t("sessions.device")}</th>
                <th>{t("sessions.created")}</th>
                <th>{t("sessions.lastSeen")}</th>
                <th>{t("sessions.action")}</th>
              </tr>
            </thead>
            <tbody>
              {(sessions ?? []).map((s) => (
                <tr key={s.id}>
                  <td>
                    {s.device_hint ?? t("sessions.unknownDevice")}
                    {s.current && (
                      <span className="badge badge-ok">{t("sessions.current")}</span>
                    )}
                  </td>
                  <td>{new Date(s.created_at).toLocaleString()}</td>
                  <td>{new Date(s.last_seen_at).toLocaleString()}</td>
                  <td>
                    {!s.current && (
                      <button
                        className="btn btn-danger"
                        onClick={() => kill(s.id)}
                        disabled={busyId === s.id}
                      >
                        {t("sessions.revoke")}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="row-actions">
          <button className="btn btn-danger" onClick={logoutAll}>
            {t("sessions.logoutAll")}
          </button>
        </div>
      </div>
    </div>
  );
}
