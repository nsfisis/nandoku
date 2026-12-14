export type BinaryOperator = string;
export type UnaryOperator = "+" | "-";
export type Associativity = "left" | "right";

export type OperatorDefinition = {
  symbol: BinaryOperator;
  precedence: number;
  associativity: Associativity;
};

export type OperatorConfig = OperatorDefinition[];

const COMPOUND_ASSIGNMENT_BASES = [
  "+",
  "-",
  "*",
  "/",
  "#",
  "<<",
  ">>",
  ">>>",
  "rol",
  "ror",
  "&",
  "|",
  "^",
] as const;

const compoundAssignmentDefinitions: OperatorConfig = [
  ...COMPOUND_ASSIGNMENT_BASES.map((operator) => ({
    symbol: `${operator}<-`,
    precedence: 0,
    associativity: "right" as const,
  })),
  ...COMPOUND_ASSIGNMENT_BASES.map((operator) => ({
    symbol: `->${operator}`,
    precedence: 0,
    associativity: "left" as const,
  })),
];

export const DEFAULT_OPERATOR_CONFIG: OperatorConfig = [
  { symbol: "@", precedence: 120, associativity: "left" },
  { symbol: "*", precedence: 110, associativity: "left" },
  { symbol: "/", precedence: 110, associativity: "left" },
  { symbol: "+", precedence: 100, associativity: "left" },
  { symbol: "-", precedence: 100, associativity: "left" },
  { symbol: "<<", precedence: 90, associativity: "left" },
  { symbol: ">>", precedence: 90, associativity: "left" },
  { symbol: ">>>", precedence: 90, associativity: "left" },
  { symbol: "rol", precedence: 90, associativity: "left" },
  { symbol: "ror", precedence: 90, associativity: "left" },
  { symbol: "&", precedence: 80, associativity: "left" },
  { symbol: "^", precedence: 70, associativity: "left" },
  { symbol: "|", precedence: 60, associativity: "left" },
  { symbol: "#", precedence: 50, associativity: "left" },
  { symbol: ",", precedence: 40, associativity: "left" },
  { symbol: "read", precedence: 30, associativity: "left" },
  { symbol: "?", precedence: 30, associativity: "left" },
  { symbol: "write", precedence: 30, associativity: "left" },
  { symbol: "!", precedence: 30, associativity: "left" },
  { symbol: "&&", precedence: 20, associativity: "left" },
  { symbol: "||", precedence: 10, associativity: "left" },
  { symbol: "<-", precedence: 0, associativity: "right" },
  { symbol: "->", precedence: 0, associativity: "left" },
  { symbol: "throw", precedence: 0, associativity: "left" },
  { symbol: "^!", precedence: 0, associativity: "left" },
  ...compoundAssignmentDefinitions,
  { symbol: ";", precedence: -10, associativity: "left" },
  { symbol: "catch", precedence: -20, associativity: "left" },
  { symbol: "!?", precedence: -20, associativity: "left" },
  { symbol: "!?<-", precedence: -20, associativity: "right" },
  { symbol: "->!?", precedence: -20, associativity: "left" },
];

type SourceRange = {
  start: number;
  end: number;
};

export type NumberLiteral = SourceRange & {
  type: "NumberLiteral";
  value: number;
  raw: string;
};

export type Identifier = SourceRange & {
  type: "Identifier";
  name: string;
};

export type UnaryExpression = SourceRange & {
  type: "UnaryExpression";
  operator: UnaryOperator;
  argument: ExpressionNode;
};

export type BinaryExpression = SourceRange & {
  type: "BinaryExpression";
  operator: BinaryOperator;
  left: ExpressionNode;
  right: ExpressionNode;
};

export type DynamicOperatorAction = "precedence" | "left" | "right";

export type OperatorReference = SourceRange & {
  type: "OperatorReference";
  symbol: BinaryOperator;
};

export type DynamicOperatorExpression = SourceRange & {
  type: "DynamicOperatorExpression";
  action: DynamicOperatorAction;
  left: ExpressionNode;
  target: OperatorReference;
  right: ExpressionNode;
  controlStart: number;
};

export type OperatorDefinitionExpression = SourceRange & {
  type: "OperatorDefinitionExpression";
  leftParameter: string;
  target: OperatorReference;
  rightParameter: string;
  externalVariables: string[];
  precedence: ExpressionNode;
  body: ExpressionNode;
  bodySource: string;
  associativity: Associativity;
  definitionStart: number;
};

export type ExpressionNode =
  | NumberLiteral
  | Identifier
  | UnaryExpression
  | BinaryExpression
  | OperatorReference
  | DynamicOperatorExpression
  | OperatorDefinitionExpression;

type ScannedOperatorDefinition = SourceRange & {
  leftParameter: string;
  symbol: BinaryOperator;
  symbolStart: number;
  symbolEnd: number;
  rightParameter: string;
  externalVariables: string[];
  precedenceStart: number;
  precedenceEnd: number;
  bodyStart: number;
  bodyEnd: number;
  associativity: Associativity;
};

type Token =
  | (SourceRange & { type: "number"; raw: string; value: number })
  | (SourceRange & { type: "identifier"; value: string })
  | (SourceRange & { type: "operator"; value: BinaryOperator })
  | (SourceRange & {
      type: "dynamicOperator";
      action: DynamicOperatorAction;
      target: BinaryOperator;
      targetStart: number;
      targetEnd: number;
    })
  | (SourceRange & {
      type: "operatorDefinition";
      definition: ScannedOperatorDefinition;
    })
  | (SourceRange & { type: "leftParen" })
  | (SourceRange & { type: "rightParen" })
  | (SourceRange & { type: "eof" });

export class ParseError extends Error {
  constructor(
    message: string,
    public readonly position: number,
  ) {
    super(message);
    this.name = "ParseError";
  }
}

function maskComments(source: string): string {
  const masked = source.split("");
  const openings: number[] = [];
  let cursor = 0;

  while (cursor < source.length) {
    if (source.startsWith("(*", cursor)) {
      openings.push(cursor);
      masked[cursor] = " ";
      masked[cursor + 1] = " ";
      cursor += 2;
      continue;
    }

    if (openings.length > 0 && source.startsWith("*)", cursor)) {
      openings.pop();
      masked[cursor] = " ";
      masked[cursor + 1] = " ";
      cursor += 2;
      continue;
    }

    if (
      openings.length > 0 &&
      source[cursor] !== "\n" &&
      source[cursor] !== "\r"
    ) {
      masked[cursor] = " ";
    }
    cursor += 1;
  }

  const unclosed = openings[0];
  if (unclosed !== undefined) {
    throw new ParseError("コメントに閉じる「*)」が必要です", unclosed);
  }
  return masked.join("");
}

function prepareSource(source: string): string {
  const maskedSource = maskComments(source);
  if (maskedSource.trim() === "") {
    throw new ParseError("式を入力してください", 0);
  }
  return maskedSource;
}

function scanOperatorDefinitions(source: string): ScannedOperatorDefinition[] {
  const definitions: ScannedOperatorDefinition[] = [];
  for (let cursor = 0; cursor < source.length; cursor += 1) {
    if (source[cursor] !== "[") continue;
    const closing = findMatchingDelimiter(source, cursor, "[", "]");
    if (closing !== -1) {
      const afterList = skipWhitespace(source, closing + 1);
      if (source[afterList] !== "{" && !source.startsWith("<{", afterList)) {
        continue;
      }
    }
    definitions.push(scanOperatorDefinitionAt(source, cursor));
  }
  return definitions;
}

function scanOperatorDefinitionAt(
  source: string,
  start: number,
): ScannedOperatorDefinition {
  const bodyEnd = findMatchingDelimiter(source, start, "[", "]");
  if (bodyEnd === -1) {
    throw new ParseError("演算子定義の本体に「]」が必要です", start);
  }
  const [bodyStart, bodyExpressionEnd] = trimSourceRange(
    source,
    start + 1,
    bodyEnd,
  );
  if (bodyStart === bodyExpressionEnd) {
    throw new ParseError("演算子定義の本体を入力してください", start + 1);
  }

  let cursor = skipWhitespace(source, bodyEnd + 1);
  const associativity: Associativity = source.startsWith("<{", cursor)
    ? "right"
    : "left";
  const headerStart = associativity === "right" ? cursor + 1 : cursor;
  if (source[headerStart] !== "{") {
    throw new ParseError(
      "演算子定義に宣言「{left operator right}」が必要です",
      cursor,
    );
  }
  const headerEnd = findMatchingDelimiter(source, headerStart, "{", "}");
  if (headerEnd === -1) {
    throw new ParseError("演算子定義の宣言に「}」が必要です", headerStart);
  }

  const header = source.slice(headerStart + 1, headerEnd);
  const headerMatch =
    /^\s*([A-Za-z_][A-Za-z0-9_]*)\s+(\S+)\s+([A-Za-z_][A-Za-z0-9_]*)([\s\S]*)$/.exec(
      header,
    );
  if (headerMatch === null) {
    throw new ParseError(
      "演算子宣言は {left operator right [external ...]} の形式で指定してください",
      headerStart,
    );
  }

  const leftParameter = headerMatch[1]!;
  const symbol = headerMatch[2]!;
  const rightParameter = headerMatch[3]!;
  const externalList = headerMatch[4]!;
  const externalVariables = parseExternalVariableList(
    externalList,
    headerStart,
  );
  const symbolOffset = header.indexOf(symbol, header.indexOf(leftParameter));
  const symbolStart = headerStart + 1 + symbolOffset;
  const symbolError = validateOperatorSymbol(symbol);
  if (symbolError !== null) throw new ParseError(symbolError, symbolStart);
  if (leftParameter === rightParameter) {
    throw new ParseError(
      "左右の仮引数には異なる名前が必要です",
      headerStart + 1,
    );
  }
  if (symbol === leftParameter || symbol === rightParameter) {
    throw new ParseError(
      "演算子名と仮引数名には異なる名前が必要です",
      symbolStart,
    );
  }
  if (
    externalVariables.includes(leftParameter) ||
    externalVariables.includes(rightParameter)
  ) {
    throw new ParseError(
      "仮引数と外部変数には異なる名前が必要です",
      headerStart,
    );
  }
  if (externalVariables.includes(symbol)) {
    throw new ParseError(
      "演算子名と外部変数には異なる名前が必要です",
      headerStart,
    );
  }

  cursor = skipWhitespace(source, headerEnd + 1);
  if (associativity === "left") {
    if (source[cursor] !== ">") {
      throw new ParseError(
        "左結合の演算子定義には宣言の後に「>」が必要です",
        cursor,
      );
    }
    cursor = skipWhitespace(source, cursor + 1);
  }

  if (source[cursor] !== "(") {
    throw new ParseError("演算子定義に優先度式「(...)」が必要です", cursor);
  }
  const precedenceClosing = findMatchingDelimiter(source, cursor, "(", ")");
  if (precedenceClosing === -1) {
    throw new ParseError("優先度式に「)」が必要です", cursor);
  }
  const [precedenceStart, precedenceEnd] = trimSourceRange(
    source,
    cursor + 1,
    precedenceClosing,
  );
  if (precedenceStart === precedenceEnd) {
    throw new ParseError("優先度式を入力してください", cursor + 1);
  }

  return {
    leftParameter,
    symbol,
    symbolStart,
    symbolEnd: symbolStart + symbol.length,
    rightParameter,
    externalVariables,
    precedenceStart,
    precedenceEnd,
    bodyStart,
    bodyEnd: bodyExpressionEnd,
    associativity,
    start,
    end: precedenceClosing + 1,
  };
}

function parseExternalVariableList(
  list: string,
  headerStart: number,
): string[] {
  if (list.trim() === "") return [];

  const listMatch = /^\s*\[([\s\S]*?)\]\s*$/.exec(list);
  if (listMatch === null) {
    throw new ParseError(
      "外部変数は「[name ...]」の形式で指定してください",
      headerStart,
    );
  }

  const rawNames = listMatch[1]!.trim();
  if (rawNames === "") return [];
  if (
    !/^[A-Za-z_][A-Za-z0-9_]*(?:\s+[A-Za-z_][A-Za-z0-9_]*)*$/.test(rawNames)
  ) {
    throw new ParseError(
      "外部変数名を空白区切りのidentifierで指定してください",
      headerStart,
    );
  }

  const names = rawNames.split(/\s+/);
  if (new Set(names).size !== names.length) {
    throw new ParseError("外部変数名が重複しています", headerStart);
  }
  return names;
}

function findMatchingDelimiter(
  source: string,
  opening: number,
  open: string,
  close: string,
): number {
  let depth = 0;
  for (let cursor = opening; cursor < source.length; cursor += 1) {
    if (source[cursor] === open) {
      depth += 1;
    } else if (source[cursor] === close) {
      depth -= 1;
      if (depth === 0) return cursor;
    }
  }
  return -1;
}

function skipWhitespace(source: string, start: number): number {
  let cursor = start;
  while (cursor < source.length && /\s/.test(source[cursor]!)) cursor += 1;
  return cursor;
}

function trimSourceRange(
  source: string,
  start: number,
  end: number,
): [number, number] {
  let trimmedStart = start;
  let trimmedEnd = end;
  while (trimmedStart < trimmedEnd && /\s/.test(source[trimmedStart]!)) {
    trimmedStart += 1;
  }
  while (trimmedEnd > trimmedStart && /\s/.test(source[trimmedEnd - 1]!)) {
    trimmedEnd -= 1;
  }
  return [trimmedStart, trimmedEnd];
}

function tokenize(source: string, operatorConfig: OperatorConfig): Token[] {
  const tokens: Token[] = [];
  const operatorSymbols = [
    ...new Set([...operatorConfig.map(({ symbol }) => symbol), "+", "-"]),
  ].sort((left, right) => right.length - left.length);
  const operatorSymbolSet = new Set(operatorSymbols);
  let cursor = 0;

  while (cursor < source.length) {
    const character = source[cursor];

    if (character === undefined) break;
    if (/\s/.test(character)) {
      cursor += 1;
      continue;
    }

    if (character === "[") {
      const definition = scanOperatorDefinitionAt(source, cursor);
      tokens.push({
        type: "operatorDefinition",
        definition,
        start: definition.start,
        end: definition.end,
      });
      cursor = definition.end;
      continue;
    }

    if (/\d/.test(character)) {
      const start = cursor;
      while (cursor < source.length && /\d/.test(source[cursor]!)) {
        cursor += 1;
      }
      if (source[cursor] === "." && /\d/.test(source[cursor + 1] ?? "")) {
        cursor += 1;
        while (cursor < source.length && /\d/.test(source[cursor]!)) {
          cursor += 1;
        }
      }

      const raw = source.slice(start, cursor);
      tokens.push({
        type: "number",
        raw,
        value: Number(raw),
        start,
        end: cursor,
      });
      continue;
    }

    if (/[A-Za-z_]/.test(character)) {
      const start = cursor;
      cursor += 1;
      while (cursor < source.length) {
        const next = source[cursor];
        if (next === undefined || !/[A-Za-z0-9_]/.test(next)) break;
        cursor += 1;
      }

      const value = source.slice(start, cursor);
      const extendedOperator = operatorSymbols.find(
        (symbol) =>
          symbol.length > value.length && source.startsWith(symbol, start),
      );
      if (extendedOperator !== undefined) {
        cursor = start + extendedOperator.length;
        tokens.push({
          type: "operator",
          value: extendedOperator,
          start,
          end: cursor,
        });
        continue;
      }

      tokens.push({
        type: operatorSymbolSet.has(value) ? "operator" : "identifier",
        value,
        start,
        end: cursor,
      });
      continue;
    }

    const startsRightDynamicOperator = source.startsWith("<{", cursor);
    const operator = startsRightDynamicOperator
      ? undefined
      : operatorSymbols.find((symbol) => source.startsWith(symbol, cursor));
    if (operator !== undefined) {
      tokens.push({
        type: "operator",
        value: operator,
        start: cursor,
        end: cursor + operator.length,
      });
      cursor += operator.length;
      continue;
    }

    if (character === "{" || source.startsWith("<{", cursor)) {
      const prefixLength = character === "{" ? 1 : 2;
      const closing = findDynamicOperatorClosing(source, cursor + prefixLength);
      if (closing === -1) {
        throw new ParseError("動的演算子に「}」が必要です", cursor);
      }

      const rawTarget = source.slice(cursor + prefixLength, closing);
      const target = rawTarget.trim();
      if (target.length === 0) {
        throw new ParseError("{ } の中に演算子が必要です", cursor);
      }
      const leadingWhitespace = rawTarget.length - rawTarget.trimStart().length;
      const trailingWhitespace = rawTarget.length - rawTarget.trimEnd().length;
      const hasLeftSuffix =
        prefixLength === 1 && source.startsWith(">", closing + 1);
      tokens.push({
        type: "dynamicOperator",
        action:
          prefixLength === 2 ? "right" : hasLeftSuffix ? "left" : "precedence",
        target,
        targetStart: cursor + prefixLength + leadingWhitespace,
        targetEnd: closing - trailingWhitespace,
        start: cursor,
        end: closing + 1 + (hasLeftSuffix ? 1 : 0),
      });
      cursor = closing + 1 + (hasLeftSuffix ? 1 : 0);
      continue;
    }

    if (character === "(" || character === ")") {
      tokens.push({
        type: character === "(" ? "leftParen" : "rightParen",
        start: cursor,
        end: cursor + 1,
      });
      cursor += 1;
      continue;
    }

    throw new ParseError(`未対応の文字「${character}」があります`, cursor);
  }

  tokens.push({ type: "eof", start: cursor, end: cursor });
  return tokens;
}

function findDynamicOperatorClosing(source: string, start: number): number {
  let nestedBraces = 0;
  for (let cursor = start; cursor < source.length; cursor += 1) {
    if (source[cursor] === "{") {
      nestedBraces += 1;
    } else if (source[cursor] === "}") {
      if (nestedBraces === 0) return cursor;
      nestedBraces -= 1;
    }
  }
  return -1;
}

class Parser {
  private cursor = 0;

  constructor(
    private readonly source: string,
    private readonly tokens: Token[],
    private readonly operatorDefinitions: OperatorConfig,
    private readonly operatorConfig: ReadonlyMap<
      BinaryOperator,
      OperatorDefinition
    >,
  ) {}

  parse(): ExpressionNode {
    const expression = this.parseBinaryExpression(Number.NEGATIVE_INFINITY);
    const next = this.peek();

    if (next.type !== "eof") {
      const message =
        next.type === "rightParen"
          ? "対応する「(」がありません"
          : "式の途中に解釈できない要素があります";
      throw new ParseError(message, next.start);
    }

    return expression;
  }

  private parseBinaryExpression(minPrecedence: number): ExpressionNode {
    let left = this.parseUnary();

    while (true) {
      const operator = this.peek();
      if (operator.type !== "operator" && operator.type !== "dynamicOperator") {
        break;
      }

      const symbol =
        operator.type === "operator" ? operator.value : operator.target;
      const rule = this.operatorConfig.get(symbol);
      if (operator.type === "dynamicOperator" && rule === undefined) {
        throw new ParseError(
          `動的演算子の対象「${symbol}」が定義されていません`,
          operator.targetStart,
        );
      }
      if (rule === undefined) break;
      if (rule.precedence < minPrecedence) break;

      this.advance();
      const right = this.parseBinaryExpression(
        rule.associativity === "left" ? rule.precedence + 1 : rule.precedence,
      );
      left =
        operator.type === "operator"
          ? {
              type: "BinaryExpression",
              operator: operator.value,
              left,
              right,
              start: left.start,
              end: right.end,
            }
          : {
              type: "DynamicOperatorExpression",
              action: operator.action,
              left,
              target: {
                type: "OperatorReference",
                symbol: operator.target,
                start: operator.targetStart,
                end: operator.targetEnd,
              },
              right,
              controlStart: operator.start,
              start: left.start,
              end: right.end,
            };
    }

    return left;
  }

  private parseUnary(): ExpressionNode {
    const operator = this.peek();
    if (
      operator.type === "operator" &&
      (operator.value === "+" || operator.value === "-")
    ) {
      this.advance();
      const argument = this.parseUnary();
      return {
        type: "UnaryExpression",
        operator: operator.value,
        argument,
        start: operator.start,
        end: argument.end,
      };
    }

    return this.parsePrimary();
  }

  private parsePrimary(): ExpressionNode {
    const token = this.peek();

    if (token.type === "number") {
      this.advance();
      return {
        type: "NumberLiteral",
        value: token.value,
        raw: token.raw,
        start: token.start,
        end: token.end,
      };
    }

    if (token.type === "identifier") {
      this.advance();
      return {
        type: "Identifier",
        name: token.value,
        start: token.start,
        end: token.end,
      };
    }

    if (token.type === "operatorDefinition") {
      this.advance();
      const definition = token.definition;
      return {
        type: "OperatorDefinitionExpression",
        leftParameter: definition.leftParameter,
        target: {
          type: "OperatorReference",
          symbol: definition.symbol,
          start: definition.symbolStart,
          end: definition.symbolEnd,
        },
        rightParameter: definition.rightParameter,
        externalVariables: [...definition.externalVariables],
        precedence: parseSubExpression(
          this.source,
          definition.precedenceStart,
          definition.precedenceEnd,
          this.operatorDefinitions,
        ),
        body: parseSubExpression(
          this.source,
          definition.bodyStart,
          definition.bodyEnd,
          this.operatorDefinitions,
        ),
        bodySource: this.source.slice(definition.bodyStart, definition.bodyEnd),
        associativity: definition.associativity,
        definitionStart: definition.start,
        start: definition.start,
        end: definition.end,
      };
    }

    if (token.type === "leftParen") {
      const opening = this.advance();
      const expression = this.parseBinaryExpression(Number.NEGATIVE_INFINITY);
      const closing = this.peek();
      if (closing.type !== "rightParen") {
        throw new ParseError("「)」が必要です", closing.start);
      }
      this.advance();
      return { ...expression, start: opening.start, end: closing.end };
    }

    if (token.type === "eof") {
      throw new ParseError("式が途中で終わっています", token.start);
    }

    if (token.type === "rightParen") {
      throw new ParseError("「)」の前に式が必要です", token.start);
    }

    const label =
      token.type === "operator"
        ? token.value
        : token.type === "dynamicOperator"
          ? token.target
          : "?";
    throw new ParseError(`演算子「${label}」の前に式が必要です`, token.start);
  }

  private peek(): Token {
    return this.tokens[this.cursor] ?? this.tokens[this.tokens.length - 1]!;
  }

  private advance(): Token {
    const token = this.peek();
    this.cursor += 1;
    return token;
  }
}

export function parseExpression(
  source: string,
  operatorConfig: OperatorConfig = DEFAULT_OPERATOR_CONFIG,
): ExpressionNode {
  const maskedSource = prepareSource(source);

  return parsePreparedExpression(
    maskedSource,
    prepareOperatorConfig(maskedSource, operatorConfig),
  );
}

function prepareOperatorConfig(
  source: string,
  operatorConfig: OperatorConfig,
): OperatorConfig {
  const configError = validateOperatorConfig(operatorConfig);
  if (configError !== null) throw new Error(configError);

  const result = operatorConfig.map((definition) => ({ ...definition }));
  const knownSymbols = new Set(result.map(({ symbol }) => symbol));
  const definitions = scanOperatorDefinitions(source);
  const sourceSymbols = new Set<string>();
  const temporaryPrecedence = 0;

  for (const definition of definitions) {
    if (sourceSymbols.has(definition.symbol)) {
      throw new ParseError(
        `演算子「${definition.symbol}」は複数回定義されています`,
        definition.symbolStart,
      );
    }
    if (knownSymbols.has(definition.symbol)) {
      throw new ParseError(
        `演算子「${definition.symbol}」はすでに定義されています`,
        definition.symbolStart,
      );
    }
    sourceSymbols.add(definition.symbol);
    knownSymbols.add(definition.symbol);
    result.push({
      symbol: definition.symbol,
      precedence: temporaryPrecedence,
      associativity: definition.associativity,
    });
  }
  return result;
}

function parsePreparedExpression(
  source: string,
  operatorConfig: OperatorConfig,
): ExpressionNode {
  return new Parser(
    source,
    tokenize(source, operatorConfig),
    operatorConfig,
    new Map(
      operatorConfig.map((definition) => [definition.symbol, definition]),
    ),
  ).parse();
}

function parseSubExpression(
  source: string,
  start: number,
  end: number,
  operatorConfig: OperatorConfig,
): ExpressionNode {
  try {
    return offsetExpressionNode(
      parsePreparedExpression(source.slice(start, end), operatorConfig),
      start,
    );
  } catch (error) {
    if (error instanceof ParseError) {
      throw new ParseError(error.message, error.position + start);
    }
    throw error;
  }
}

function offsetExpressionNode(
  node: ExpressionNode,
  offset: number,
): ExpressionNode {
  if (node.type === "NumberLiteral") {
    return { ...node, start: node.start + offset, end: node.end + offset };
  }
  if (node.type === "Identifier") {
    return { ...node, start: node.start + offset, end: node.end + offset };
  }
  if (node.type === "OperatorReference") {
    return { ...node, start: node.start + offset, end: node.end + offset };
  }
  if (node.type === "UnaryExpression") {
    return {
      ...node,
      argument: offsetExpressionNode(node.argument, offset),
      start: node.start + offset,
      end: node.end + offset,
    };
  }
  if (node.type === "BinaryExpression") {
    return {
      ...node,
      left: offsetExpressionNode(node.left, offset),
      right: offsetExpressionNode(node.right, offset),
      start: node.start + offset,
      end: node.end + offset,
    };
  }
  if (node.type === "DynamicOperatorExpression") {
    return {
      ...node,
      left: offsetExpressionNode(node.left, offset),
      target: offsetExpressionNode(node.target, offset) as OperatorReference,
      right: offsetExpressionNode(node.right, offset),
      controlStart: node.controlStart + offset,
      start: node.start + offset,
      end: node.end + offset,
    };
  }
  return {
    ...node,
    target: offsetExpressionNode(node.target, offset) as OperatorReference,
    precedence: offsetExpressionNode(node.precedence, offset),
    body: offsetExpressionNode(node.body, offset),
    definitionStart: node.definitionStart + offset,
    start: node.start + offset,
    end: node.end + offset,
  };
}

export type UnitValue = {
  type: "unit";
};

export type RuntimeException = {
  type: "exception";
  value: RuntimeValue;
};

export type RuntimeValue =
  | number
  | RuntimeValue[]
  | UnitValue
  | RuntimeException;

export const UNIT_VALUE: UnitValue = Object.freeze({ type: "unit" });

export function isUnitValue(value: unknown): value is UnitValue {
  return (
    typeof value === "object" &&
    value !== null &&
    !Array.isArray(value) &&
    "type" in value &&
    value.type === "unit"
  );
}

export function isRuntimeException(value: unknown): value is RuntimeException {
  return (
    typeof value === "object" &&
    value !== null &&
    !Array.isArray(value) &&
    "type" in value &&
    value.type === "exception"
  );
}

export type EvaluationEnvironment = Map<string, RuntimeValue>;
export type EvaluationIO = {
  read: (stream: number, count: number) => RuntimeValue[] | null;
  write: (stream: number, value: RuntimeValue) => number | null;
};

// JavaScript arrays use a uint32 length; this is a runtime implementation limit.
// Hosts may impose a smaller practical limit through available memory.
const RUNTIME_MAX_ARRAY_LENGTH = 2 ** 32 - 1;

class LocalEvaluationEnvironment extends Map<string, RuntimeValue> {
  readonly rootEnvironment: EvaluationEnvironment;
  private readonly externalNames: ReadonlySet<string>;

  constructor(
    parentEnvironment: EvaluationEnvironment,
    externalNames: readonly string[],
  ) {
    super();
    this.rootEnvironment =
      parentEnvironment instanceof LocalEvaluationEnvironment
        ? parentEnvironment.rootEnvironment
        : parentEnvironment;
    this.externalNames = new Set(externalNames);
  }

  override get(name: string): RuntimeValue | undefined {
    return this.externalNames.has(name)
      ? this.rootEnvironment.get(name)
      : super.get(name);
  }

  override has(name: string): boolean {
    return this.externalNames.has(name)
      ? this.rootEnvironment.has(name)
      : super.has(name);
  }

  override set(name: string, value: RuntimeValue): this {
    if (this.externalNames.has(name)) {
      this.rootEnvironment.set(name, value);
      return this;
    }
    return super.set(name, value);
  }
}

export function evaluateExpression(
  node: ExpressionNode,
  operatorConfig: OperatorConfig = DEFAULT_OPERATOR_CONFIG,
  environment: EvaluationEnvironment = new Map(),
  io?: EvaluationIO,
): RuntimeValue | null {
  return evaluateNode(
    node,
    new Map(
      operatorConfig.map((definition) => [definition.symbol, definition]),
    ),
    environment,
    io,
  );
}

export type ProgramEvaluationResult = {
  value: RuntimeValue | null;
  ast: ExpressionNode;
  operatorConfig: OperatorConfig;
  reparses: number;
  completed: boolean;
};

export type ProgramEvaluationOptions = {
  maxSteps?: number;
  maxReparses?: number;
  allowRecursion?: boolean;
  snapshotStreams?: () => ProgramStreamSnapshot[];
};

export type ProgramStreamSnapshot = {
  id: number;
  consumed: number;
  remaining: RuntimeValue[];
  output: RuntimeValue[];
};

export type ProgramTraceEvent =
  | "initial"
  | "evaluate"
  | "rebuild"
  | "complete"
  | "halt";

export type ProgramTraceStep = {
  index: number;
  event: ProgramTraceEvent;
  detail: string;
  node: ExpressionNode | null;
  value: RuntimeValue | null;
  ast: ExpressionNode;
  operatorConfig: OperatorConfig;
  environment: [string, RuntimeValue][];
  streams: ProgramStreamSnapshot[];
  reparses: number;
};

export type ProgramTraceResult = ProgramEvaluationResult & {
  steps: ProgramTraceStep[];
};

export type ProgramExecutionSession = {
  initialStep: ProgramTraceStep;
  next: () => ProgramTraceStep | null;
  getResult: () => ProgramEvaluationResult;
};

type DynamicResume = {
  controlStart: number;
  left: RuntimeValue | null;
  right: RuntimeValue | null;
  hasUncomputedPredecessor: boolean;
};

type RuntimeOperatorDefinitions = Map<
  BinaryOperator,
  OperatorDefinitionExpression
>;

type RuntimeEvaluationContext = {
  allowRecursion: boolean;
  activeDefinitions: OperatorDefinitionExpression[];
  failure: string | null;
};

type ProgramExecutionInternalOptions = {
  inheritedRuntimeDefinitions?: ReadonlyMap<
    BinaryOperator,
    OperatorDefinitionExpression
  >;
  evaluationContext?: RuntimeEvaluationContext;
};

export function evaluateProgram(
  source: string,
  initialOperatorConfig: OperatorConfig = DEFAULT_OPERATOR_CONFIG,
  environment: EvaluationEnvironment = new Map(),
  io?: EvaluationIO,
  options: ProgramEvaluationOptions = {},
): ProgramEvaluationResult {
  const trace = traceProgram(
    source,
    initialOperatorConfig,
    environment,
    io,
    options,
  );
  return {
    value: trace.value,
    ast: trace.ast,
    operatorConfig: trace.operatorConfig,
    reparses: trace.reparses,
    completed: trace.completed,
  };
}

export function traceProgram(
  source: string,
  initialOperatorConfig: OperatorConfig = DEFAULT_OPERATOR_CONFIG,
  environment: EvaluationEnvironment = new Map(),
  io?: EvaluationIO,
  options: ProgramEvaluationOptions = {},
): ProgramTraceResult {
  const session = createProgramExecutionSession(
    source,
    initialOperatorConfig,
    environment,
    io,
    {
      ...options,
      maxSteps: options.maxSteps ?? 100_000,
      maxReparses: options.maxReparses ?? 1_000,
    },
  );
  const steps = [session.initialStep];

  for (;;) {
    const step = session.next();
    if (step === null) break;
    steps.push(step);
  }

  return { ...session.getResult(), steps };
}

export function createProgramExecutionSession(
  source: string,
  initialOperatorConfig: OperatorConfig = DEFAULT_OPERATOR_CONFIG,
  environment: EvaluationEnvironment = new Map(),
  io?: EvaluationIO,
  options: ProgramEvaluationOptions = {},
  internalOptions: ProgramExecutionInternalOptions = {},
): ProgramExecutionSession {
  const maskedSource = prepareSource(source);
  const maxSteps = options.maxSteps ?? Number.POSITIVE_INFINITY;
  const maxReparses = options.maxReparses ?? Number.POSITIVE_INFINITY;
  let operatorConfig = prepareOperatorConfig(
    maskedSource,
    initialOperatorConfig,
  );
  let ast = parsePreparedExpression(maskedSource, operatorConfig);
  let executionSteps = getProgramSteps(ast, operatorConfig);
  let evaluationBranches = getEvaluationBranches(
    ast,
    executionSteps,
    operatorConfig,
  );
  const values = new Map<string, RuntimeValue | null>();
  const shortCircuitValues = new Map<string, RuntimeValue | null>();
  let resume: DynamicResume | null = null;
  let definitionResume: number | null = null;
  const registeredDefinitionStarts = new Map<BinaryOperator, number>();
  const inheritedRuntimeDefinitions: RuntimeOperatorDefinitions = new Map(
    internalOptions.inheritedRuntimeDefinitions,
  );
  const evaluationContext: RuntimeEvaluationContext =
    internalOptions.evaluationContext ?? {
      allowRecursion: options.allowRecursion ?? false,
      activeDefinitions: [],
      failure: null,
    };
  let runtimeDefinitions: RuntimeOperatorDefinitions = new Map(
    inheritedRuntimeDefinitions,
  );
  let cursor = 0;
  let executedSteps = 0;
  let reparses = 0;
  let recordedSteps = 0;
  let terminated = false;
  let completed = false;
  let finalValue: RuntimeValue | null = null;

  const record = (
    event: ProgramTraceEvent,
    detail: string,
    node: ExpressionNode | null,
    value: RuntimeValue | null,
  ): ProgramTraceStep => {
    const step: ProgramTraceStep = {
      index: recordedSteps,
      event,
      detail,
      node,
      value: cloneRuntimeValue(value),
      ast,
      operatorConfig: operatorConfig.map((definition) => ({ ...definition })),
      environment: [...environment.entries()]
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([name, environmentValue]) => [
          name,
          cloneRuntimeValue(environmentValue)!,
        ]),
      streams: (options.snapshotStreams?.() ?? []).map((stream) => ({
        id: stream.id,
        consumed: stream.consumed,
        remaining: stream.remaining.map((item) => cloneRuntimeValue(item)!),
        output: stream.output.map((item) => cloneRuntimeValue(item)!),
      })),
      reparses,
    };
    recordedSteps += 1;
    return step;
  };

  const finish = (
    event: "complete" | "halt",
    detail: string,
    node: ExpressionNode | null,
    value: RuntimeValue | null,
  ) => {
    terminated = true;
    completed = event === "complete";
    finalValue = value;
    return record(event, detail, node, value);
  };

  const initialStep = record("initial", "実行開始", null, null);

  const completeNode = (node: ExpressionNode, value: RuntimeValue | null) => {
    values.set(programNodeKey(node), value);
    cursor += 1;
    const branch = evaluationBranches.get(node);
    if (branch === undefined) return;
    const shortCircuit = getBranchShortCircuitValue(branch, value);
    if (!shortCircuit.applies) return;
    shortCircuitValues.set(programNodeKey(branch.parent), shortCircuit.value);
    cursor = branch.parentIndex;
  };

  const next = (): ProgramTraceStep | null => {
    if (terminated) return null;
    if (cursor >= executionSteps.length) {
      const value = values.get(programNodeKey(ast)) ?? null;
      return finish("complete", "実行完了", null, value);
    }
    if (executedSteps >= maxSteps) {
      const value = values.get(programNodeKey(ast)) ?? null;
      return finish("halt", "評価ステップ数の上限に到達", null, value);
    }

    const node = executionSteps[cursor]!;
    executedSteps += 1;

    if (node.type === "NumberLiteral") {
      completeNode(node, node.value);
      return record(
        "evaluate",
        `数値 ${node.raw} を読み込み`,
        node,
        node.value,
      );
    }

    if (node.type === "Identifier") {
      const value = environment.get(node.name) ?? null;
      completeNode(node, value);
      return record("evaluate", `変数 ${node.name} を参照`, node, value);
    }

    if (node.type === "OperatorReference") {
      cursor += 1;
      return record("evaluate", `演算子 ${node.symbol} を参照`, node, null);
    }

    if (node.type === "OperatorDefinitionExpression") {
      if (definitionResume === node.definitionStart) {
        definitionResume = null;
        completeNode(node, UNIT_VALUE);
        return record(
          "evaluate",
          `演算子 ${node.target.symbol} の定義を登録`,
          node,
          UNIT_VALUE,
        );
      }

      const precedence = values.get(programNodeKey(node.precedence)) ?? null;
      if (isRuntimeException(precedence)) {
        completeNode(node, precedence);
        return record(
          "evaluate",
          `演算子 ${node.target.symbol} の定義へ例外を伝播`,
          node,
          precedence,
        );
      }
      if (typeof precedence !== "number" || !Number.isInteger(precedence)) {
        completeNode(node, null);
        return record(
          "evaluate",
          `演算子 ${node.target.symbol} の優先度は整数である必要があります`,
          node,
          null,
        );
      }

      const currentRule = operatorConfig.find(
        ({ symbol }) => symbol === node.target.symbol,
      );
      if (currentRule === undefined) {
        completeNode(node, null);
        return record(
          "evaluate",
          `演算子 ${node.target.symbol} の仮定義が見つかりません`,
          node,
          null,
        );
      }

      registeredDefinitionStarts.set(node.target.symbol, node.definitionStart);
      runtimeDefinitions.set(node.target.symbol, node);
      if (
        currentRule.precedence === precedence &&
        currentRule.associativity === node.associativity
      ) {
        completeNode(node, UNIT_VALUE);
        return record(
          "evaluate",
          `演算子 ${node.target.symbol} の定義を登録`,
          node,
          UNIT_VALUE,
        );
      }

      reparses += 1;
      if (reparses > maxReparses) {
        return finish("halt", "AST再構築回数の上限に到達", node, null);
      }

      operatorConfig = operatorConfig.map((definition) =>
        definition.symbol === node.target.symbol
          ? {
              ...definition,
              precedence,
              associativity: node.associativity,
            }
          : { ...definition },
      );
      ast = parsePreparedExpression(maskedSource, operatorConfig);
      executionSteps = getProgramSteps(ast, operatorConfig);
      evaluationBranches = getEvaluationBranches(
        ast,
        executionSteps,
        operatorConfig,
      );
      shortCircuitValues.clear();
      runtimeDefinitions = new Map(inheritedRuntimeDefinitions);
      for (const [symbol, definition] of collectRegisteredOperatorDefinitions(
        ast,
        registeredDefinitionStarts,
      )) {
        runtimeDefinitions.set(symbol, definition);
      }
      const resumedAt = executionSteps.findIndex(
        (candidate) =>
          candidate.type === "OperatorDefinitionExpression" &&
          candidate.definitionStart === node.definitionStart,
      );
      if (resumedAt === -1) {
        return finish("halt", "再開する定義ノードを特定できません", node, null);
      }
      definitionResume = node.definitionStart;
      cursor = resumedAt;
      return record(
        "rebuild",
        `演算子 ${node.target.symbol} を定義してAST全体を再構築`,
        executionSteps[resumedAt]!,
        UNIT_VALUE,
      );
    }

    const nodeKey = programNodeKey(node);
    if (shortCircuitValues.has(nodeKey)) {
      const value = shortCircuitValues.get(nodeKey) ?? null;
      shortCircuitValues.delete(nodeKey);
      completeNode(node, value);
      const label =
        node.type === "BinaryExpression"
          ? node.operator
          : node.type === "DynamicOperatorExpression"
            ? node.target.symbol
            : node.operator;
      return record("evaluate", `演算子 ${label} を短絡評価`, node, value);
    }

    if (node.type === "UnaryExpression") {
      const argument = values.get(programNodeKey(node.argument)) ?? null;
      const value = isRuntimeException(argument)
        ? argument
        : typeof argument === "number"
          ? node.operator === "-"
            ? -argument
            : argument
          : null;
      completeNode(node, value);
      return record(
        "evaluate",
        `単項演算子 ${node.operator} を評価`,
        node,
        value,
      );
    }

    if (node.type === "BinaryExpression") {
      const rules = new Map(
        operatorConfig.map((definition) => [definition.symbol, definition]),
      );
      const left = values.get(programNodeKey(node.left)) ?? null;
      const right = values.get(programNodeKey(node.right)) ?? null;
      const value = evaluateCompletedBinary(
        node,
        left,
        right,
        rules,
        environment,
        io,
        (candidate) => values.get(programNodeKey(candidate)) ?? null,
        runtimeDefinitions,
        evaluationContext,
      );
      if (evaluationContext.failure !== null) {
        return finish("halt", evaluationContext.failure, node, null);
      }
      completeNode(node, value);
      return record(
        "evaluate",
        `二項演算子 ${node.operator} を評価`,
        node,
        value,
      );
    }

    const rules = new Map(
      operatorConfig.map((definition) => [definition.symbol, definition]),
    );
    const currentResume: DynamicResume | null = resume;
    const isResuming = currentResume?.controlStart === node.controlStart;
    const operands: Pick<DynamicResume, "left" | "right"> = isResuming
      ? { left: currentResume.left, right: currentResume.right }
      : {
          left: values.get(programNodeKey(node.left)) ?? null,
          right: values.get(programNodeKey(node.right)) ?? null,
        };
    if (isResuming) {
      resume = null;
      if (currentResume.hasUncomputedPredecessor) {
        // The missing predecessor belongs to an ancestor that will consume
        // an unavailable operand. The dynamic node itself still resumes with
        // the value it had computed before the rebuild.
        completeNode(node, operands.right);
        return next();
      }
    }
    const exceptionalOperand = getExceptionalOperand(
      node,
      operands.left,
      operands.right,
      rules,
    );
    if (exceptionalOperand !== null) {
      completeNode(node, exceptionalOperand);
      return record(
        "evaluate",
        `演算子 ${node.target.symbol} へ例外を伝播`,
        node,
        exceptionalOperand,
      );
    }
    const changedConfig = updateDynamicOperatorRule(
      operatorConfig,
      node,
      operands.left,
      operands.right,
    );
    if (changedConfig === null) {
      completeNode(node, operands.right);
      return next();
    }

    reparses += 1;
    if (reparses > maxReparses) {
      return finish("halt", "AST再構築回数の上限に到達", node, null);
    }

    operatorConfig = changedConfig;
    ast = parsePreparedExpression(maskedSource, operatorConfig);
    executionSteps = getProgramSteps(ast, operatorConfig);
    evaluationBranches = getEvaluationBranches(
      ast,
      executionSteps,
      operatorConfig,
    );
    shortCircuitValues.clear();
    runtimeDefinitions = new Map(inheritedRuntimeDefinitions);
    for (const [symbol, definition] of collectRegisteredOperatorDefinitions(
      ast,
      registeredDefinitionStarts,
    )) {
      runtimeDefinitions.set(symbol, definition);
    }
    const resumedAt = executionSteps.findIndex(
      (candidate) =>
        candidate.type === "DynamicOperatorExpression" &&
        candidate.controlStart === node.controlStart,
    );
    if (resumedAt === -1) {
      return finish("halt", "再開する制御ノードを特定できません", node, null);
    }
    const resumedNode = executionSteps[resumedAt]!;
    resume = {
      controlStart: node.controlStart,
      ...operands,
      hasUncomputedPredecessor: hasUncomputedPredecessor(
        ast,
        resumedNode,
        operatorConfig,
        values,
      ),
    };
    cursor = resumedAt;
    return record(
      "rebuild",
      `演算子 ${node.target.symbol} の規則を変更してAST全体を再構築`,
      resumedNode,
      operands.right,
    );
  };

  return {
    initialStep,
    next,
    getResult: () => ({
      value: terminated
        ? finalValue
        : (values.get(programNodeKey(ast)) ?? null),
      ast,
      operatorConfig,
      reparses,
      completed,
    }),
  };
}

function cloneRuntimeValue(value: RuntimeValue | null): RuntimeValue | null {
  if (value === null || typeof value === "number") return value;
  if (Array.isArray(value)) {
    return value.map((item) => cloneRuntimeValue(item)!);
  }
  if (isUnitValue(value)) return UNIT_VALUE;
  return { type: "exception", value: cloneRuntimeValue(value.value)! };
}

function getProgramSteps(
  root: ExpressionNode,
  operatorConfig: OperatorConfig,
): ExpressionNode[] {
  const rules = new Map(
    operatorConfig.map((definition) => [definition.symbol, definition]),
  );
  const steps: ExpressionNode[] = [];

  const visit = (node: ExpressionNode) => {
    if (node.type === "UnaryExpression") {
      visit(node.argument);
    } else if (node.type === "OperatorDefinitionExpression") {
      visit(node.precedence);
    } else if (node.type === "BinaryExpression") {
      getBinaryEvaluationChildren(node, rules).forEach(visit);
    } else if (node.type === "DynamicOperatorExpression") {
      getDynamicEvaluationChildren(node, rules).forEach(visit);
    }
    steps.push(node);
  };

  visit(root);
  return steps;
}

function hasUncomputedPredecessor(
  root: ExpressionNode,
  target: ExpressionNode,
  operatorConfig: OperatorConfig,
  values: ReadonlyMap<string, RuntimeValue | null>,
): boolean {
  const rules = new Map(
    operatorConfig.map((definition) => [definition.symbol, definition]),
  );

  const visit = (
    node: ExpressionNode,
  ): { found: boolean; hasUncomputedPredecessor: boolean } => {
    if (node === target) {
      return { found: true, hasUncomputedPredecessor: false };
    }

    const children: readonly ExpressionNode[] =
      node.type === "UnaryExpression"
        ? [node.argument]
        : node.type === "OperatorDefinitionExpression"
          ? [node.precedence]
          : node.type === "BinaryExpression"
            ? getBinaryEvaluationChildren(node, rules)
            : node.type === "DynamicOperatorExpression"
              ? getDynamicEvaluationChildren(node, rules)
              : [];

    for (let index = 0; index < children.length; index += 1) {
      const result = visit(children[index]!);
      if (!result.found) continue;
      const missingEarlierChild = children
        .slice(0, index)
        .some((child) => !values.has(programNodeKey(child)));
      return {
        found: true,
        hasUncomputedPredecessor:
          result.hasUncomputedPredecessor || missingEarlierChild,
      };
    }

    return { found: false, hasUncomputedPredecessor: false };
  };

  return visit(root).hasUncomputedPredecessor;
}

type LogicalOperator = "&&" | "||";

type EvaluationBranch = {
  kind: "exception" | "logical" | "catch" | "catchAssignment" | "throw";
  operator?: LogicalOperator;
  parent: BinaryExpression | DynamicOperatorExpression;
  parentIndex: number;
};

function getEvaluationBranches(
  root: ExpressionNode,
  executionSteps: ExpressionNode[],
  operatorConfig: OperatorConfig,
): Map<ExpressionNode, EvaluationBranch> {
  const rules = new Map(
    operatorConfig.map((definition) => [definition.symbol, definition]),
  );
  const stepIndexes = new Map(
    executionSteps.map((node, index) => [node, index]),
  );
  const branches = new Map<ExpressionNode, EvaluationBranch>();

  const visit = (node: ExpressionNode) => {
    if (node.type === "UnaryExpression") {
      visit(node.argument);
      return;
    }
    if (node.type === "OperatorDefinitionExpression") {
      visit(node.precedence);
      return;
    }
    if (node.type === "BinaryExpression") {
      const parentIndex = stepIndexes.get(node);
      const [first] = getBinaryEvaluationChildren(node, rules);
      if (parentIndex !== undefined) {
        const operator = canonicalOperator(node.operator);
        const catchAssignmentTarget = getCatchAssignmentTarget(node.operator);
        branches.set(first, {
          kind: isLogicalOperator(operator)
            ? "logical"
            : operator === "catch"
              ? "catch"
              : catchAssignmentTarget !== null
                ? "catchAssignment"
                : operator === "throw"
                  ? "throw"
                  : "exception",
          operator: isLogicalOperator(operator) ? operator : undefined,
          parent: node,
          parentIndex,
        });
      }
      visit(node.left);
      visit(node.right);
      return;
    }
    if (node.type === "DynamicOperatorExpression") {
      const parentIndex = stepIndexes.get(node);
      const [first] = getDynamicEvaluationChildren(node, rules);
      if (parentIndex !== undefined) {
        branches.set(first, {
          kind: "exception",
          parent: node,
          parentIndex,
        });
      }
      visit(node.left);
      visit(node.target);
      visit(node.right);
    }
  };

  visit(root);
  return branches;
}

function getBinaryEvaluationChildren(
  node: BinaryExpression,
  rules: ReadonlyMap<BinaryOperator, OperatorDefinition>,
): readonly [ExpressionNode, ExpressionNode] {
  const operator = canonicalOperator(node.operator);
  if (isLogicalOperator(operator) || operator === "throw") {
    return [node.left, node.right];
  }
  const catchAssignmentTarget = getCatchAssignmentTarget(node.operator);
  if (catchAssignmentTarget === "left") return [node.right, node.left];
  if (catchAssignmentTarget === "right") return [node.left, node.right];
  return rules.get(node.operator)?.associativity === "right"
    ? [node.right, node.left]
    : [node.left, node.right];
}

function getDynamicEvaluationChildren(
  node: DynamicOperatorExpression,
  rules: ReadonlyMap<BinaryOperator, OperatorDefinition>,
): readonly [ExpressionNode, ExpressionNode] {
  return rules.get(node.target.symbol)?.associativity === "right"
    ? [node.right, node.left]
    : [node.left, node.right];
}

function isLogicalOperator(operator: string): operator is LogicalOperator {
  return operator === "&&" || operator === "||";
}

function getShortCircuitValue(
  operator: LogicalOperator,
  left: RuntimeValue | null,
): { applies: boolean; value: RuntimeValue | null } {
  if (left === null) return { applies: true, value: null };
  if (isRuntimeException(left)) return { applies: true, value: left };
  const truthy = isTruthy(left);
  if (truthy === null) return { applies: true, value: null };
  if (operator === "&&" && !truthy) {
    return { applies: true, value: left };
  }
  if (operator === "||" && truthy) {
    return { applies: true, value: left };
  }
  return { applies: false, value: null };
}

function getBranchShortCircuitValue(
  branch: EvaluationBranch,
  value: RuntimeValue | null,
): { applies: boolean; value: RuntimeValue | null } {
  if (branch.kind === "logical") {
    return getShortCircuitValue(branch.operator!, value);
  }
  if (branch.kind === "catch" || branch.kind === "catchAssignment") {
    return isRuntimeException(value)
      ? { applies: false, value: null }
      : { applies: true, value };
  }
  if (branch.kind === "throw") {
    if (isRuntimeException(value)) return { applies: true, value };
    if (typeof value !== "number") return { applies: true, value: null };
    return value === 0
      ? { applies: true, value: UNIT_VALUE }
      : { applies: false, value: null };
  }
  return isRuntimeException(value)
    ? { applies: true, value }
    : { applies: false, value: null };
}

function isTruthy(value: RuntimeValue): boolean | null {
  if (typeof value === "number") return value !== 0;
  if (Array.isArray(value)) return true;
  return null;
}

function programNodeKey(node: ExpressionNode): string {
  if (node.type === "BinaryExpression") {
    return `${node.type}:${node.start}:${node.end}:${node.operator}`;
  }
  if (node.type === "UnaryExpression") {
    return `${node.type}:${node.start}:${node.end}:${node.operator}`;
  }
  if (node.type === "Identifier") {
    return `${node.type}:${node.start}:${node.end}:${node.name}`;
  }
  if (node.type === "NumberLiteral") {
    return `${node.type}:${node.start}:${node.end}:${node.raw}`;
  }
  if (node.type === "OperatorReference") {
    return `${node.type}:${node.start}:${node.end}:${node.symbol}`;
  }
  if (node.type === "OperatorDefinitionExpression") {
    return `${node.type}:${node.definitionStart}:${node.target.symbol}`;
  }
  return `${node.type}:${node.controlStart}:${node.start}:${node.end}:${node.action}:${node.target.symbol}`;
}

function updateDynamicOperatorRule(
  operatorConfig: OperatorConfig,
  node: DynamicOperatorExpression,
  left: RuntimeValue | null,
  right: RuntimeValue | null,
): OperatorConfig | null {
  if (left !== 0) return null;
  const current = operatorConfig.find(
    (definition) => definition.symbol === node.target.symbol,
  );
  if (current === undefined) return null;

  const next = { ...current };
  if (node.action === "precedence") {
    if (typeof right !== "number" || !Number.isInteger(right)) return null;
    next.precedence = right;
  } else {
    next.associativity = node.action;
  }

  if (
    next.precedence === current.precedence &&
    next.associativity === current.associativity
  ) {
    return null;
  }
  return operatorConfig.map((definition) =>
    definition.symbol === current.symbol ? next : { ...definition },
  );
}

function evaluateNode(
  node: ExpressionNode,
  operatorConfig: ReadonlyMap<BinaryOperator, OperatorDefinition>,
  environment: EvaluationEnvironment,
  io?: EvaluationIO,
  userDefinitions: RuntimeOperatorDefinitions = new Map(),
): RuntimeValue | null {
  if (node.type === "NumberLiteral") return node.value;
  if (node.type === "Identifier") return environment.get(node.name) ?? null;
  if (
    node.type === "OperatorReference" ||
    node.type === "DynamicOperatorExpression"
  ) {
    return null;
  }
  if (node.type === "OperatorDefinitionExpression") {
    const precedence = evaluateNode(
      node.precedence,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(precedence)) return precedence;
    if (typeof precedence !== "number" || !Number.isInteger(precedence)) {
      return null;
    }
    userDefinitions.set(node.target.symbol, node);
    return UNIT_VALUE;
  }
  if (node.type === "UnaryExpression") {
    const value = evaluateNode(
      node.argument,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(value)) return value;
    if (typeof value !== "number") return null;
    return node.operator === "-" ? -value : value;
  }

  const operator = canonicalOperator(node.operator);

  if (operator === "catch") {
    const [protectedNode, fallbackNode] = getBinaryEvaluationChildren(
      node,
      operatorConfig,
    );
    const protectedValue = evaluateNode(
      protectedNode,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    return isRuntimeException(protectedValue)
      ? evaluateNode(
          fallbackNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        )
      : protectedValue;
  }

  const catchAssignmentTarget = getCatchAssignmentTarget(node.operator);
  if (catchAssignmentTarget !== null) {
    const protectedNode =
      catchAssignmentTarget === "left" ? node.right : node.left;
    const protectedValue = evaluateNode(
      protectedNode,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (!isRuntimeException(protectedValue)) return protectedValue;

    const targetNode =
      catchAssignmentTarget === "left" ? node.left : node.right;
    const target = resolveAssignmentTarget(
      targetNode,
      environment,
      (indexNode) =>
        evaluateNode(
          indexNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        ),
    );
    if (target === null || isRuntimeException(target)) return target;
    return writeAssignmentTarget(target, protectedValue.value, environment)
      ? protectedValue.value
      : null;
  }

  if (operator === "throw") {
    const left = evaluateNode(
      node.left,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(left)) return left;
    if (typeof left !== "number") return null;
    if (left === 0) return UNIT_VALUE;
    const right = evaluateNode(
      node.right,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (right === null || isRuntimeException(right)) return right;
    return { type: "exception", value: right };
  }

  if (isLogicalOperator(operator)) {
    const left = evaluateNode(
      node.left,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    const shortCircuit = getShortCircuitValue(operator, left);
    if (shortCircuit.applies) return shortCircuit.value;
    return evaluateNode(
      node.right,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
  }

  const compoundAssignment = getCompoundAssignment(node.operator);
  if (compoundAssignment?.direction === "left") {
    const right = evaluateNode(
      node.right,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(right)) return right;
    const target = resolveAssignmentTarget(
      node.left,
      environment,
      (indexNode) =>
        evaluateNode(
          indexNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        ),
    );
    if (isRuntimeException(target)) return target;
    const current =
      target === null
        ? evaluateNode(
            node.left,
            operatorConfig,
            environment,
            io,
            userDefinitions,
          )
        : target.current;
    if (isRuntimeException(current)) return current;
    const result = evaluateValueOperator(
      compoundAssignment.operator,
      current,
      right,
    );
    if (result === null) return null;
    if (target !== null) writeAssignmentTarget(target, result, environment);
    return result;
  }

  if (compoundAssignment?.direction === "right") {
    const left = evaluateNode(
      node.left,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(left)) return left;
    const target = resolveAssignmentTarget(
      node.right,
      environment,
      (indexNode) =>
        evaluateNode(
          indexNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        ),
    );
    if (isRuntimeException(target)) return target;
    const current =
      target === null
        ? evaluateNode(
            node.right,
            operatorConfig,
            environment,
            io,
            userDefinitions,
          )
        : target.current;
    if (isRuntimeException(current)) return current;
    const result = evaluateValueOperator(
      compoundAssignment.operator,
      left,
      current,
    );
    if (result === null) return null;
    if (target !== null) writeAssignmentTarget(target, result, environment);
    return result;
  }

  if (node.operator === "<-") {
    const value = evaluateNode(
      node.right,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (value === null || isRuntimeException(value)) return value;
    const target = resolveAssignmentTarget(
      node.left,
      environment,
      (indexNode) =>
        evaluateNode(
          indexNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        ),
    );
    if (isRuntimeException(target)) return target;
    if (target !== null) writeAssignmentTarget(target, value, environment);
    return value;
  }

  if (node.operator === "->") {
    const value = evaluateNode(
      node.left,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (value === null || isRuntimeException(value)) return value;
    const target = resolveAssignmentTarget(
      node.right,
      environment,
      (indexNode) =>
        evaluateNode(
          indexNode,
          operatorConfig,
          environment,
          io,
          userDefinitions,
        ),
    );
    if (isRuntimeException(target)) return target;
    if (target !== null) writeAssignmentTarget(target, value, environment);
    return value;
  }

  if (node.operator === ";") {
    const [firstNode, secondNode] = getBinaryEvaluationChildren(
      node,
      operatorConfig,
    );
    const first = evaluateNode(
      firstNode,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(first)) return first;
    const second = evaluateNode(
      secondNode,
      operatorConfig,
      environment,
      io,
      userDefinitions,
    );
    if (isRuntimeException(second)) return second;
    const left = firstNode === node.left ? first : second;
    const right = firstNode === node.left ? second : first;
    return operatorConfig.get(";")?.associativity === "right" ? left : right;
  }

  const [firstNode, secondNode] = getBinaryEvaluationChildren(
    node,
    operatorConfig,
  );
  const first = evaluateNode(
    firstNode,
    operatorConfig,
    environment,
    io,
    userDefinitions,
  );
  if (isRuntimeException(first)) return first;
  const second = evaluateNode(
    secondNode,
    operatorConfig,
    environment,
    io,
    userDefinitions,
  );
  if (isRuntimeException(second)) return second;
  const left = firstNode === node.left ? first : second;
  const right = firstNode === node.left ? second : first;

  if (operator === "read") {
    if (!isStream(left) || !isValidCount(right) || io === undefined)
      return null;
    const result = io.read(left, right);
    if (result === null || result.length > right) return null;
    return result;
  }

  if (operator === "write") {
    if (
      !isStream(left) ||
      right === null ||
      !isWritableValue(right) ||
      io === undefined
    ) {
      return null;
    }
    const written = io.write(left, right);
    const requested = Array.isArray(right) ? right.length : 1;
    if (
      written === null ||
      !Number.isInteger(written) ||
      written < 0 ||
      written > requested
    ) {
      return null;
    }
    return written;
  }

  const userDefinition = userDefinitions.get(node.operator);
  return userDefinition === undefined
    ? evaluateValueOperator(operator, left, right)
    : evaluateUserDefinedOperator(
        userDefinition,
        left,
        right,
        operatorConfig,
        environment,
        io,
        userDefinitions,
      );
}

function evaluateCompletedBinary(
  node: BinaryExpression,
  left: RuntimeValue | null,
  right: RuntimeValue | null,
  operatorConfig: ReadonlyMap<BinaryOperator, OperatorDefinition>,
  environment: EvaluationEnvironment,
  io?: EvaluationIO,
  resolveValue: (node: ExpressionNode) => RuntimeValue | null = () => null,
  userDefinitions: RuntimeOperatorDefinitions = new Map(),
  evaluationContext?: RuntimeEvaluationContext,
): RuntimeValue | null {
  const operator = canonicalOperator(node.operator);

  if (operator === "catch") {
    const associativity =
      operatorConfig.get(node.operator)?.associativity ?? "left";
    const protectedValue = associativity === "right" ? right : left;
    const fallbackValue = associativity === "right" ? left : right;
    return isRuntimeException(protectedValue) ? fallbackValue : protectedValue;
  }

  const catchAssignmentTarget = getCatchAssignmentTarget(node.operator);
  if (catchAssignmentTarget !== null) {
    const protectedValue = catchAssignmentTarget === "left" ? right : left;
    if (!isRuntimeException(protectedValue)) return protectedValue;

    const targetNode =
      catchAssignmentTarget === "left" ? node.left : node.right;
    const target = resolveAssignmentTarget(
      targetNode,
      environment,
      resolveValue,
    );
    if (target === null || isRuntimeException(target)) return target;
    return writeAssignmentTarget(target, protectedValue.value, environment)
      ? protectedValue.value
      : null;
  }

  if (operator === "throw") {
    if (isRuntimeException(left)) return left;
    if (typeof left !== "number") return null;
    if (left === 0) return UNIT_VALUE;
    if (right === null || isRuntimeException(right)) return right;
    return { type: "exception", value: right };
  }

  const exceptionalOperand = getExceptionalOperand(
    node,
    left,
    right,
    operatorConfig,
  );
  if (exceptionalOperand !== null) return exceptionalOperand;

  if (isLogicalOperator(operator)) {
    const shortCircuit = getShortCircuitValue(operator, left);
    return shortCircuit.applies ? shortCircuit.value : right;
  }

  const compoundAssignment = getCompoundAssignment(node.operator);
  if (compoundAssignment?.direction === "left") {
    const target = resolveAssignmentTarget(
      node.left,
      environment,
      resolveValue,
    );
    if (isRuntimeException(target)) return target;
    const current = target === null ? left : target.current;
    const result = evaluateValueOperator(
      compoundAssignment.operator,
      current,
      right,
    );
    if (result === null) return null;
    if (target !== null) writeAssignmentTarget(target, result, environment);
    return result;
  }

  if (compoundAssignment?.direction === "right") {
    const target = resolveAssignmentTarget(
      node.right,
      environment,
      resolveValue,
    );
    if (isRuntimeException(target)) return target;
    const current = target === null ? right : target.current;
    const result = evaluateValueOperator(
      compoundAssignment.operator,
      left,
      current,
    );
    if (result === null) return null;
    if (target !== null) writeAssignmentTarget(target, result, environment);
    return result;
  }

  if (node.operator === "<-") {
    if (right === null) return null;
    const target = resolveAssignmentTarget(
      node.left,
      environment,
      resolveValue,
    );
    if (isRuntimeException(target)) return target;
    if (target !== null) writeAssignmentTarget(target, right, environment);
    return right;
  }

  if (node.operator === "->") {
    if (left === null) return null;
    const target = resolveAssignmentTarget(
      node.right,
      environment,
      resolveValue,
    );
    if (isRuntimeException(target)) return target;
    if (target !== null) writeAssignmentTarget(target, left, environment);
    return left;
  }

  if (node.operator === ";") {
    return operatorConfig.get(";")?.associativity === "right" ? left : right;
  }

  if (operator === "read") {
    if (!isStream(left) || !isValidCount(right) || io === undefined)
      return null;
    const result = io.read(left, right);
    if (result === null || result.length > right) return null;
    return result;
  }

  if (operator === "write") {
    if (
      !isStream(left) ||
      right === null ||
      !isWritableValue(right) ||
      io === undefined
    ) {
      return null;
    }
    const written = io.write(left, right);
    const requested = Array.isArray(right) ? right.length : 1;
    if (
      written === null ||
      !Number.isInteger(written) ||
      written < 0 ||
      written > requested
    ) {
      return null;
    }
    return written;
  }

  const userDefinition = userDefinitions.get(node.operator);
  return userDefinition === undefined
    ? evaluateValueOperator(operator, left, right)
    : evaluateUserDefinedOperator(
        userDefinition,
        left,
        right,
        operatorConfig,
        environment,
        io,
        userDefinitions,
        evaluationContext,
      );
}

function getExceptionalOperand(
  node: BinaryExpression | DynamicOperatorExpression,
  left: RuntimeValue | null,
  right: RuntimeValue | null,
  operatorConfig: ReadonlyMap<BinaryOperator, OperatorDefinition>,
): RuntimeException | null {
  const children =
    node.type === "BinaryExpression"
      ? getBinaryEvaluationChildren(node, operatorConfig)
      : getDynamicEvaluationChildren(node, operatorConfig);
  const first = children[0] === node.left ? left : right;
  const second = children[0] === node.left ? right : left;
  if (isRuntimeException(first)) return first;
  return isRuntimeException(second) ? second : null;
}

function collectRegisteredOperatorDefinitions(
  root: ExpressionNode,
  registeredStarts: ReadonlyMap<BinaryOperator, number>,
): RuntimeOperatorDefinitions {
  const definitions: RuntimeOperatorDefinitions = new Map();

  const visit = (node: ExpressionNode) => {
    if (node.type === "OperatorDefinitionExpression") {
      if (registeredStarts.get(node.target.symbol) === node.definitionStart) {
        definitions.set(node.target.symbol, node);
      }
      visit(node.precedence);
      visit(node.body);
      return;
    }
    if (node.type === "UnaryExpression") {
      visit(node.argument);
      return;
    }
    if (node.type === "BinaryExpression") {
      visit(node.left);
      visit(node.right);
      return;
    }
    if (node.type === "DynamicOperatorExpression") {
      visit(node.left);
      visit(node.right);
    }
  };

  visit(root);
  return definitions;
}

function evaluateUserDefinedOperator(
  definition: OperatorDefinitionExpression,
  left: RuntimeValue | null,
  right: RuntimeValue | null,
  operatorConfig: ReadonlyMap<BinaryOperator, OperatorDefinition>,
  environment: EvaluationEnvironment,
  io: EvaluationIO | undefined,
  userDefinitions: RuntimeOperatorDefinitions,
  inheritedEvaluationContext?: RuntimeEvaluationContext,
): RuntimeValue | null {
  if (left === null || right === null) return null;
  if (isRuntimeException(left)) return left;
  if (isRuntimeException(right)) return right;

  const evaluationContext = inheritedEvaluationContext ?? {
    allowRecursion: false,
    activeDefinitions: [],
    failure: null,
  };
  if (!evaluationContext.allowRecursion) {
    const recursionStart =
      evaluationContext.activeDefinitions.indexOf(definition);
    if (recursionStart !== -1) {
      const callPath = [
        ...evaluationContext.activeDefinitions.slice(recursionStart),
        definition,
      ]
        .map(({ target }) => target.symbol)
        .join(" → ");
      evaluationContext.failure = `ユーザー定義演算子の再帰呼び出しは禁止されています (${callPath})`;
      return null;
    }
    evaluationContext.activeDefinitions.push(definition);
  }

  const localEnvironment = new LocalEvaluationEnvironment(
    environment,
    definition.externalVariables,
  );
  const localUserDefinitions = new Map(userDefinitions);
  localEnvironment.set(definition.leftParameter, left);
  localEnvironment.set(definition.rightParameter, right);

  const locallyDefinedSymbols = new Set(
    scanOperatorDefinitions(definition.bodySource).map(({ symbol }) => symbol),
  );
  const inheritedOperatorConfig = [...operatorConfig.values()]
    .filter(({ symbol }) => !locallyDefinedSymbols.has(symbol))
    .map((operatorDefinition) => ({ ...operatorDefinition }));
  try {
    const session = createProgramExecutionSession(
      definition.bodySource,
      inheritedOperatorConfig,
      localEnvironment,
      io,
      {
        maxSteps: 100_000,
        maxReparses: 1_000,
        allowRecursion: evaluationContext.allowRecursion,
      },
      {
        inheritedRuntimeDefinitions: localUserDefinitions,
        evaluationContext,
      },
    );
    while (session.next() !== null) {
      // User-operator bodies are evaluated atomically by the enclosing session.
    }
    const result = session.getResult();
    return result.completed ? result.value : null;
  } finally {
    if (!evaluationContext.allowRecursion) {
      evaluationContext.activeDefinitions.pop();
    }
  }
}

type ResolvedAssignmentTarget = {
  name: string;
  indexes: number[];
  current: RuntimeValue | null;
};

type ResolvedAssignmentTargetResult =
  | ResolvedAssignmentTarget
  | RuntimeException
  | null;

function resolveAssignmentTarget(
  node: ExpressionNode,
  environment: EvaluationEnvironment,
  resolveValue: (node: ExpressionNode) => RuntimeValue | null,
): ResolvedAssignmentTargetResult {
  const indexes: number[] = [];

  const findRoot = (
    candidate: ExpressionNode,
  ): string | RuntimeException | null => {
    if (candidate.type === "Identifier") return candidate.name;
    if (candidate.type !== "BinaryExpression" || candidate.operator !== "@") {
      return null;
    }
    const name = findRoot(candidate.left);
    if (isRuntimeException(name)) return name;
    const index = resolveValue(candidate.right);
    if (isRuntimeException(index)) return index;
    if (name === null || !isValidArrayIndex(index)) return null;
    indexes.push(index);
    return name;
  };

  const name = findRoot(node);
  if (name === null || isRuntimeException(name)) return name;
  let current = environment.get(name) ?? null;
  for (const index of indexes) {
    if (!Array.isArray(current) || !isValidArrayIndex(index, current.length)) {
      return null;
    }
    current = current[index]!;
  }
  return { name, indexes, current };
}

function writeAssignmentTarget(
  target: ResolvedAssignmentTarget,
  value: RuntimeValue,
  environment: EvaluationEnvironment,
): boolean {
  if (target.indexes.length === 0) {
    environment.set(target.name, value);
    return true;
  }
  const root = environment.get(target.name);
  if (!Array.isArray(root)) return false;
  const updated = replaceArrayElement(root, target.indexes, 0, value);
  if (updated === null) return false;
  environment.set(target.name, updated);
  return true;
}

function replaceArrayElement(
  array: RuntimeValue[],
  indexes: number[],
  depth: number,
  value: RuntimeValue,
): RuntimeValue[] | null {
  const index = indexes[depth];
  if (index === undefined || !isValidArrayIndex(index, array.length)) {
    return null;
  }
  const result = [...array];
  if (depth === indexes.length - 1) {
    result[index] = value;
    return result;
  }
  const child = array[index];
  if (!Array.isArray(child)) return null;
  const updatedChild = replaceArrayElement(child, indexes, depth + 1, value);
  if (updatedChild === null) return null;
  result[index] = updatedChild;
  return result;
}

function isValidArrayIndex(
  value: RuntimeValue | null,
  length = Number.POSITIVE_INFINITY,
): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value < length
  );
}

function evaluateValueOperator(
  operator: BinaryOperator,
  left: RuntimeValue | null,
  right: RuntimeValue | null,
): RuntimeValue | null {
  if (isRuntimeException(left)) return left;
  if (isRuntimeException(right)) return right;
  if (isUnitValue(left) || isUnitValue(right)) return null;

  if (operator === "@") {
    if (!Array.isArray(left) || !isValidArrayIndex(right, left.length)) {
      return null;
    }
    return left[right]!;
  }

  if (operator === ",") {
    if (left === null || right === null) return null;
    const leftItems = Array.isArray(left) ? left : [left];
    const rightItems = Array.isArray(right) ? right : [right];
    if (leftItems.length + rightItems.length > RUNTIME_MAX_ARRAY_LENGTH)
      return null;
    return [...leftItems, ...rightItems];
  }

  if (operator === "#") {
    if (left === null || typeof right !== "number") return null;
    if (
      !Number.isInteger(right) ||
      right < 0 ||
      right > RUNTIME_MAX_ARRAY_LENGTH
    ) {
      return null;
    }
    const repeatedUnit = Array.isArray(left) ? left : [left];
    if (repeatedUnit.length * right > RUNTIME_MAX_ARRAY_LENGTH) return null;

    const result: RuntimeValue[] = [];
    for (let repetition = 0; repetition < right; repetition += 1) {
      result.push(...repeatedUnit);
    }
    return result;
  }

  if (typeof left !== "number" || typeof right !== "number") return null;

  switch (operator) {
    case "+":
      return left + right;
    case "-":
      return left - right;
    case "*":
      return left * right;
    case "/":
      return left / right;
    case "<<":
      return left << (right & 31);
    case ">>":
      return left >> (right & 31);
    case ">>>":
      return left >>> (right & 31);
    case "rol":
      return rotateLeft32(left, right);
    case "ror":
      return rotateRight32(left, right);
    case "&":
      return left & right;
    case "^":
      return left ^ right;
    case "|":
      return left | right;
    default:
      return null;
  }
}

type CompoundAssignment = {
  direction: "left" | "right";
  operator: (typeof COMPOUND_ASSIGNMENT_BASES)[number];
};

function getCatchAssignmentTarget(
  operator: BinaryOperator,
): "left" | "right" | null {
  if (operator === "!?<-") return "left";
  if (operator === "->!?") return "right";
  return null;
}

function getCompoundAssignment(
  operator: BinaryOperator,
): CompoundAssignment | null {
  const leftOperator = operator.endsWith("<-") ? operator.slice(0, -2) : null;
  if (
    leftOperator !== null &&
    COMPOUND_ASSIGNMENT_BASES.includes(
      leftOperator as (typeof COMPOUND_ASSIGNMENT_BASES)[number],
    )
  ) {
    return {
      direction: "left",
      operator: leftOperator as CompoundAssignment["operator"],
    };
  }

  const rightOperator = operator.startsWith("->") ? operator.slice(2) : null;
  if (
    rightOperator !== null &&
    COMPOUND_ASSIGNMENT_BASES.includes(
      rightOperator as (typeof COMPOUND_ASSIGNMENT_BASES)[number],
    )
  ) {
    return {
      direction: "right",
      operator: rightOperator as CompoundAssignment["operator"],
    };
  }

  return null;
}

function canonicalOperator(operator: BinaryOperator): BinaryOperator {
  if (operator === "?") return "read";
  if (operator === "!") return "write";
  if (operator === "^!") return "throw";
  if (operator === "!?") return "catch";
  return operator;
}

function isStream(value: RuntimeValue | null): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0;
}

function isValidCount(value: RuntimeValue | null): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value <= RUNTIME_MAX_ARRAY_LENGTH
  );
}

function isWritableValue(value: RuntimeValue): boolean {
  if (typeof value === "number") return true;
  return Array.isArray(value) && value.every(isWritableValue);
}

function rotateLeft32(value: number, distance: number): number {
  const shift = distance & 31;
  return (value << shift) | (value >>> ((32 - shift) & 31));
}

function rotateRight32(value: number, distance: number): number {
  const shift = distance & 31;
  return (value >>> shift) | (value << ((32 - shift) & 31));
}

export function validateOperatorSymbol(symbol: string): string | null {
  if (symbol.length === 0) return "演算子を入力してください";
  if (/\s/.test(symbol)) return "演算子に空白は使用できません";
  if (/[()[\]{}]/.test(symbol)) {
    return "演算子に丸括弧、角括弧または波括弧は使用できません";
  }
  if (/^\d/.test(symbol)) {
    return "演算子を数字から始めることはできません";
  }
  return null;
}

function validateOperatorConfig(config: OperatorConfig): string | null {
  const symbols = new Set<string>();

  for (const definition of config) {
    const symbolError = validateOperatorSymbol(definition.symbol);
    if (symbolError !== null) return symbolError;
    if (symbols.has(definition.symbol)) {
      return `演算子「${definition.symbol}」が重複しています`;
    }
    if (!Number.isInteger(definition.precedence)) {
      return `演算子「${definition.symbol}」の優先度は整数で指定してください`;
    }
    symbols.add(definition.symbol);
  }

  return null;
}
