import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { api, ApiError } from "../api/client";
import type { ConsentPurpose } from "../api/types";

/**
 * Consent centre (arch §21.2) — latest ledger state per purpose with
 * grant/withdrawal timestamps and the consequence of withdrawing.
 * Withdrawal is append-only: the API inserts a new `consented=0` row,
 * audits it, and enqueues the consent-sweep job; the response carries the
 * authoritative `effect` string, which we show after the fact.
 */
const PURPOSES: ConsentPurpose[] = [
  "platform_terms",
  "ai_processing",
  "drive_access",
  "lawyer_contact",
  "marketing",
];

export function Consents() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<ConsentPurpose | null>(null);
  const [confirming, setConfirming] = useState<ConsentPurpose | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: consents, isLoading } = useQuery({
    queryKey: ["consents"],
    queryFn: () => api.listConsents(),
  });

  const byPurpose = new Map((consents ?? []).map((c) => [c.purpose, c]));

  async function withdraw(purpose: ConsentPurpose) {
    setPending(purpose);
    setError(null);
    try {
      await api.withdrawConsent(purpose);
      setConfirming(null);
      void queryClient.invalidateQueries({ queryKey: ["consents"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("common.networkError"));
      setConfirming(null);
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="page-narrow">
      <h1>{t("consents.title")}</h1>
      <p className="hint">
        <Link to="/account">{t("consents.back")}</Link>
      </p>
      <p className="hint">{t("consents.intro")}</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="card">
        {isLoading ? (
          <p className="muted">{t("common.loading")}</p>
        ) : (
          <ul className="consent-list">
            {PURPOSES.map((purpose) => {
              const state = byPurpose.get(purpose);
              const granted = state?.granted ?? false;
              return (
                <li key={purpose} className="consent-item">
                  <div className="consent-head">
                    <strong>{t(`consents.purposes.${purpose}`)}</strong>
                    {state ? (
                      granted ? (
                        <span className="badge badge-ok">{t("consents.granted")}</span>
                      ) : (
                        <span className="badge badge-warn">{t("consents.withdrawn")}</span>
                      )
                    ) : (
                      <span className="badge">{t("consents.neverGranted")}</span>
                    )}
                  </div>
                  <p className="hint">{t(`consents.effects.${purpose}`)}</p>
                  {state && (
                    <p className="hint consent-meta">
                      {t("consents.version")}: {state.version} ·{" "}
                      {t("consents.grantedAt")}: {new Date(state.granted_at).toLocaleString()}
                      {state.withdrawn_at &&
                        ` · ${t("consents.withdrawnAt")}: ${new Date(state.withdrawn_at).toLocaleString()}`}
                    </p>
                  )}
                  {granted && (
                    <div className="row-actions">
                      {confirming === purpose ? (
                        <>
                          <p className="warn">{t("consents.confirmQuestion")}</p>
                          <button
                            className="btn btn-danger"
                            onClick={() => withdraw(purpose)}
                            disabled={pending === purpose}
                          >
                            {pending === purpose
                              ? t("common.submitting")
                              : t("consents.confirmWithdraw")}
                          </button>
                          <button className="btn btn-secondary" onClick={() => setConfirming(null)}>
                            {t("consents.cancel")}
                          </button>
                        </>
                      ) : (
                        <button
                          className="btn btn-danger"
                          onClick={() => setConfirming(purpose)}
                        >
                          {t("consents.withdraw")}
                        </button>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
