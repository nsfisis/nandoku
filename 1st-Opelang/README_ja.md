# Opelang

[English](README.md) | 日本語

Opelangは、**実行中に二項演算子の優先度と結合方向を書き換え、プログラム全体のASTを再構築できる難解プログラミング言語**です。

一般的な言語では、演算子の優先順位は構文解析が終わった時点で固定されています。Opelangでは優先順位そのものが実行時状態です。優先順位を変えると同じソースコードから異なるASTが作られ、評価を続ける場所も変わります。この仕組みを条件分岐やジャンプとして利用し、再帰に頼らずループを記述できます。

プログラム全体は一つの式です。文、関数、専用のループ構文はありません。変数、配列、標準入出力、例外、短絡評価、ユーザー定義演算子も、すべて式と二項演算子を中心に構成します。

> [!NOTE]
> Opelangと処理系は実験段階です。言語仕様は今後変更される可能性があります。

## 特徴

- プログラム全体が単一の式
- 任意長の二項演算子をユーザーが定義可能
- 演算子の優先度と左右の結合方向を実行中に変更可能
- 規則変更時にプログラム全体のASTを再構築
- AST再構築後は規則を変更したノードから評価を再開
- 優先度操作によるジャンプとループ
- 数値、配列、変数、標準ストリーム、例外、短絡評価
- ブラウザでの通常実行、ステップ実行、AST・JSON表示
- Node.jsで`.ope`ファイルを実行できるCLI

## クイックスタート

Node.jsとnpmを用意し、依存関係をインストールします。

```sh
npm install
```

### ブラウザ

```sh
npm run dev
```

表示されたローカルURLには言語紹介のトップページ、`/document`以下にはトピック別のドキュメント、`/playground`にはブラウザ実行環境があります。ドキュメントの各ページには編集・実行可能なサンプルがあります。Playgroundではソースコードの編集、通常実行、ステップ実行、ASTの確認、演算子規則の編集、標準入出力の確認を一画面で行えます。

表示言語の既定値は英語です。ヘッダーの言語選択で日本語と英語を切り替えられます。選択はページ移動後も保持され、`?lang=en`・`?lang=ja`でも指定できます。言語を切り替えると現在のページを再読み込みします。サンプルコードのコメントは両言語とも英語です。

ドキュメントはトピック別のページに分かれています。標準演算子は算術、bit演算、配列、入出力、短絡評価、代入、例外、連接に分け、型制約や範囲外などの境界動作も記載しています。前後のリンクから順番に読み進めることも、左のナビゲーションから必要な項目を開くこともできます。

### CLI

```sh
npm run build:cli
node dist-cli/cli.js examples/hello.ope
```

または、ビルドを含むnpm scriptを使用できます。

```sh
npm run ope -- examples/hello.ope
```

`npm link`後は`opelang`コマンドとして実行できます。

```sh
opelang examples/hello.ope
```

### Docker

Dockerをインストールして起動し、リポジトリのルートで既定のCLI用イメージをビルドします。ホスト側にNode.jsやnpmは不要です。

```sh
docker build -t opelang .
docker run --rm -v "${PWD}:/work:ro" opelang examples/hello.ope
docker run --rm -v "${PWD}:/work:ro" opelang --print-result examples/01-variables.ope
```

スクリプトを置いたディレクトリを`/work`にマウントし、そのディレクトリからの相対パスを引数に渡します。マウントは読み取り専用です。CLIオプションはイメージ名の後に指定でき、引数を省略するとヘルプを表示します。CLIは非rootユーザーで実行するため、マウントするスクリプトにはそのユーザーが読み取れる権限が必要です。

標準入力を渡す場合は`-i`を付けます。端末を割り当てる`-t`は付けません。

```sh
printf opelang | docker run --rm -i -v "${PWD}:/work:ro" opelang examples/echo.ope
```

CLIは標準入力をEOFまで読み込んでから実行します。`-i`で対話的に入力する場合は、入力を終えたら標準入力を閉じてください。

Webページをローカルで表示するには、別の`web`ターゲットをビルドして起動します。

```sh
docker build --target web -t opelang-web .
docker run --rm -p 127.0.0.1:8080:8080 opelang-web
```

[http://localhost:8080](http://localhost:8080)を開いてください。`/document`のドキュメントと`/playground`の実行環境は、URLへの直接アクセスや再読み込みにも対応しています。Ctrl+Cでサーバーを停止します。Web用イメージはビルド済みのサイトを配信するため、ソースを変更したら再ビルドしてください。

上記のコマンドはmacOSやLinuxなどのPOSIXシェル向けです。

## Hello, world!

Opelangには文字列リテラルがありません。文字列は文字コードの配列として表し、stream 1へ書き出します。

```opelang
1 ! 72, 101, 108, 108, 111, 44, 32, 119, 111, 114, 108, 100, 33
```

`!`は`write`のエイリアス、`,`は配列構成演算子です。この式は`Hello, world!`の13 byteを書き、実際に書いた要素数`13`を返します。

## 言語仕様

値、構文、標準演算子、動的演算子制御、ユーザー定義演算子の詳細は[Opelang言語仕様](language_spec.md)を参照してください。

## ブラウザ実行環境

ブラウザ版はコード編集と実行状態の確認を中心に構成されています。

- 左ペイン: ソースコードと演算子優先順位エディタ
- 右ペイン: 実行操作、実行結果、ステップ状態、ASTまたはJSON
- 下ペイン: stream 0、1、2の標準入出力

### Runモード

既定の通常実行モードです。`Run program`で初期状態から実行し、`Stop`で中断します。無限実行でもブラウザを占有しないよう、評価を小さなまとまりに分けて継続します。デバッグ用の履歴や変数表は表示せず、コード、結果、AST、標準入出力へ集中できます。

### Stepモード

`→`で1ステップ進めます。連続実行は`Start`、`Stop`、`Resume`で制御し、ステップ間隔を0〜1,000msのスライダーで設定できます。`Reset`で初期状態へ戻り、前後ボタンとスライダーで生成済みの履歴を移動できます。プログラムが有限ステップで完了することは仮定しません。履歴はメモリ使用量を一定に保つため、直近2,000ステップを保持します。

各ステップで次の状態を確認できます。

- 現在のASTと評価中ノード
- 現在値、変数、stream
- 演算子の優先度と結合方向
- 動的に変更された演算子規則
- AST全体の再構築回数

`Eval order`を有効にすると、木の枝分かれと左右位置を維持したまま、実際の評価順に合わせてノードの上下位置をずらします。最初に評価するノードが下、最終結果が上です。

巨大なASTでは`Detail radius`を使い、ルートと現在の評価対象から指定した近傍だけを詳細表示できます。省略部分は畳み込みノードとして木構造を維持し、`省略なし`で全ノード表示へ戻せます。

JSON表示は読み取り専用のテキスト領域です。フォーカスして全選択すると、ページ全体ではなくASTのJSONだけを選択・コピーできます。

### 演算子優先順位エディタ

ソースペインの`Operator precedence`タブでは、演算子をドラッグ＆ドロップして優先度と結合方向を編集できます。

- 上の行ほど高優先度
- 左右のカラムが左結合と右結合
- 行間へドロップすると、上下の整数中間値を新しい優先度として使用
- 最上部・最下部へドロップすると10離れた優先度を作成
- 整数の空きがない行間には配置しない
- `10-step`で現在の順序を保ったまま10刻みに再配置
- ドラッグ中に表示される削除領域へドロップして演算子を削除

このエディタの規則は、ソースに書く動的演算子制御とは別に、実験開始時の演算子表を編集するためのものです。

## CLI

```text
Usage: opelang [options] <program.ope>

Options:
  --trace            各評価ステップをstderrへ表示
  --print-result     最終的な式の値をstdoutへ表示
  --max-steps <n>    最大評価ステップ数（既定: 100000）
  -h, --help         ヘルプを表示
```

stream 0はstdin、stream 1はstdout、stream 2はstderrへ接続されます。

```sh
printf opelang | npm run ope -- examples/echo.ope
npm run ope -- --print-result examples/01-variables.ope
```

`--trace`の出力先はstderrです。プログラム自身がstream 2へ書く内容もstderrへ出力されます。

## サンプルプログラム

`examples`には、基本的な式から優先度操作によるループまで、コメント付きのサンプルがあります。

|   # | ファイル                    | 内容                                   | 最終値または出力  |
| --: | --------------------------- | -------------------------------------- | ----------------- |
|   1 | `01-variables.ope`          | 変数と四則演算による温度変換           | `69.8`            |
|   2 | `02-swap.ope`               | 一時変数を使った値の交換               | `73`              |
|   3 | `03-array-update.ope`       | 配列の一要素だけを更新                 | `[1, 2, 30, 4]`   |
|   4 | `04-bit-pack.ope`           | RGB値をbit演算で一つの整数へ格納       | `16744512`        |
|   5 | `05-copy-eight.ope`         | stdinから最大8 byte読みstdoutへコピー  | コピーしたbyte列  |
|   6 | `06-stderr.ope`             | stderrへ`ERROR`を出力                  | stderrへ`ERROR\n` |
|   7 | `07-short-circuit.ope`      | 副作用を伴う短絡評価                   | `0`               |
|   8 | `08-catch.ope`              | throwされた例外からfallbackへ回復      | `0`               |
|   9 | `09-catch-bind.ope`         | 例外payloadを変数へ捕捉代入            | `404`             |
|  10 | `10-pair-operator.ope`      | 二つの数字を連結する演算子を定義       | `37`              |
|  11 | `11-counted-operator.ope`   | 外部変数に呼び出し回数を持つ演算子     | `[25, 19, 2]`     |
|  12 | `echo.ope`                  | 優先度変更でstdinをEOFまで反復出力     | 入力と同じbyte列  |
|  13 | `13-gcd.ope`                | 10進数を読み、互除法で最大公約数を計算 | 最大公約数と改行  |
|  14 | `14-quine.ope`              | 入力やソース参照なしで自身を複製       | プログラム自身    |
|  15 | `15-evaluation-failure.ope` | 評価順の変化で評価不能値を発生させる   | `—`               |

実行例:

```sh
npm run ope -- --print-result examples/01-variables.ope
printf opelang | npm run ope -- examples/05-copy-eight.ope
npm run ope -- examples/06-stderr.ope
printf opelang | npm run ope -- examples/echo.ope
printf '1071 462\n' | npm run ope -- examples/13-gcd.ope
```

## 実装

- React 19
- TypeScript
- Vite
- 独自の優先順位上昇法パーサー
- Vitest
- ESLint
- Prettier

パーサーは設定済み演算子の最長一致を使用します。ASTノードは元ソース上の範囲を保持し、ブラウザのTree表示とJSON表示で確認できます。

## 開発

```sh
npm install
npm run dev
```

品質チェック:

```sh
npm test
npm run format:check
npm run build
```

主要な実装は次のファイルにあります。

```text
src/parser.ts          パーサー、AST、評価器、実行セッション
src/browserRuntime.ts  ブラウザのstream接続
src/cliCore.ts         CLI引数とNode.js実行環境
src/App.tsx            ブラウザ実行環境
examples/              コメント付きサンプル
```
