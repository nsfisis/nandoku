import { t, localizedHref, language } from "./i18n";
import { runtimeMessage } from "./runtimeMessages";
import { EnglishLessonBody } from "./EnglishLessonBody";
import { useEffect, useState } from "react";
import { createBrowserProgramSession } from "./browserRuntime";
import {
  DEFAULT_OPERATOR_CONFIG,
  isRuntimeException,
  isUnitValue,
  type RuntimeValue,
} from "./parser";
import { SiteHeader } from "./SiteHeader";
import quineSource from "../examples/14-quine.ope?raw";

type LessonId =
  | "overview"
  | "basics"
  | "operators"
  | "operator-arithmetic"
  | "operator-bitwise"
  | "operator-arrays"
  | "operator-io"
  | "operator-logic"
  | "operator-assignment"
  | "operator-exceptions"
  | "operator-sequence"
  | "dynamic-operators"
  | "evaluation-failure"
  | "operator-definitions"
  | "sample-quine"
  | "sample-echo";

type DocumentLesson = {
  id: LessonId;
  group: string;
  path: string;
  label: string;
  title: string;
  summary: string;
  source: string;
  stdin?: string;
};

const documentLessons: readonly DocumentLesson[] = [
  {
    id: "overview",
    group: t("基本"),
    path: "/document",
    label: t("はじめに"),
    title: t("Opelangのプログラム"),
    summary: t(
      "Opelangは、演算子の優先度と結合方向を実行中に変更できる式指向の難解プログラミング言語です。",
    ),
    source: ["x <- 20 ;", "y <- 22 ;", "x + y"].join("\n"),
  },
  {
    id: "basics",
    group: t("基本"),
    path: "/document/basics",
    label: t("値と変数"),
    title: t("値、変数、式"),
    summary: t(
      "ソース全体が一つの式です。複数の処理は連接演算子 ; でつなぎます。",
    ),
    source: [
      "(* Create an array and update an element. *)",
      "items <- 1, 2, 3, 4 ;",
      "items @ 2 <- 30 ;",
      "items",
    ].join("\n"),
  },
  {
    id: "operators",
    group: t("標準演算子"),
    path: "/document/operators",
    label: t("一覧と優先度"),
    title: t("標準演算子の優先度"),
    summary: t(
      "優先度が大きい演算子から部分木を作ります。同じ優先度では左結合の演算子を優先します。",
    ),
    source: [
      "value <- 2 + 3 * 4 ;",
      "skipped <- 0 ;",
      "0 && (skipped <- 1) ;",
      "value + skipped",
    ].join("\n"),
  },
  {
    id: "operator-arithmetic",
    group: t("標準演算子"),
    path: "/document/operators/arithmetic",
    label: t("算術"),
    title: t("算術演算子"),
    summary: t(
      "+、-、*、/は数値を受け取ります。0除算も例外にはならず、JavaScriptのnumberと同じ特殊値を返します。",
    ),
    source: ["positive <- 1 / 0 ;", "zero <- 0 / 0 ;", "positive, zero"].join(
      "\n",
    ),
  },
  {
    id: "operator-bitwise",
    group: t("標準演算子"),
    path: "/document/operators/bitwise",
    label: t("bit演算"),
    title: t("32-bit bit演算子"),
    summary: t(
      "bit演算では数値を32-bit整数へ変換します。シフト量は下位5 bitだけを使用します。",
    ),
    source: [
      "fraction <- 5.9 << 1 ;",
      "wrappedShift <- 1 << 33 ;",
      "unsigned <- -1 >>> 1 ;",
      "fraction, wrappedShift, unsigned",
    ].join("\n"),
  },
  {
    id: "operator-arrays",
    group: t("標準演算子"),
    path: "/document/operators/arrays",
    label: t("配列"),
    title: t("配列演算子"),
    summary: t(
      ",で配列を構成し、#で反復し、@で要素を取得します。要素数とindexには制約があります。",
    ),
    source: ["items <- (10, 20) # 2 ;", "items @ 3"].join("\n"),
  },
  {
    id: "operator-io",
    group: t("標準演算子"),
    path: "/document/operators/io",
    label: t("入出力"),
    title: t("readとwrite"),
    summary: t(
      "readとwriteはstream番号を左辺に取ります。ブラウザとCLIでは数値をbyteへ変換して入出力します。",
    ),
    source: ["1 ! 72.9, 105.2, 10.8"].join("\n"),
    stdin: "Opelang",
  },
  {
    id: "operator-logic",
    group: t("標準演算子"),
    path: "/document/operators/logic",
    label: t("短絡評価"),
    title: t("&&と||"),
    summary: t(
      "&&と||は左辺だけで結果が決まるときに右辺を評価しません。数値0だけが偽です。",
    ),
    source: [
      "count <- 0 ;",
      "(0 # 0) || (count <- 1) ;",
      "0 && (count <- 2) ;",
      "count",
    ].join("\n"),
  },
  {
    id: "operator-assignment",
    group: t("標準演算子"),
    path: "/document/operators/assignment",
    label: t("代入"),
    title: t("代入と複合代入"),
    summary: t(
      "<-と->は矢印側へ値を代入します。識別子だけでなく、配列要素も代入先にできます。",
    ),
    source: ["items <- 10, 20 ;", "items @ 1 +<- 5 ;", "items"].join("\n"),
  },
  {
    id: "operator-exceptions",
    group: t("標準演算子"),
    path: "/document/operators/exceptions",
    label: t("例外"),
    title: t("throwとcatch"),
    summary: t(
      "例外は通常の演算を短絡します。catchだけが例外を受け取り、反対側の式を評価します。",
    ),
    source: ["error <- 0 ;", "(error !?<- (1 ^! 404)) ;", "error"].join("\n"),
  },
  {
    id: "operator-sequence",
    group: t("標準演算子"),
    path: "/document/operators/sequence",
    label: t("連接"),
    title: t("連接演算子 ;"),
    summary: t(
      ";は複数の処理を一つの式としてつなぎます。結合方向によって評価順と返す値が変わります。",
    ),
    source: ["value <- 1 ;", "value +<- 2 ;", "value"].join("\n"),
  },
  {
    id: "dynamic-operators",
    group: t("動的構文"),
    path: "/document/dynamic-operators",
    label: t("動的な構文変更"),
    title: t("実行中にASTを組み直す"),
    summary: t(
      "演算子規則を変更すると、プログラム全体を再パースし、変更したノードから評価を再開します。",
    ),
    source: [
      "[right]{left x right}>(-10) ;",
      "condition <- 0 ;",
      "condition {x} -20 ;",
      "skipped <- 1",
      "x",
      "reached <- 2 ;",
      "reached",
    ].join("\n"),
  },
  {
    id: "evaluation-failure",
    group: t("動的構文"),
    path: "/document/evaluation-failure",
    label: t("評価不能値"),
    title: t("評価順の変化と評価不能値"),
    summary: t(
      "AST再構築後に先行部分木が未評価でも、再開した制御式の値は保持されます。",
    ),
    source: [
      "0 {;} 100 ;",
      "[a + b]{a x b}>(100) ;",
      "0 +",
      "0 {x} 0 +",
      "0 {x} 110",
    ].join("\n"),
  },
  {
    id: "operator-definitions",
    group: t("動的構文"),
    path: "/document/operator-definitions",
    label: t("演算子定義"),
    title: t("二項演算子を定義する"),
    summary: t(
      "演算子の本体、仮引数、外部変数、結合方向、優先度を一つの定義式に記述します。",
    ),
    source: ["[a * 10 + b]{a pair b}>(20) ;", "3 pair 7"].join("\n"),
  },
  {
    id: "sample-echo",
    group: t("サンプル"),
    path: "/document/samples/echo",
    label: t("echoループ"),
    title: t("入力を1 byteずつ出力する"),
    summary: t(
      "専用のループ構文や再帰を使わず、演算子規則の変更で読み取り位置へ戻ります。",
    ),
    source: [
      "[right]{left x right}>(-10) ;",
      "[right]{left y right}>(-10) ;",
      "",
      "byte <- ((0 ? 1), 0) @ 0 ;",
      "byte {x} -20 ;",
      "1 ! (byte # 1)",
      "y",
      "(0 <{y} 0)",
      "x",
      "0",
    ].join("\n"),
    stdin: "Hello, Opelang!",
  },
  {
    id: "sample-quine",
    group: t("サンプル"),
    path: "/document/samples/quine",
    label: "quine",
    title: t("自分自身のソースを出力する"),
    summary: t(
      "入力やファイル参照を使わず、配列と標準出力だけで自分自身を再現します。",
    ),
    source: quineSource,
  },
];

const operatorRows = [
  ["120", "@", t("配列要素の取得"), "/document/operators/arrays"],
  ["110", "*  /", t("乗算・除算"), "/document/operators/arithmetic"],
  ["100", "+  -", t("加算・減算"), "/document/operators/arithmetic"],
  [
    "90",
    "<<  >>  >>>  rol  ror",
    "bit shift / rotate",
    "/document/operators/bitwise",
  ],
  ["80", "&", "bit AND", "/document/operators/bitwise"],
  ["70", "^", "bit XOR", "/document/operators/bitwise"],
  ["60", "|", "bit OR", "/document/operators/bitwise"],
  ["50", "#", t("コピーの配列の作成"), "/document/operators/arrays"],
  ["40", ",", t("配列の構成"), "/document/operators/arrays"],
  ["30", "read  ?", "stream read", "/document/operators/io"],
  ["30", "write  !", "stream write", "/document/operators/io"],
  ["20", "&&", "short-circuit AND", "/document/operators/logic"],
  ["10", "||", "short-circuit OR", "/document/operators/logic"],
  ["0", "<-  ->", t("代入"), "/document/operators/assignment"],
  ["0", "throw  ^!", t("例外送出"), "/document/operators/exceptions"],
  ["-10", ";", t("連接"), "/document/operators/sequence"],
  ["-20", "catch  !?", t("例外捕捉"), "/document/operators/exceptions"],
  [
    "-20",
    "!?<-  ->!?",
    t("例外payloadの代入"),
    "/document/operators/exceptions",
  ],
] as const;

export function HomePage() {
  return (
    <main className="site-page site-page--home">
      <SiteHeader active="home" />

      <section className="home-hero">
        <div>
          <h1>Opelang</h1>
          <p>
            {t(
              "演算子の優先度と結合方向を実行中に変更し、プログラム全体のASTを再構築できる難解プログラミング言語です。",
            )}
          </p>
          <div className="hero-actions">
            <a
              className="button-link button-link--primary"
              href={localizedHref("/playground")}
            >
              Open Playground
            </a>
            <a className="button-link" href={localizedHref("/document")}>
              {t("ドキュメントを読む")}
            </a>
          </div>
        </div>
        <pre className="home-example" aria-label={t("Opelangのコード例")}>
          <code>{`(* Copy standard input to standard output, one byte at a time. *)
(* x: jump forward past output at EOF. *)
[right]{left x right}>(-10) ;
(* y: jump back to input. *)
[right]{left y right}>(-10) ;
(* Use zero as the EOF sentinel. *)
byte <- ((0 ? 1), 0) @ 0 ;
(* If byte is zero, rebuild the AST and skip output. *)
byte {x} -20 ;
1 ! (byte # 1)
y
(* Right-associative y re-evaluates the left subtree to loop. *)
(0 <{y} 0)
x
0`}</code>
        </pre>
      </section>

      <section className="home-section">
        <h2>{t("言語の特徴")}</h2>
        <div className="home-feature-list">
          <article>
            <h3>{t("プログラム全体が一つの式")}</h3>
            <p>{t("変数、入出力、例外、演算子定義を式として記述します。")}</p>
          </article>
          <article>
            <h3>{t("演算子規則が実行時状態")}</h3>
            <p>{t("優先度と結合方向をプログラム自身から変更できます。")}</p>
          </article>
          <article>
            <h3>{t("ASTの再構築で制御する")}</h3>
            <p>
              {t("規則変更後に全体を再パースし、ジャンプやループを作ります。")}
            </p>
          </article>
        </div>
      </section>

      <section className="home-section home-runtime">
        <div>
          <h2>{t("実行モデル")}</h2>
          <p>
            {t(
              "現在の演算子表でASTを構築して評価します。演算子規則が変わると新しい表でソース全体を再パースし、規則を変更したノードから評価を再開します。",
            )}
          </p>
        </div>
        <ol>
          <li>
            <strong>{t("構文解析")}</strong>
            <span>{t("現在の演算子表からASTを構築する")}</span>
          </li>
          <li>
            <strong>{t("評価")}</strong>
            <span>{t("結合方向に従ってノードを評価する")}</span>
          </li>
          <li>
            <strong>{t("再構築")}</strong>
            <span>{t("規則変更後のASTから評価を再開する")}</span>
          </li>
        </ol>
      </section>

      <section className="home-section home-start">
        <h2>{t("ブラウザで試す")}</h2>
        <p>
          {t(
            "Playgroundではソース編集、標準入出力、AST表示、ステップ実行、演算子表の編集ができます。",
          )}
        </p>
        <a
          className="button-link button-link--primary"
          href={localizedHref("/playground")}
        >
          {t("コードを実行する")}
        </a>
      </section>

      <SiteFooter />
    </main>
  );
}

export function DocumentPage({ path }: { path: string }) {
  const lesson = getDocumentLesson(path);
  const lessonIndex = documentLessons.indexOf(lesson);
  const previous = documentLessons[lessonIndex - 1];
  const next = documentLessons[lessonIndex + 1];

  useEffect(() => {
    document.title = `${lesson.title} / Opelang`;
  }, [lesson.title]);

  return (
    <main className="site-page site-page--document">
      <SiteHeader active="document" />

      <div className="document-layout">
        <DocumentNavigation activeId={lesson.id} />

        <article className="lesson">
          <div className="lesson-content">
            <div className="lesson-copy">
              <p className="lesson-position">
                {lessonIndex + 1} / {documentLessons.length}
              </p>
              <h1>{lesson.title}</h1>
              <p className="lesson-summary">{lesson.summary}</p>
              <LessonBody lesson={lesson} />
            </div>

            <EditableExample
              key={lesson.id}
              title={
                language === "ja"
                  ? `${lesson.label}の例`
                  : `${lesson.label} example`
              }
              initialSource={lesson.source}
              initialStdin={lesson.stdin ?? ""}
            />
          </div>

          <nav className="lesson-pagination" aria-label={t("前後のページ")}>
            {previous ? (
              <a href={localizedHref(previous.path)} rel="prev">
                <span>{t("前へ")}</span>
                <strong>{previous.label}</strong>
              </a>
            ) : (
              <span />
            )}
            {next ? (
              <a href={localizedHref(next.path)} rel="next">
                <span>{t("次へ")}</span>
                <strong>{next.label}</strong>
              </a>
            ) : (
              <a href={localizedHref("/playground")}>
                <span>{t("次へ")}</span>
                <strong>Playground</strong>
              </a>
            )}
          </nav>
        </article>
      </div>

      <SiteFooter />
    </main>
  );
}

function DocumentNavigation({ activeId }: { activeId: LessonId }) {
  const groups = [
    t("基本"),
    t("標準演算子"),
    t("動的構文"),
    t("サンプル"),
  ] as const;
  const links = groups.map((group) => (
    <div key={group}>
      <strong>{group}</strong>
      {documentLessons
        .filter((lesson) => lesson.group === group)
        .map((lesson) => (
          <a
            href={localizedHref(lesson.path)}
            key={lesson.id}
            aria-current={activeId === lesson.id ? "page" : undefined}
          >
            {lesson.label}
          </a>
        ))}
    </div>
  ));

  return (
    <aside className="document-sidebar">
      <div className="document-sidebar-desktop">
        <nav aria-label={t("ドキュメント")}>{links}</nav>
        <a
          className="sidebar-playground-link"
          href={localizedHref("/playground")}
        >
          Playground
        </a>
      </div>
      <details className="document-sidebar-mobile">
        <summary>{t("ドキュメント目次")}</summary>
        <nav aria-label={t("ドキュメント")}>{links}</nav>
        <a
          className="sidebar-playground-link"
          href={localizedHref("/playground")}
        >
          Playground
        </a>
      </details>
    </aside>
  );
}

function LessonBody({ lesson }: { lesson: DocumentLesson }) {
  if (language === "en")
    return <EnglishLessonBody id={lesson.id} operatorRows={operatorRows} />;
  switch (lesson.id) {
    case "overview":
      return (
        <>
          <h2>基本構造</h2>
          <p>
            文や専用のブロック構文はありません。代入も演算子定義も値を返す式です。複数の処理は
            <code>;</code>でつなぎます。
          </p>
          <ul>
            <li>数値、配列、unit、例外値を扱います。</li>
            <li>数値0だけを偽として扱います。</li>
            <li>
              コメントは <code>(* comment *)</code> と書き、入れ子にできます。
            </li>
          </ul>
        </>
      );
    case "basics":
      return (
        <>
          <h2>代入</h2>
          <p>
            <code>a &lt;- b</code>は右辺を左辺へ代入して<code>b</code>
            を返します。
            <code>a -&gt; b</code>は左辺を右辺へ代入して<code>a</code>
            を返します。
          </p>
          <h2>配列要素</h2>
          <p>
            <code>array @ index</code>
            で要素を取得します。要素は代入先にもでき、多次元配列や複合代入にも対応します。
          </p>
        </>
      );
    case "operators":
      return (
        <>
          <p>
            標準の演算子の優先度は最低10離れています。同じ優先度で結合方向が異なる場合は、左結合の演算子を優先して部分木を作ります。
          </p>
          <div className="operator-reference-table">
            <div className="operator-reference-head">
              <span>優先度</span>
              <span>演算子</span>
              <span>用途</span>
            </div>
            {operatorRows.map(([precedence, operators, purpose, path]) => (
              <div key={`${precedence}-${operators}`}>
                <span>{precedence}</span>
                <code>{operators}</code>
                <a href={path}>{purpose}</a>
              </div>
            ))}
          </div>
        </>
      );
    case "operator-arithmetic":
      return (
        <>
          <h2>受け付ける値</h2>
          <p>
            二項の<code>+</code>、<code>-</code>、<code>*</code>、<code>/</code>
            と単項の<code>+</code>、<code>-</code>
            は数値だけを受け付けます。配列、unit、未定義値を渡すと評価結果は
            <code>—</code>になります。例外値はそのまま上位へ伝播します。
          </p>
          <h2>0除算</h2>
          <p>
            0除算は例外を送出しません。処理系のnumberに従い、符号付きの
            <code>Infinity</code>または<code>NaN</code>を返します。
          </p>
          <EdgeCaseTable
            rows={[
              ["1 / 0", "Infinity", "正数を0で除算"],
              ["-1 / 0", "-Infinity", "負数を0で除算"],
              ["0 / 0", "NaN", "0を0で除算"],
              ["(1, 2) + 3", "—", "数値以外は演算できない"],
              ["1 + (1 ^! 404)", "exception(404)", "例外は伝播する"],
            ]}
          />
        </>
      );
    case "operator-bitwise":
      return (
        <>
          <h2>32-bitへの変換</h2>
          <p>
            <code>&lt;&lt;</code>、<code>&gt;&gt;</code>、
            <code>&gt;&gt;&gt;</code>、<code>rol</code>、<code>ror</code>、
            <code>&amp;</code>、<code>^</code>、<code>|</code>
            は、オペランドを32-bit整数へ変換して計算します。小数部分は切り捨てられ、32-bitに収まらない上位bitは失われます。
          </p>
          <h2>シフト量</h2>
          <p>
            シフト量とローテート量は下位5
            bitだけを使うため、32は0、33は1として扱われます。
            <code>&gt;&gt;</code>は符号を維持し、<code>&gt;&gt;&gt;</code>
            は0で埋めた非負の値を返します。
          </p>
          <EdgeCaseTable
            rows={[
              ["5.9 << 1", "10", "5.9を5へ変換"],
              ["1 << 33", "2", "33 & 31は1"],
              ["-8 >> 2", "-2", "符号を維持"],
              ["-1 >>> 1", "2147483647", "0埋め右シフト"],
              ["(1 / 0) & 7", "0", "Infinityはbit演算では0へ変換"],
            ]}
          />
        </>
      );
    case "operator-arrays":
      return (
        <>
          <h2>構成と反復</h2>
          <p>
            <code>a, b</code>は左右が配列なら要素を展開して連結します。
            <code>value # count</code>
            のcountに言語仕様上の上限はありません。現在のJavaScriptランタイムでは、配列長の上限
            <code>2^32 - 1</code>
            を超える結果を作れません。実際の確保量はホストのメモリにも依存します。
          </p>
          <h2>index</h2>
          <p>
            <code>array @ index</code>
            の左辺は配列、右辺は範囲内の0以上の整数である必要があります。条件を満たさない場合は例外ではなく
            <code>—</code>を返します。
          </p>
          <EdgeCaseTable
            rows={[
              ["0 # 0", "[]", "空配列を作る"],
              ["0 # 2.5", "—", "反復回数は整数のみ"],
              [
                "0 # 4294967296",
                "—",
                "現行JavaScriptランタイムの配列長を超える",
              ],
              ["(10, 20) @ 1.5", "—", "indexは整数のみ"],
              ["(10, 20) @ 2", "—", "配列の範囲外"],
            ]}
          />
        </>
      );
    case "operator-io":
      return (
        <>
          <h2>stream</h2>
          <dl className="lesson-definition-list">
            <div>
              <dt>0</dt>
              <dd>標準入力</dd>
            </div>
            <div>
              <dt>1</dt>
              <dd>標準出力</dd>
            </div>
            <div>
              <dt>2</dt>
              <dd>標準エラー出力</dd>
            </div>
          </dl>
          <p>
            stream番号は0以上の整数です。組み込みのブラウザ・CLI環境では、0以外からのreadは空配列を返し、1と2以外へのwriteは標準出力として表示されません。
          </p>
          <h2>read</h2>
          <p>
            <code>stream ? count</code>
            は最大count要素を読みます。countに言語仕様上の上限はありません。現在のJavaScriptランタイムでは、配列として保持できる長さに制限があります。countが0またはEOFの場合は空配列を返します。
          </p>
          <h2>writeとbyte変換</h2>
          <p>
            <code>stream ! value</code>
            は数値または数値の配列を受け取り、書いた最上位要素数を返します。ブラウザとCLIでは小数部分を切り捨て、下位8
            bitをbyteとして出力します。unitや未定義値は書けず、例外はwriteを短絡します。
          </p>
          <EdgeCaseTable
            rows={[
              ["1 ! 65.9", "1 / byte 65", "小数部分を切り捨てる"],
              ["1 ! -1", "1 / byte 255", "下位8 bitを使う"],
              ["1 ! 256", "1 / byte 0", "256はbyte 0へ折り返す"],
              ["0 ? 0", "[]", "入力を消費しない"],
              ["0 ? 2.5", "—", "要素数は整数のみ"],
              ["1 ! (0 ^! 1)", "—", "unitは書き込めない"],
            ]}
          />
        </>
      );
    case "operator-logic":
      return (
        <>
          <h2>真偽判定</h2>
          <p>
            数値0だけが偽です。0以外の数値と配列は真で、空配列も真です。unitと未定義値は真偽判定できず
            <code>—</code>になります。
          </p>
          <h2>右辺の評価</h2>
          <p>
            <code>a && b</code>はaが偽ならaを返し、<code>a || b</code>
            はaが真ならaを返します。この場合、代入や入出力を含むbは評価されません。例外はそのまま伝播します。
          </p>
          <EdgeCaseTable
            rows={[
              ["0 && missing", "0", "右辺を評価しない"],
              ["2 || missing", "2", "右辺を評価しない"],
              ["(0 # 0) || 1", "[]", "空配列も真"],
              ["missing && 1", "—", "未定義値は判定できない"],
              ["(1 ^! 404) || 1", "exception(404)", "例外は伝播する"],
            ]}
          />
        </>
      );
    case "operator-assignment":
      return (
        <>
          <h2>代入先</h2>
          <p>
            代入先には識別子、または識別子を根に持つ<code>@</code>
            の連鎖を指定できます。通常の代入は未定義の識別子を作成できます。代入先が無効でも、右辺を評価できた場合はその値を式の結果として返します。
          </p>
          <h2>複合代入</h2>
          <p>
            <code>a op&lt;- b</code>と<code>a -&gt;op b</code>
            は元の値にopを適用してから更新します。計算できた結果は式の値として返し、代入先が有効な場合だけその値で更新します。例外が発生した場合は代入せず、例外を返します。
          </p>
          <EdgeCaseTable
            rows={[
              ["a <- b <- 3", "3", "右から代入して両方を3にする"],
              ["3 -> a -> b", "3", "左から代入して両方を3にする"],
              ["1 <- 2", "2", "代入せず右辺の値を返す"],
              ["1 +<- 2", "3", "更新せず計算結果を返す"],
              ["items @ -1 <- 7", "7", "更新せず代入値を返す"],
              ["missing +<- 1", "—", "複合代入には現在値が必要"],
            ]}
          />
        </>
      );
    case "operator-exceptions":
      return (
        <>
          <h2>例外の送出</h2>
          <p>
            <code>condition ^! value</code>
            は条件が0でなければvalueを例外として送出します。条件が0ならvalueを評価しません。
          </p>
          <h2>例外の捕捉</h2>
          <p>
            <code>protected !? fallback</code>は例外時だけfallbackを評価します。
            <code>target !?&lt;- protected</code>
            は例外のpayloadを取り出して代入します。
          </p>
          <h2>短絡と評価不能</h2>
          <p>
            throwの条件は数値でなければなりません。条件が0ならpayloadを評価せずunitを返します。例外はcatch以外の演算、代入、連接、入出力を短絡します。
          </p>
          <EdgeCaseTable
            rows={[
              ["0 ^! missing", "()", "payloadを評価しない"],
              ["(1, 2) ^! 404", "—", "条件は数値のみ"],
              ["7 !? missing", "7", "正常値ならfallbackを評価しない"],
              ["(1 ^! 404) !? 0", "0", "例外時だけfallbackを返す"],
              ["error !?<- (1 ^! 404)", "404", "payloadを代入する"],
            ]}
          />
        </>
      );
    case "operator-sequence":
      return (
        <>
          <h2>標準の左結合</h2>
          <p>
            標準では左辺、右辺の順に評価し、右辺の値を返します。評価結果が
            <code>—</code>
            でも次の式は評価しますが、例外を受け取ると残りを評価せず伝播します。
          </p>
          <h2>右結合へ変更した場合</h2>
          <p>
            動的演算子制御で<code>;</code>
            を右結合にすると、右辺、左辺の順に評価して左辺の値を返します。この性質はAST再構築による制御にも利用できます。
          </p>
          <EdgeCaseTable
            rows={[
              ["1 ; 2", "2", "標準では右辺を返す"],
              ["missing ; 2", "2", "—は後続を止めない"],
              ["(1 ^! 404) ; 2", "exception(404)", "例外は後続を止める"],
            ]}
          />
        </>
      );
    case "dynamic-operators":
      return (
        <>
          <div className="syntax-list">
            <div>
              <code>a &#123; x &#125; priority</code>
              <span>xの優先度を変更（結合方向は変えない）</span>
            </div>
            <div>
              <code>a &#123; x &#125;&gt; priority</code>
              <span>xの優先度を変更して左結合にする</span>
            </div>
            <div>
              <code>a &lt;&#123; x &#125; priority</code>
              <span>xの優先度を変更して右結合にする</span>
            </div>
          </div>
          <h2>左辺aの条件</h2>
          <EdgeCaseTable
            rows={[
              [
                "a = 0",
                "規則を変更して再構築",
                "再開後、この制御式はpriorityの値を返す",
              ],
              ["a ≠ 0", "変更しない", "priorityの値を返す"],
              ["aが未定義または数値以外", "変更しない", "priorityの値を返す"],
              ["aが例外", "変更しない", "例外を短絡伝播する"],
            ]}
          />
          <h2>再構築後の評価</h2>
          <ol>
            <li>
              変更直前に評価していた<code>&#123;x&#125;</code>
              ノードを再開位置として記録します。
            </li>
            <li>新しい演算子表でソース全体を再パースします。</li>
            <li>同じ規則変更ノードから評価を再開します。</li>
          </ol>
          <p>
            再開位置は優先度や結合方向の変更有無にかかわらず
            <code>&#123;x&#125;</code>
            のノードです。その次に評価されるのはこのノードを葉に持つ親演算子か、親演算子の反対側の葉となります。
          </p>
        </>
      );
    case "evaluation-failure":
      return (
        <>
          <h2>評価不能値が発生する条件</h2>
          <p>
            優先度変更でASTを再構築した結果、再開ノードより先に評価されるべき祖先側の部分木がまだ値を持たないことがあります。その部分木の値だけが評価不能値となり、画面では
            <code>—</code>と表示します。再開した<code>&#123;x&#125;</code>
            自身は保持していた<code>priority</code>の値を返します。
          </p>
          <h2>サンプルの評価順</h2>
          <ol>
            <li>
              <code>;</code>と<code>x</code>を同じ優先度にする。
            </li>
            <li>
              最初の<code>&#123;x&#125;</code>で<code>x</code>
              の優先度を<code>0</code>へ下げる。
            </li>
            <li>
              次の<code>&#123;x&#125;</code>で<code>x</code>
              の優先度を<code>110</code>へ上げる。
            </li>
            <li>再構築後、再開ノードより先に必要な左部分木が未評価になる。</li>
            <li>
              再開した<code>&#123;x&#125;</code>
              は保持していた優先度の値を返し、左結合の
              <code>;</code>は左辺の<code>—</code>を受け取っても右辺の値を返す。
            </li>
            <li>
              その後の<code>+</code>が評価不能な左辺を受け取り、式全体の結果が
              <code>—</code>になる。
            </li>
          </ol>
          <h2>仕様</h2>
          <p>
            評価不能値は例外ではなく、catchの対象にもなりません。再構築前に評価済みの値は保持し、再開ノード自身が新しく取り込んだ子孫はこの判定の対象外です。実装上はJavaScriptの
            <code>undefined</code>とは別の内部状態です。
          </p>
        </>
      );
    case "operator-definitions":
      return (
        <>
          <pre className="lesson-syntax">
            <code>
              [body]&#123;left operator right [external
              ...]&#125;&gt;(precedence)
            </code>
          </pre>
          <p>
            末尾の<code>&gt;</code>は左結合、中央より前の<code>&lt;</code>
            は右結合です。優先度式は整数を返す必要があります。
          </p>
          <h2>変数のスコープ</h2>
          <p>
            仮引数と本体で作成した変数は呼び出しごとにローカルです。トップレベルと共有する変数だけを中央の角括弧へ列挙します。
          </p>
        </>
      );
    case "sample-quine":
      return (
        <>
          <p>
            <code>data</code>
            に自分自身の後半をbyte配列として持ち、先頭部分と順に出力します。
          </p>
          <p>
            文字列リテラルや入力ストリームに頼らず、配列、<code>@</code>、
            <code>!</code>、
            ユーザー定義演算子、優先度変更だけで自己複製を実現しています。
          </p>
        </>
      );
    case "sample-echo":
      return (
        <>
          <p>
            <code>x</code>と<code>y</code>
            を連接と同じ優先度で定義します。EOFではxの優先度を下げて出力を飛び越えます。
          </p>
          <ol>
            <li>stream 0から1 byte読みます。</li>
            <li>byteが0でなければstream 1へ書きます。</li>
            <li>yを右結合に変更し、読み取り側へ戻ります。</li>
          </ol>
        </>
      );
  }
}

function EdgeCaseTable({
  rows,
}: {
  rows: readonly (readonly [
    expression: string,
    result: string,
    note: string,
  ])[];
}) {
  return (
    <div className="edge-case-table">
      <div className="edge-case-table-head">
        <span>式</span>
        <span>結果</span>
        <span>説明</span>
      </div>
      {rows.map(([expression, result, note]) => (
        <div key={expression}>
          <code>{expression}</code>
          <code>{result}</code>
          <span>{note}</span>
        </div>
      ))}
    </div>
  );
}

type RunResult = {
  status: string;
  value: string;
  stdout: string;
  stderr: string;
};

function EditableExample({
  title,
  initialSource,
  initialStdin,
}: {
  title: string;
  initialSource: string;
  initialStdin: string;
}) {
  const [source, setSource] = useState(initialSource);
  const [stdin, setStdin] = useState(initialStdin);
  const [result, setResult] = useState<RunResult | null>(null);

  const run = () => {
    try {
      const session = createBrowserProgramSession(
        source,
        DEFAULT_OPERATOR_CONFIG,
        stdin,
      );
      let current = session.initialStep;
      let stepCount = 0;
      while (stepCount < 20_000) {
        const next = session.next();
        if (next === null) break;
        current = next;
        stepCount += 1;
      }

      const execution = session.getResult();
      const stdoutValues =
        current.streams.find(({ id }) => id === 1)?.output ?? [];
      const stderrValues =
        current.streams.find(({ id }) => id === 2)?.output ?? [];
      setResult({
        status: execution.completed
          ? language === "ja"
            ? `完了 · AST再構築 ${execution.reparses}回`
            : `Complete · ${execution.reparses} AST rebuilds`
          : t("20,000ステップで停止"),
        value:
          execution.value === null ? "—" : formatRuntimeValue(execution.value),
        stdout: decodeStream(stdoutValues),
        stderr: decodeStream(stderrValues),
      });
    } catch (error) {
      setResult({
        status: t("エラー"),
        value: runtimeMessage(
          error instanceof Error ? error.message : String(error),
        ),
        stdout: "",
        stderr: "",
      });
    }
  };

  const reset = () => {
    setSource(initialSource);
    setStdin(initialStdin);
    setResult(null);
  };

  return (
    <section className="editable-example" aria-label={title}>
      <header>
        <h2>{title}</h2>
        <div>
          <button type="button" onClick={reset}>
            {t("元に戻す")}
          </button>
          <button type="button" className="run-button" onClick={run}>
            {t("実行")}
          </button>
        </div>
      </header>
      <label htmlFor={`source-${title}`}>{t("ソースコード")}</label>
      <textarea
        id={`source-${title}`}
        className="example-source"
        value={source}
        onChange={(event) => setSource(event.currentTarget.value)}
        spellCheck={false}
        autoCapitalize="off"
        aria-label={
          language === "ja" ? `${title}のソースコード` : `${title}: source code`
        }
      />
      <label htmlFor={`stdin-${title}`}>{t("標準入力")}</label>
      <textarea
        id={`stdin-${title}`}
        className="example-stdin"
        value={stdin}
        onChange={(event) => setStdin(event.currentTarget.value)}
        spellCheck={false}
        aria-label={
          language === "ja" ? `${title}の標準入力` : `${title}: standard input`
        }
      />
      <div className="example-output" aria-live="polite">
        <div className="example-status">{result?.status ?? t("未実行")}</div>
        <dl>
          <div>
            <dt>{t("評価結果")}</dt>
            <dd>{result?.value ?? "—"}</dd>
          </div>
          <div>
            <dt>{t("標準出力")}</dt>
            <dd>{result?.stdout || "—"}</dd>
          </div>
          <div>
            <dt>{t("標準エラー")}</dt>
            <dd>{result?.stderr || "—"}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}

function getDocumentLesson(path: string): DocumentLesson {
  const requested = path.replace(/\/+$/, "") || "/document";
  const aliases: Readonly<Record<string, string>> = {
    "/document/arrays": "/document/operators/arrays",
    "/document/exceptions": "/document/operators/exceptions",
  };
  const normalized = aliases[requested] ?? requested;
  return (
    documentLessons.find((lesson) => lesson.path === normalized) ??
    documentLessons[0]!
  );
}

function formatRuntimeValue(value: RuntimeValue): string {
  if (typeof value === "number") return String(value);
  if (isUnitValue(value)) return "()";
  if (isRuntimeException(value)) {
    return `exception(${formatRuntimeValue(value.value)})`;
  }
  const visible = value.slice(0, 12).map(formatRuntimeValue);
  return `[${visible.join(", ")}${value.length > visible.length ? ", …" : ""}]`;
}

function decodeStream(values: RuntimeValue[]): string {
  const bytes = flattenRuntimeValues(values).map((value) => value & 0xff);
  return new TextDecoder().decode(Uint8Array.from(bytes));
}

function flattenRuntimeValues(values: RuntimeValue[]): number[] {
  return values.flatMap((value) =>
    typeof value === "number"
      ? [Math.trunc(value)]
      : Array.isArray(value)
        ? flattenRuntimeValues(value)
        : [],
  );
}

function SiteFooter() {
  return (
    <footer className="site-footer">
      <span>Opelang</span>
      <nav aria-label={t("フッターナビゲーション")}>
        <a href={localizedHref("/")}>{t("概要")}</a>
        <a href={localizedHref("/document")}>{t("ドキュメント")}</a>
        <a href={localizedHref("/playground")}>Playground</a>
      </nav>
    </footer>
  );
}
