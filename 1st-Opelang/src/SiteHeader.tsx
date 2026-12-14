import { t, localizedHref, language, selectLanguage } from "./i18n";
type SitePage = "home" | "document" | "playground";

type SiteHeaderProps = {
  active: SitePage;
  title?: string;
};

const navigation = [
  { id: "home", label: t("概要"), href: "/" },
  { id: "document", label: t("ドキュメント"), href: "/document" },
  { id: "playground", label: "Playground", href: "/playground" },
] as const;

export function SiteHeader({ active, title }: SiteHeaderProps) {
  return (
    <header className="masthead site-header">
      <label className="language-picker">
        <span className="language-picker-label">Language / 言語</span>
        <select
          aria-label="Language / 言語"
          value={language}
          onChange={(event) =>
            selectLanguage(event.currentTarget.value === "ja" ? "ja" : "en")
          }
        >
          <option value="en" lang="en">
            English
          </option>
          <option value="ja" lang="ja">
            日本語
          </option>
        </select>
      </label>
      <a
        className="wordmark"
        href={localizedHref("/")}
        aria-label={t("Opelang ホーム")}
      >
        <span className="wordmark-mark" aria-hidden="true">
          {"{+}"}
        </span>
        <span>opelang</span>
      </a>

      {title && (
        <div className="runtime-title">
          <strong>{title}</strong>
        </div>
      )}

      <nav className="site-navigation" aria-label={t("メインナビゲーション")}>
        {navigation.map((item) => (
          <a
            href={localizedHref(item.href)}
            key={item.id}
            aria-current={active === item.id ? "page" : undefined}
          >
            {item.label}
          </a>
        ))}
      </nav>
      <details className="site-menu">
        <summary aria-label={t("メニューを開く")}>
          <span aria-hidden="true">☰</span>
          <span>Menu</span>
        </summary>
        <nav aria-label={t("メインナビゲーション")}>
          {navigation.map((item) => (
            <a
              href={localizedHref(item.href)}
              key={item.id}
              aria-current={active === item.id ? "page" : undefined}
            >
              {item.label}
            </a>
          ))}
        </nav>
      </details>
    </header>
  );
}
