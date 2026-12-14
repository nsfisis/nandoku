import messages from "./messages.en.json";

export type Language = "en" | "ja";
export function resolveLanguage(
  search: string,
  saved: string | null,
): Language {
  const requested = new URLSearchParams(search).get("lang");
  return (requested ?? saved) === "ja" ? "ja" : "en";
}

function initialLanguage(): Language {
  if (typeof window === "undefined") return "en";
  let saved: string | null = null;
  try {
    saved = localStorage.getItem("opelang.language");
  } catch {
    /* Storage may be disabled. */
  }
  return resolveLanguage(window.location.search, saved);
}

export const language = initialLanguage();
export function t(text: string): string {
  return language === "ja"
    ? text
    : ((messages as Record<string, string>)[text] ?? text);
}

export function selectLanguage(next: Language): void {
  try {
    localStorage.setItem("opelang.language", next);
  } catch {
    /* The URL still preserves the selection. */
  }
  const url = new URL(window.location.href);
  url.searchParams.set("lang", next);
  window.location.assign(url);
}

export function localizedHref(href: string): string {
  if (!href.startsWith("/")) return href;
  const url = new URL(href, "https://opelang.local");
  url.searchParams.set("lang", language);
  return `${url.pathname}${url.search}${url.hash}`;
}
