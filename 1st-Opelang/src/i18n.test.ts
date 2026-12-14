import { afterEach, describe, expect, it, vi } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync, readdirSync } from "node:fs";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function loadLocale(search = "", saved: string | null = null) {
  vi.resetModules();
  const assign = vi.fn();
  const storage = { getItem: () => saved, setItem: vi.fn() };
  vi.stubGlobal("window", {
    location: {
      search,
      href: `https://opelang.test/playground${search}#runtime`,
      assign,
    },
  });
  vi.stubGlobal("localStorage", storage);
  return { ...(await import("./i18n")), assign, storage };
}

describe("site languages", () => {
  it("defaults to English and respects explicit and saved choices", async () => {
    const { resolveLanguage, language } = await loadLocale();
    expect(language).toBe("en");
    expect(resolveLanguage("", "ja")).toBe("ja");
    expect(resolveLanguage("?lang=en", "ja")).toBe("en");
    expect(resolveLanguage("?lang=ja", "en")).toBe("ja");
    expect(resolveLanguage("?lang=unknown", null)).toBe("en");
  });

  it("keeps route, query options, and hash when switching languages", async () => {
    const { selectLanguage, assign, storage } =
      await loadLocale("?allowRecursion=1");
    selectLanguage("ja");
    expect(storage.setItem).toHaveBeenCalledWith("opelang.language", "ja");
    expect(String(assign.mock.calls[0]?.[0])).toBe(
      "https://opelang.test/playground?allowRecursion=1&lang=ja#runtime",
    );
  });

  it("preserves language in internal links when storage is unavailable", async () => {
    const { localizedHref } = await loadLocale("?lang=ja");
    expect(localizedHref("/document/samples/echo#example")).toBe(
      "/document/samples/echo?lang=ja#example",
    );
    expect(localizedHref("https://example.com")).toBe("https://example.com");
  });

  it("renders English across the home, all documentation pages, and Playground", async () => {
    await loadLocale();
    const { HomePage, DocumentPage } = await import("./SitePages");
    const { default: Playground } = await import("./App");
    const routes = [
      "",
      "/basics",
      "/operators",
      ...[
        "arithmetic",
        "bitwise",
        "arrays",
        "io",
        "logic",
        "assignment",
        "exceptions",
        "sequence",
      ].map((x) => `/operators/${x}`),
      "/dynamic-operators",
      "/evaluation-failure",
      "/operator-definitions",
      "/samples/echo",
      "/samples/quine",
    ];
    const pages = [
      createElement(HomePage),
      createElement(Playground),
      ...routes.map((path) =>
        createElement(DocumentPage, { path: `/document${path}` }),
      ),
    ];
    for (const page of pages) {
      const html = renderToStaticMarkup(page);
      // The language selector intentionally names Japanese in Japanese.
      expect(html.replaceAll("日本語", "").replaceAll("言語", "")).not.toMatch(
        /[ぁ-んァ-ヶ一-龠]/,
      );
      expect(html).toContain("?lang=en");
    }
  });

  it("retains Japanese content and navigation", async () => {
    await loadLocale("?lang=ja");
    const { DocumentPage } = await import("./SitePages");
    const html = renderToStaticMarkup(
      createElement(DocumentPage, { path: "/document/operators/io" }),
    );
    expect(html).toContain("writeとbyte変換");
    expect(html).toContain("?lang=ja");
  });

  it("localizes trace and parser messages without changing the runtime", async () => {
    await loadLocale();
    const { runtimeMessage } = await import("./runtimeMessages");
    expect(runtimeMessage("演算子 x の規則を変更してAST全体を再構築")).toBe(
      "Change operator x rules and rebuild the entire AST",
    );
    expect(runtimeMessage("式を入力してください")).toBe("Enter an expression");
  });

  it("keeps all example comments in English", () => {
    for (const name of readdirSync(new URL("../examples/", import.meta.url))) {
      if (!name.endsWith(".ope")) continue;
      const source = readFileSync(
        new URL(`../examples/${name}`, import.meta.url),
        "utf8",
      );
      expect(source).not.toMatch(/[ぁ-んァ-ヶ一-龠]/);
    }
  });
});
