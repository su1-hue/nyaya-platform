import { useTranslation } from "react-i18next";

export function LangToggle() {
  const { i18n, t } = useTranslation();
  const next = i18n.language === "en" ? "ta" : "en";
  return (
    <button
      type="button"
      className="lang-toggle"
      onClick={() => void i18n.changeLanguage(next)}
    >
      {t("langToggle")}
    </button>
  );
}
