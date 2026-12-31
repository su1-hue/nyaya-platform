import { useTranslation } from "react-i18next";

const FEATURE_KEYS = ["zeroStorage", "traceableAi", "honestDiscovery"] as const;

export function Landing() {
  const { t } = useTranslation();
  return (
    <section className="landing">
      <div className="hero">
        <h1>{t("hero.title")}</h1>
        <p className="subtitle">{t("hero.subtitle")}</p>
        <div className="cta-row">
          <a className="btn btn-primary" href="#features">
            {t("hero.ctaPrimary")}
          </a>
          <a className="btn btn-secondary" href="#features">
            {t("hero.ctaSecondary")}
          </a>
        </div>
      </div>
      <div className="features" id="features">
        {FEATURE_KEYS.map((key) => (
          <article className="feature-card" key={key}>
            <h2>{t(`features.${key}.title`)}</h2>
            <p>{t(`features.${key}.body`)}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
