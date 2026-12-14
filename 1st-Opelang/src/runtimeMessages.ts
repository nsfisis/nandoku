import { language } from "./i18n";

const exact: Record<string, string> = {
  "コメントに閉じる「*)」が必要です": "Expected *) to close the comment",
  式を入力してください: "Enter an expression",
  "演算子定義の本体に「]」が必要です": "Expected ] after the operator body",
  実行開始: "Execution started",
  実行完了: "Execution complete",
  評価ステップ数の上限に到達: "Evaluation step limit reached",
  AST再構築回数の上限に到達: "AST rebuild limit reached",
  再開する定義ノードを特定できません:
    "Cannot locate the definition node to resume",
  再開する制御ノードを特定できません:
    "Cannot locate the control node to resume",
  解析できませんでした: "Could not parse the expression",
  演算子定義の本体を入力してください: "Enter an operator body",
  "演算子定義に宣言「{left operator right}」が必要です":
    "An operator definition needs a {left operator right} declaration",
  "演算子定義の宣言に「}」が必要です": "Expected } in the operator declaration",
  "演算子宣言は {left operator right [external ...]} の形式で指定してください":
    "Use {left operator right [external ...]} for an operator declaration",
  左右の仮引数には異なる名前が必要です:
    "Left and right parameters must have different names",
  演算子名と仮引数名には異なる名前が必要です:
    "Operator and parameter names must differ",
  仮引数と外部変数には異なる名前が必要です:
    "Parameter and external variable names must differ",
  演算子名と外部変数には異なる名前が必要です:
    "Operator and external variable names must differ",
  "左結合の演算子定義には宣言の後に「>」が必要です":
    "Expected > after a left-associative declaration",
  "演算子定義に優先度式「(...)」が必要です":
    "Expected a parenthesized precedence expression",
  "優先度式に「)」が必要です": "Expected ) after the precedence expression",
  優先度式を入力してください: "Enter a precedence expression",
  "外部変数は「[name ...]」の形式で指定してください":
    "Use [name ...] to declare external variables",
  外部変数名を空白区切りのidentifierで指定してください:
    "External variables must be whitespace-separated identifiers",
  外部変数名が重複しています: "Duplicate external variable names",
  "動的演算子に「}」が必要です": "Expected } in the dynamic operator",
  "{ } の中に演算子が必要です": "Expected an operator inside { }",
  "対応する「(」がありません": "No matching (",
  式の途中に解釈できない要素があります: "Unexpected token in the expression",
  "「)」が必要です": "Expected )",
  式が途中で終わっています: "Unexpected end of expression",
  "「)」の前に式が必要です": "Expected an expression before )",
  演算子を入力してください: "Enter an operator",
  演算子に空白は使用できません: "Operators cannot contain whitespace",
  "演算子に丸括弧、角括弧または波括弧は使用できません":
    "Operators cannot contain parentheses or brackets",
  演算子を数字から始めることはできません: "Operators cannot start with a digit",
};
const patterns: readonly [RegExp, string][] = [
  [/^数値 (.*) を読み込み$/, "Read number $1"],
  [/^変数 (.*) を参照$/, "Read variable $1"],
  [/^演算子 (.*) を参照$/, "Read operator $1"],
  [/^演算子 (.*) の定義を登録$/, "Register operator $1"],
  [
    /^演算子 (.*) の定義へ例外を伝播$/,
    "Propagate exception to operator definition $1",
  ],
  [
    /^演算子 (.*) の優先度は整数である必要があります$/,
    "Precedence for operator $1 must be an integer",
  ],
  [
    /^演算子 (.*) の仮定義が見つかりません$/,
    "Temporary definition for operator $1 not found",
  ],
  [
    /^演算子 (.*) を定義してAST全体を再構築$/,
    "Define operator $1 and rebuild the entire AST",
  ],
  [/^演算子 (.*) を短絡評価$/, "Short-circuit operator $1"],
  [/^単項演算子 (.*) を評価$/, "Evaluate unary operator $1"],
  [/^二項演算子 (.*) を評価$/, "Evaluate binary operator $1"],
  [/^演算子 (.*) へ例外を伝播$/, "Propagate exception to operator $1"],
  [
    /^演算子 (.*) の規則を変更してAST全体を再構築$/,
    "Change operator $1 rules and rebuild the entire AST",
  ],
  [
    /^ユーザー定義演算子の再帰呼び出しは禁止されています (.*)$/,
    "Recursive operator calls are disabled $1",
  ],
  [/^未対応の文字「(.*)」があります$/, "Unsupported character: $1"],
  [
    /^動的演算子の対象「(.*)」が定義されていません$/,
    "Dynamic operator target $1 is not defined",
  ],
  [
    /^演算子「(.*)」の前に式が必要です$/,
    "Expected an expression before operator $1",
  ],
  [
    /^演算子「(.*)」は複数回定義されています$/,
    "Operator $1 is defined more than once",
  ],
  [
    /^演算子「(.*)」は(?:すでに定義されています|定義済みです)$/,
    "Operator $1 is already defined",
  ],
  [/^演算子「(.*)」が重複しています$/, "Duplicate operator: $1"],
  [
    /^演算子「(.*)」の優先度は整数で指定してください$/,
    "Precedence for operator $1 must be an integer",
  ],
];

export function runtimeMessage(text: string): string {
  if (language === "ja") return text;
  if (exact[text]) return exact[text];
  for (const [pattern, replacement] of patterns) {
    if (pattern.test(text)) return text.replace(pattern, replacement);
  }
  return text;
}
