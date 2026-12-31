import { Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { LangToggle } from "../i18n/LangToggle";

export function Layout() {
  const { t } = useTranslation();
  return (
    <div className="layout">
      <header className="site-header">
        <span className="brand">{t("brand")}</span>
        <LangToggle />
      </header>
      <main>
        <Outlet />
      </main>
      <footer className="site-footer">{t("footer")}</footer>
    </div>
  );
}
