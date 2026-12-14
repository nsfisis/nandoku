import { t, language } from "./i18n";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import PlaygroundPage from "./App";
import { DocumentPage, HomePage } from "./SitePages";
import "./styles.css";
import "./site.css";

function setPageMetadata(title: string, description: string) {
  document.documentElement.lang = language;
  document.title = title;
  document
    .querySelector('meta[name="description"]')
    ?.setAttribute("content", description);
}

function getPage() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/playground") {
    setPageMetadata(
      "Opelang Playground",
      t("Opelangのコードを実行し、ASTと評価過程を観察できるブラウザ実行環境"),
    );
    return <PlaygroundPage />;
  }
  if (
    path === "/docs" ||
    path === "/document" ||
    path.startsWith("/document/")
  ) {
    const documentPath = path === "/docs" ? "/document" : path;
    setPageMetadata(
      t("ドキュメント / Opelang"),
      t(
        "説明を読み、サンプルコードを編集・実行しながらOpelangを学ぶドキュメント",
      ),
    );
    return <DocumentPage path={documentPath} />;
  }
  setPageMetadata(
    "Opelang",
    t("実行中に演算子規則とASTを書き換える難解プログラミング言語 Opelang"),
  );
  return <HomePage />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>{getPage()}</StrictMode>,
);
