import { describe, expect, it } from "vitest";
import {
  DEFAULT_OPERATOR_CONFIG,
  createProgramExecutionSession,
  evaluateExpression,
  evaluateProgram,
  isRuntimeException,
  parseExpression,
  ParseError,
  UNIT_VALUE,
  validateOperatorSymbol,
  traceProgram,
  type Associativity,
  type EvaluationIO,
  type ExpressionNode,
  type OperatorConfig,
  type RuntimeValue,
} from "./parser";

describe("parseExpression", () => {
  it("ignores nested comments without changing source ranges", () => {
    const source = `1 (* outer comment
      (* inner comment with ] { + *)
    *) + 2`;
    const ast = parseExpression(source);

    expect(ast).toMatchObject({
      type: "BinaryExpression",
      operator: "+",
      start: 0,
      end: source.length,
      left: { type: "NumberLiteral", value: 1, start: 0, end: 1 },
      right: {
        type: "NumberLiteral",
        value: 2,
        start: source.lastIndexOf("2"),
        end: source.length,
      },
    });
    expect(evaluateExpression(ast)).toBe(3);
  });

  it("allows comments throughout a user-defined operator", () => {
    const source = `
      [a (* body *) + b]
      {a (* declaration *) x b}
      >(10 (* precedence *)) ;
      1 x 2
    `;
    const result = evaluateProgram(source);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(3);
    expect(result.reparses).toBe(1);
  });

  it("reports the opening position of an unterminated comment", () => {
    expect(() => parseExpression("1 (* never closed")).toThrowError(
      new ParseError("コメントに閉じる「*)」が必要です", 2),
    );
  });

  it("treats a comment-only source as an empty expression", () => {
    expect(() => parseExpression("(* nothing to evaluate *)")).toThrowError(
      new ParseError("式を入力してください", 0),
    );
  });

  it("multiplication binds more tightly than addition", () => {
    const ast = parseExpression("1 + 2 * 3");

    expect(ast).toMatchObject({
      type: "BinaryExpression",
      operator: "+",
      left: { type: "NumberLiteral", value: 1 },
      right: {
        type: "BinaryExpression",
        operator: "*",
        left: { value: 2 },
        right: { value: 3 },
      },
    });
    expect(evaluateExpression(ast)).toBe(7);
  });

  it("parentheses override precedence", () => {
    const ast = parseExpression("(1 + 2) * 3");

    expect(ast).toMatchObject({
      type: "BinaryExpression",
      operator: "*",
      left: { type: "BinaryExpression", operator: "+" },
      right: { value: 3 },
    });
    expect(evaluateExpression(ast)).toBe(9);
  });

  it("builds left-associative subtraction", () => {
    const ast = parseExpression("10 - 3 - 2");

    expect(ast).toMatchObject({
      operator: "-",
      left: { operator: "-", left: { value: 10 }, right: { value: 3 } },
      right: { value: 2 },
    });
    expect(evaluateExpression(ast)).toBe(5);
  });

  it("uses custom integer precedence", () => {
    const config = withRule("+", { precedence: 130 });
    const ast = parseExpression("1 + 2 * 3", config);

    expect(ast).toMatchObject({
      operator: "*",
      left: { operator: "+", left: { value: 1 }, right: { value: 2 } },
      right: { value: 3 },
    });
    expect(evaluateExpression(ast)).toBe(9);
  });

  it("builds right-associative subtraction", () => {
    const config = withRule("-", { associativity: "right" });
    const ast = parseExpression("10 - 3 - 2", config);

    expect(ast).toMatchObject({
      operator: "-",
      left: { value: 10 },
      right: { operator: "-", left: { value: 3 }, right: { value: 2 } },
    });
    expect(evaluateExpression(ast)).toBe(9);
  });

  it("supports right-associative division", () => {
    const config = withRule("/", { associativity: "right" });
    expect(evaluateExpression(parseExpression("16 / 4 / 2", config))).toBe(8);
  });

  it("gives a left-associative operator priority when associativity differs at the same precedence", () => {
    const config: OperatorConfig = [
      ...cloneConfig(DEFAULT_OPERATOR_CONFIG),
      { symbol: "L", precedence: 10, associativity: "left" },
      { symbol: "R", precedence: 10, associativity: "right" },
    ];

    expect(parseExpression("a L b R c", config)).toMatchObject({
      operator: "R",
      left: {
        operator: "L",
        left: { name: "a" },
        right: { name: "b" },
      },
      right: { name: "c" },
    });

    expect(parseExpression("a R b L c", config)).toMatchObject({
      operator: "R",
      left: { name: "a" },
      right: {
        operator: "L",
        left: { name: "b" },
        right: { name: "c" },
      },
    });
  });

  it("uses the standard operator precedence", () => {
    const ast = parseExpression("a <- b # c + d @ e ; f");

    expect(ast).toMatchObject({
      operator: ";",
      left: {
        operator: "<-",
        left: { name: "a" },
        right: {
          operator: "#",
          left: { name: "b" },
          right: {
            operator: "+",
            left: { name: "c" },
            right: {
              operator: "@",
              left: { name: "d" },
              right: { name: "e" },
            },
          },
        },
      },
      right: { name: "f" },
    });
  });

  it("constructs arrays with a left-associative comma above I/O", () => {
    const ast = parseExpression("1 ! 72, 101, 108");

    expect(ast).toMatchObject({
      operator: "!",
      left: { value: 1 },
      right: {
        operator: ",",
        left: {
          operator: ",",
          left: { value: 72 },
          right: { value: 101 },
        },
        right: { value: 108 },
      },
    });
    expect(evaluateExpression(parseExpression("72, 101, 108"))).toEqual([
      72, 101, 108,
    ]);
  });

  it("flattens comma operands and lets repetition bind within each item", () => {
    expect(evaluateExpression(parseExpression("1 # 2, 2 # 3"))).toEqual([
      1, 1, 2, 2, 2,
    ]);

    const environment = new Map<string, RuntimeValue>([
      ["left", [1, 2]],
      ["right", [3, 4]],
    ]);
    expect(
      evaluateExpression(
        parseExpression("left, right"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toEqual([1, 2, 3, 4]);
  });

  it("uses C-like precedence for the standard bit operators", () => {
    const ast = parseExpression("1 | 2 ^ 3 & 4 << 1 + 1");

    expect(ast).toMatchObject({
      operator: "|",
      left: { value: 1 },
      right: {
        operator: "^",
        left: { value: 2 },
        right: {
          operator: "&",
          left: { value: 3 },
          right: {
            operator: "<<",
            left: { value: 4 },
            right: { operator: "+", left: { value: 1 }, right: { value: 1 } },
          },
        },
      },
    });
    expect(evaluateExpression(ast)).toBe(3);
  });

  it("binds logical AND above logical OR and assignment below both", () => {
    expect(parseExpression("result <- 0 || 1 && 2")).toMatchObject({
      operator: "<-",
      left: { name: "result" },
      right: {
        operator: "||",
        left: { value: 0 },
        right: {
          operator: "&&",
          left: { value: 1 },
          right: { value: 2 },
        },
      },
    });
  });

  it("short-circuits logical operators and returns the selected operand", () => {
    const environment = new Map<string, RuntimeValue>();

    expect(
      evaluateExpression(
        parseExpression("0 && (value <- 1)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(0);
    expect(environment.has("value")).toBe(false);

    expect(
      evaluateExpression(
        parseExpression("5 && (value <- 2)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(2);
    expect(environment.get("value")).toBe(2);

    expect(
      evaluateExpression(
        parseExpression("7 || (value <- 3)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(7);
    expect(environment.get("value")).toBe(2);

    expect(
      evaluateExpression(
        parseExpression("0 || (value <- 4)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(4);
    expect(environment.get("value")).toBe(4);
  });

  it("omits short-circuited nodes and side effects from program steps", () => {
    const environment = new Map<string, RuntimeValue>();
    const output: RuntimeValue[] = [];
    const io: EvaluationIO = {
      read: () => [],
      write: (_stream, value) => {
        output.push(value);
        return Array.isArray(value) ? value.length : 1;
      },
    };
    const trace = traceProgram(
      "0 && (skipped <- 1) ; 1 || (1 ! 65)",
      DEFAULT_OPERATOR_CONFIG,
      environment,
      io,
    );

    expect(trace.completed).toBe(true);
    expect(trace.value).toBe(1);
    expect(environment.has("skipped")).toBe(false);
    expect(output).toEqual([]);
    expect(
      trace.steps.filter(({ detail }) => detail.includes("短絡評価")),
    ).toHaveLength(2);
    expect(
      trace.steps.some(
        ({ node }) =>
          node?.type === "BinaryExpression" &&
          (node.operator === "<-" || node.operator === "!"),
      ),
    ).toBe(false);
  });

  it("propagates short-circuit decisions through nested logical expressions", () => {
    const environment = new Map<string, RuntimeValue>();
    const trace = traceProgram(
      "0 && (skipped <- 1) || 5 && (kept <- 2)",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(trace.completed).toBe(true);
    expect(trace.value).toBe(2);
    expect(environment.has("skipped")).toBe(false);
    expect(environment.get("kept")).toBe(2);
  });

  it("parses throw above sequence and catch below it", () => {
    expect(parseExpression("invalid ^! 404 ; work !? recover")).toMatchObject({
      operator: "!?",
      left: {
        operator: ";",
        left: {
          operator: "^!",
          left: { name: "invalid" },
          right: { value: 404 },
        },
        right: { name: "work" },
      },
      right: { name: "recover" },
    });
  });

  it("returns unit for a false throw condition and an exception otherwise", () => {
    expect(evaluateExpression(parseExpression("0 ^! 404"))).toBe(UNIT_VALUE);

    const thrown = evaluateExpression(parseExpression("1 throw 404"));
    expect(isRuntimeException(thrown)).toBe(true);
    expect(thrown).toEqual({ type: "exception", value: 404 });
  });

  it("evaluates a catch fallback only for an exception", () => {
    const environment = new Map<string, RuntimeValue>();

    expect(
      evaluateExpression(
        parseExpression("7 !? (skipped <- 1)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(7);
    expect(environment.has("skipped")).toBe(false);

    expect(
      evaluateExpression(
        parseExpression("1 ^! 404 catch (recovered <- 2)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(2);
    expect(environment.get("recovered")).toBe(2);

    expect(
      evaluateExpression(parseExpression("(1 ^! 404) !? (1 ^! 500)")),
    ).toEqual({ type: "exception", value: 500 });
  });

  it("uses associativity to select the protected side of catch", () => {
    const config = withRule("catch", { associativity: "right" });

    expect(
      evaluateExpression(
        parseExpression("7 catch (1 throw 404)", config),
        config,
      ),
    ).toBe(7);
    expect(traceProgram("7 catch (1 throw 404)", config).value).toBe(7);
  });

  it("configures catch assignment toward its assignment target", () => {
    const definitions = new Map(
      DEFAULT_OPERATOR_CONFIG.map((definition) => [
        definition.symbol,
        definition,
      ]),
    );

    expect(definitions.get("!?<-")).toMatchObject({
      precedence: -20,
      associativity: "right",
    });
    expect(definitions.get("->!?")).toMatchObject({
      precedence: -20,
      associativity: "left",
    });
    expect(parseExpression("error !?<- (1 ^! 404)")).toMatchObject({
      operator: "!?<-",
      left: { name: "error" },
      right: { operator: "^!" },
    });
    expect(parseExpression("(1 ^! 404) ->!? error")).toMatchObject({
      operator: "->!?",
      left: { operator: "^!" },
      right: { name: "error" },
    });
  });

  it("unwraps caught exceptions into left and right assignment targets", () => {
    const leftEnvironment = new Map<string, RuntimeValue>();
    const left = traceProgram(
      "error !?<- (1 ^! 404)",
      DEFAULT_OPERATOR_CONFIG,
      leftEnvironment,
    );
    expect(left.value).toBe(404);
    expect(leftEnvironment.get("error")).toBe(404);

    const rightEnvironment = new Map<string, RuntimeValue>();
    const right = traceProgram(
      "(1 ^! 500) ->!? error",
      DEFAULT_OPERATOR_CONFIG,
      rightEnvironment,
    );
    expect(right.value).toBe(500);
    expect(rightEnvironment.get("error")).toBe(500);
  });

  it("passes through normal values without evaluating or changing the target", () => {
    const leftEnvironment = new Map<string, RuntimeValue>([["error", 9]]);
    const left = traceProgram(
      "items @ (touched <- 0) !?<- 7",
      DEFAULT_OPERATOR_CONFIG,
      leftEnvironment,
    );
    expect(left.value).toBe(7);
    expect(leftEnvironment.get("error")).toBe(9);
    expect(leftEnvironment.has("touched")).toBe(false);

    const rightEnvironment = new Map<string, RuntimeValue>();
    const right = traceProgram(
      "8 ->!? items @ (touched <- 0)",
      DEFAULT_OPERATOR_CONFIG,
      rightEnvironment,
    );
    expect(right.value).toBe(8);
    expect(rightEnvironment.has("touched")).toBe(false);
  });

  it("assigns an unwrapped exception into an array element", () => {
    const environment = new Map<string, RuntimeValue>([["items", [0, 0]]]);
    const result = evaluateExpression(
      parseExpression("items @ 1 !?<- (1 ^! 404)"),
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result).toBe(404);
    expect(environment.get("items")).toEqual([0, 404]);
  });

  it("propagates exceptions through operators without evaluating later work", () => {
    const environment = new Map<string, RuntimeValue>();
    const trace = traceProgram(
      "(1 ^! 404) + (skipped <- 1) !? (recovered <- 7)",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(trace.completed).toBe(true);
    expect(trace.value).toBe(7);
    expect(environment.has("skipped")).toBe(false);
    expect(environment.get("recovered")).toBe(7);
    expect(
      trace.steps.some(
        ({ node }) =>
          node?.type === "BinaryExpression" &&
          node.operator === "<-" &&
          node.left.type === "Identifier" &&
          node.left.name === "skipped",
      ),
    ).toBe(false);
    expect(
      trace.steps.filter(({ detail }) => detail.includes("短絡評価")).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it("propagates exceptions through assignment and sequence", () => {
    const environment = new Map<string, RuntimeValue>();
    const result = evaluateExpression(
      parseExpression("(result <- (1 ^! 404)) ; (later <- 1)"),
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result).toEqual({ type: "exception", value: 404 });
    expect(environment.has("result")).toBe(false);
    expect(environment.has("later")).toBe(false);
  });

  it("prevents exception-short-circuited dynamic control from rebuilding", () => {
    const environment = new Map<string, RuntimeValue>();
    const result = traceProgram(
      "(1 ^! 404) {x} 20 x (skipped <- 1)",
      withOperator("x", 10),
      environment,
    );

    expect(result.completed).toBe(true);
    expect(result.value).toEqual({ type: "exception", value: 404 });
    expect(result.reparses).toBe(0);
    expect(environment.has("skipped")).toBe(false);
  });

  it("does not evaluate a throw payload when its condition is zero", () => {
    const environment = new Map<string, RuntimeValue>();
    const trace = traceProgram(
      "0 ^! (skipped <- 1)",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(trace.completed).toBe(true);
    expect(trace.value).toEqual(UNIT_VALUE);
    expect(environment.has("skipped")).toBe(false);
  });

  it("chains left and right assignment in their natural directions", () => {
    expect(parseExpression("a <- b <- 3")).toMatchObject({
      operator: "<-",
      left: { name: "a" },
      right: {
        operator: "<-",
        left: { name: "b" },
        right: { value: 3 },
      },
    });
    expect(parseExpression("3 -> a -> b")).toMatchObject({
      operator: "->",
      left: {
        operator: "->",
        left: { value: 3 },
        right: { name: "a" },
      },
      right: { name: "b" },
    });
  });

  it("provides compound assignment for every standard value operator", () => {
    const definitions = new Map(
      DEFAULT_OPERATOR_CONFIG.map((definition) => [
        definition.symbol,
        definition,
      ]),
    );
    const leftward = [
      "+<-",
      "-<-",
      "*<-",
      "/<-",
      "#<-",
      "<<<-",
      ">><-",
      ">>><-",
      "rol<-",
      "ror<-",
      "&<-",
      "|<-",
      "^<-",
    ];
    const rightward = [
      "->+",
      "->-",
      "->*",
      "->/",
      "->#",
      "-><<",
      "->>>",
      "->>>>",
      "->rol",
      "->ror",
      "->&",
      "->|",
      "->^",
    ];

    for (const symbol of leftward) {
      expect(definitions.get(symbol)).toMatchObject({
        precedence: 0,
        associativity: "right",
      });
    }
    for (const symbol of rightward) {
      expect(definitions.get(symbol)).toMatchObject({
        precedence: 0,
        associativity: "left",
      });
    }
  });

  it("keeps every distinct standard precedence level 10 apart", () => {
    const levels = [
      ...new Set(DEFAULT_OPERATOR_CONFIG.map(({ precedence }) => precedence)),
    ].sort((left, right) => right - left);

    expect(levels.every((precedence) => precedence % 10 === 0)).toBe(true);
    for (let index = 1; index < levels.length; index += 1) {
      expect(levels[index - 1]! - levels[index]!).toBeGreaterThanOrEqual(10);
    }
  });

  it("chains compound assignments toward their assignment targets", () => {
    expect(parseExpression("a +<- b +<- 2")).toMatchObject({
      operator: "+<-",
      left: { name: "a" },
      right: {
        operator: "+<-",
        left: { name: "b" },
        right: { value: 2 },
      },
    });
    expect(parseExpression("7 ->& a ->& b")).toMatchObject({
      operator: "->&",
      left: {
        operator: "->&",
        left: { value: 7 },
        right: { name: "a" },
      },
      right: { name: "b" },
    });
  });

  it("evaluates compound assignment and returns the updated value", () => {
    const environment = new Map<string, RuntimeValue>([
      ["a", 10],
      ["bits", -1],
      ["mask", 3],
      ["rotated", 1],
      ["items", [1, 2]],
    ]);

    expect(
      evaluateExpression(
        parseExpression("a +<- 5"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(15);
    expect(environment.get("a")).toBe(15);

    expect(
      evaluateExpression(
        parseExpression("6 ->& mask"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(2);
    expect(environment.get("mask")).toBe(2);

    expect(
      evaluateExpression(
        parseExpression("bits >>><- 1"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(2147483647);
    expect(environment.get("bits")).toBe(2147483647);

    expect(
      evaluateExpression(
        parseExpression("rotated ror<- 1"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(-2147483648);
    expect(environment.get("rotated")).toBe(-2147483648);

    expect(
      evaluateExpression(
        parseExpression("items #<- 2"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toEqual([1, 2, 1, 2]);
    expect(environment.get("items")).toEqual([1, 2, 1, 2]);
  });

  it("returns compound results even when the target is not assignable", () => {
    expect(evaluateExpression(parseExpression("1 <- 2"))).toBe(2);
    expect(evaluateExpression(parseExpression("1 +<- 2"))).toBe(3);
    expect(evaluateExpression(parseExpression("1 ->+ 2"))).toBe(3);
  });

  it("tokenizes overlapping shift compound operators by longest match", () => {
    expect(parseExpression("value <<<- 1")).toMatchObject({ operator: "<<<-" });
    expect(parseExpression("value >>><- 1")).toMatchObject({
      operator: ">>><-",
    });
    expect(parseExpression("1 ->>> value")).toMatchObject({ operator: "->>>" });
    expect(parseExpression("1 ->>>> value")).toMatchObject({
      operator: "->>>>",
    });
    expect(parseExpression("value rol<- 1")).toMatchObject({
      operator: "rol<-",
    });
  });

  it("evaluates assignment and sequencing semantics", () => {
    const leftEnvironment = new Map<string, RuntimeValue>();
    expect(
      evaluateExpression(
        parseExpression("a <- 3 ; a + 1"),
        DEFAULT_OPERATOR_CONFIG,
        leftEnvironment,
      ),
    ).toBe(4);
    expect(leftEnvironment.get("a")).toBe(3);

    const rightEnvironment = new Map<string, RuntimeValue>();
    expect(
      evaluateExpression(
        parseExpression("3 -> result ; result * 2"),
        DEFAULT_OPERATOR_CONFIG,
        rightEnvironment,
      ),
    ).toBe(6);
    expect(rightEnvironment.get("result")).toBe(3);
  });

  it("records AST, variables, and operator changes for every execution step", () => {
    const environment = new Map<string, RuntimeValue>([["a", 0]]);
    const trace = traceProgram(
      "a {x} -20 ; skipped <- 1 x reached <- 2",
      withOperator("x", -10),
      environment,
    );

    expect(trace.completed).toBe(true);
    expect(trace.steps[0]).toMatchObject({
      event: "initial",
      environment: [["a", 0]],
    });
    expect(trace.steps.some(({ event }) => event === "rebuild")).toBe(true);
    expect(
      trace.steps
        .find(({ event }) => event === "rebuild")
        ?.operatorConfig.find(({ symbol }) => symbol === "x"),
    ).toMatchObject({ precedence: -20, associativity: "left" });
    expect(environment.has("skipped")).toBe(false);
    expect(environment.get("reached")).toBe(2);
    expect(trace.steps.at(-1)).toMatchObject({
      event: "complete",
      environment: [
        ["a", 0],
        ["reached", 2],
      ],
    });
  });

  it("changes the sequence return value with associativity", () => {
    const rightAssociative = withRule(";", { associativity: "right" });
    expect(
      evaluateExpression(
        parseExpression("1 ; 2", rightAssociative),
        rightAssociative,
      ),
    ).toBe(1);
  });

  it("evaluates array indexing", () => {
    const environment = new Map<string, RuntimeValue>([["items", [10, 20]]]);
    expect(
      evaluateExpression(
        parseExpression("items @ 1"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(20);
  });

  it("assigns array elements without mutating the previous array value", () => {
    const original = [10, 20];
    const environment = new Map<string, RuntimeValue>([["items", original]]);

    expect(
      evaluateExpression(
        parseExpression("items @ 1 <- 7"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(7);
    expect(environment.get("items")).toEqual([10, 7]);
    expect(original).toEqual([10, 20]);

    expect(
      evaluateExpression(
        parseExpression("5 -> items @ 0"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(5);
    expect(environment.get("items")).toEqual([5, 7]);
  });

  it("assigns nested array elements and supports compound assignment", () => {
    const environment = new Map<string, RuntimeValue>([
      [
        "matrix",
        [
          [1, 2],
          [3, 4],
        ],
      ],
      ["row", 1],
    ]);

    expect(
      evaluateExpression(
        parseExpression("matrix @ row @ 0 +<- 6"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(9);
    expect(environment.get("matrix")).toEqual([
      [1, 2],
      [9, 4],
    ]);

    expect(
      evaluateExpression(
        parseExpression("2 ->* matrix @ 0 @ 1"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(4);
    expect(environment.get("matrix")).toEqual([
      [1, 4],
      [9, 4],
    ]);
  });

  it("returns the assigned value for invalid array assignment targets", () => {
    const environment = new Map<string, RuntimeValue>([["items", [1, 2]]]);

    expect(
      evaluateExpression(
        parseExpression("items @ 2 <- 7"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(7);
    expect(
      evaluateExpression(
        parseExpression("items @ -1 <- 7"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toBe(7);
    expect(environment.get("items")).toEqual([1, 2]);
  });

  it("records array element assignment in program execution snapshots", () => {
    const environment = new Map<string, RuntimeValue>();
    const result = traceProgram(
      "items <- 0 # 3 ; items @ 1 <- 8 ; items @ 1",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(8);
    expect(environment.get("items")).toEqual([0, 8, 0]);
    expect(result.steps.at(-1)?.environment).toEqual([["items", [0, 8, 0]]]);
  });

  it("repeats values and array chunks with the standard hash operator", () => {
    expect(evaluateExpression(parseExpression("0 # 4"))).toEqual([0, 0, 0, 0]);

    const environment = new Map<string, RuntimeValue>([["items", [1, 2]]]);
    expect(
      evaluateExpression(
        parseExpression("items # 2"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toEqual([1, 2, 1, 2]);
    expect(evaluateExpression(parseExpression("(0 # 3) @ 1"))).toBe(0);
  });

  it("validates repetition counts and permits values beyond the old cap", () => {
    expect(evaluateExpression(parseExpression("0 # -1"))).toBeNull();
    expect(evaluateExpression(parseExpression("0 # 2.5"))).toBeNull();
    expect(evaluateExpression(parseExpression("0 # 10001"))).toHaveLength(
      10001,
    );
  });

  it("keeps documented arithmetic and index edge cases stable", () => {
    expect(evaluateExpression(parseExpression("1 / 0"))).toBe(
      Number.POSITIVE_INFINITY,
    );
    expect(evaluateExpression(parseExpression("-1 / 0"))).toBe(
      Number.NEGATIVE_INFINITY,
    );
    expect(evaluateExpression(parseExpression("0 / 0"))).toBeNaN();
    expect(evaluateExpression(parseExpression("(1, 2) + 3"))).toBeNull();
    expect(evaluateExpression(parseExpression("(10, 20) @ 1.5"))).toBeNull();
    expect(evaluateExpression(parseExpression("(10, 20) @ 2"))).toBeNull();
  });

  it("treats empty arrays as truthy during short-circuit evaluation", () => {
    const environment = new Map<string, RuntimeValue>();
    expect(
      evaluateExpression(
        parseExpression("(0 # 0) || (changed <- 1)"),
        DEFAULT_OPERATOR_CONFIG,
        environment,
      ),
    ).toEqual([]);
    expect(environment.has("changed")).toBe(false);
  });

  it("evaluates 32-bit shifts, rotations, and bitwise operators", () => {
    expect(evaluateExpression(parseExpression("5 << 2"))).toBe(20);
    expect(evaluateExpression(parseExpression("-8 >> 2"))).toBe(-2);
    expect(evaluateExpression(parseExpression("-1 >>> 1"))).toBe(2147483647);
    expect(evaluateExpression(parseExpression("-2147483648 rol 1"))).toBe(1);
    expect(evaluateExpression(parseExpression("1 ror 1"))).toBe(-2147483648);
    expect(evaluateExpression(parseExpression("12 & 10"))).toBe(8);
    expect(evaluateExpression(parseExpression("12 | 3"))).toBe(15);
    expect(evaluateExpression(parseExpression("12 ^ 10"))).toBe(6);
  });

  it("does not define the removed triple-left operator", () => {
    expect(DEFAULT_OPERATOR_CONFIG.some(({ symbol }) => symbol === "<<<")).toBe(
      false,
    );
    expect(() => parseExpression("1 <<< 2")).toThrow(ParseError);
  });

  it("supports read and write names and their symbolic aliases", () => {
    const calls: string[] = [];
    const io: EvaluationIO = {
      read(stream, count) {
        calls.push(`read:${stream}:${count}`);
        return [65, 66].slice(0, count);
      },
      write(stream, value) {
        const count = Array.isArray(value) ? value.length : 1;
        calls.push(`write:${stream}:${count}`);
        return count;
      },
    };

    expect(
      evaluateExpression(
        parseExpression("0 read 2"),
        DEFAULT_OPERATOR_CONFIG,
        new Map(),
        io,
      ),
    ).toEqual([65, 66]);
    expect(
      evaluateExpression(
        parseExpression("0 ? 1"),
        DEFAULT_OPERATOR_CONFIG,
        new Map(),
        io,
      ),
    ).toEqual([65]);
    expect(
      evaluateExpression(
        parseExpression("1 write (0 # 3)"),
        DEFAULT_OPERATOR_CONFIG,
        new Map(),
        io,
      ),
    ).toBe(3);
    expect(
      evaluateExpression(
        parseExpression("1 ! 42"),
        DEFAULT_OPERATOR_CONFIG,
        new Map(),
        io,
      ),
    ).toBe(1);
    expect(calls).toEqual(["read:0:2", "read:0:1", "write:1:3", "write:1:1"]);
  });

  it("leaves I/O expressions unevaluated without an I/O adapter", () => {
    expect(evaluateExpression(parseExpression("0 ? 1"))).toBeNull();
    expect(evaluateExpression(parseExpression("1 ! 42"))).toBeNull();
  });

  it("parses a custom symbolic operator", () => {
    const config = withOperator("%", 105);
    const ast = parseExpression("1 + 2 % 3 * 4", config);

    expect(ast).toMatchObject({
      operator: "+",
      left: { value: 1 },
      right: {
        operator: "%",
        left: { value: 2 },
        right: { operator: "*", left: { value: 3 }, right: { value: 4 } },
      },
    });
    expect(evaluateExpression(ast)).toBeNull();
  });

  it("parses a multi-character operator", () => {
    const config = withOperator("%%", 30, "right");
    const ast = parseExpression("1 %% 2 %% 3", config);

    expect(ast).toMatchObject({
      operator: "%%",
      left: { value: 1 },
      right: {
        operator: "%%",
        left: { value: 2 },
        right: { value: 3 },
      },
    });
  });

  it("uses the longest configured operator first", () => {
    const config: OperatorConfig = [
      ...cloneConfig(DEFAULT_OPERATOR_CONFIG),
      { symbol: "<", precedence: 5, associativity: "left" },
      { symbol: "<=>", precedence: 6, associativity: "left" },
    ];
    const ast = parseExpression("1 <=> 2 < 3", config);

    expect(ast).toMatchObject({
      operator: "<",
      left: { operator: "<=>", left: { value: 1 }, right: { value: 2 } },
      right: { value: 3 },
    });
  });

  it("parses a user-defined operator expression and its body", () => {
    const ast = parseExpression("[a + b * 2]{a x b}>(20) ; 3 x 4");
    const definition = findNode(
      ast,
      (node) => node.type === "OperatorDefinitionExpression",
    );

    expect(definition).toMatchObject({
      type: "OperatorDefinitionExpression",
      start: 0,
      end: 23,
      leftParameter: "a",
      target: { symbol: "x", start: 14, end: 15 },
      rightParameter: "b",
      externalVariables: [],
      precedence: { value: 20, start: 20, end: 22 },
      body: {
        operator: "+",
        left: { name: "a", start: 1, end: 2 },
        right: {
          operator: "*",
          left: { name: "b", start: 5, end: 6 },
          right: { value: 2 },
        },
      },
      associativity: "left",
    });
  });

  it("registers a left-associative user operator and rebuilds the whole AST", () => {
    const result = evaluateProgram("[a + b * 2]{a x b}>(20) ; 3 x 4");

    expect(result.completed).toBe(true);
    expect(result.value).toBe(11);
    expect(result.reparses).toBe(1);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "x"),
    ).toMatchObject({ precedence: 20, associativity: "left" });
    expect(result.ast).toMatchObject({
      operator: ";",
      right: { operator: "x" },
    });
  });

  it("rejects direct recursion in user-defined operators by default", () => {
    const trace = traceProgram(
      "[(a && ((a - 1) fact (a * b))) || b]{a fact b}>(30) ; 5 fact 1",
    );

    expect(trace.completed).toBe(false);
    expect(trace.steps.at(-1)).toMatchObject({
      event: "halt",
      detail:
        "ユーザー定義演算子の再帰呼び出しは禁止されています (fact → fact)",
    });
  });

  it("rejects mutual recursion in user-defined operators by default", () => {
    const trace = traceProgram(
      "[a y b]{a x b}>(30) ; [a x b]{a y b}>(30) ; 1 x 2",
    );

    expect(trace.completed).toBe(false);
    expect(trace.steps.at(-1)).toMatchObject({
      event: "halt",
      detail: "ユーザー定義演算子の再帰呼び出しは禁止されています (x → y → x)",
    });
  });

  it("allows recursion only when explicitly enabled", () => {
    const result = evaluateProgram(
      "[(a && ((a - 1) fact (a * b))) || b]{a fact b}>(30) ; 5 fact 1",
      DEFAULT_OPERATOR_CONFIG,
      new Map(),
      undefined,
      { allowRecursion: true },
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(120);
  });

  it("supports right-associative user operators", () => {
    const result = evaluateProgram("[a - b]<{a x b}(20) ; 10 x 3 x 1");

    expect(result.completed).toBe(true);
    expect(result.value).toBe(8);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "x"),
    ).toMatchObject({ precedence: 20, associativity: "right" });
    expect(result.ast).toMatchObject({
      operator: ";",
      right: {
        operator: "x",
        left: { value: 10 },
        right: {
          operator: "x",
          left: { value: 3 },
          right: { value: 1 },
        },
      },
    });
  });

  it("uses temporary precedence zero and the declared associativity before execution", () => {
    const session = createProgramExecutionSession(
      "[a - b]<{a x b}(20) ; 10 x 3 x 1",
    );

    expect(
      session.initialStep.operatorConfig.find(({ symbol }) => symbol === "x"),
    ).toMatchObject({ precedence: 0, associativity: "right" });
    expect(session.initialStep.ast).toMatchObject({
      operator: ";",
      right: {
        operator: "x",
        right: { operator: "x" },
      },
    });
  });

  it("evaluates precedence expressions and returns unit from definitions", () => {
    const trace = traceProgram("[a + b]{a x b}>(10 + 10) ; 3 x 4");
    const definitionStep = trace.steps.find(
      ({ node, event }) =>
        event === "evaluate" && node?.type === "OperatorDefinitionExpression",
    );

    expect(trace.value).toBe(7);
    expect(definitionStep?.value).toEqual(UNIT_VALUE);
    expect(
      trace.operatorConfig.find(({ symbol }) => symbol === "x")?.precedence,
    ).toBe(20);
  });

  it("reads explicitly declared external variables without leaking parameters", () => {
    const environment = new Map<string, RuntimeValue>([["outside", 5]]);
    const result = evaluateProgram(
      "[left + right + outside]{left x right [outside]}>(20) ; 3 x 4",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBe(12);
    expect(environment).toEqual(new Map([["outside", 5]]));
    expect(environment.has("left")).toBe(false);
    expect(environment.has("right")).toBe(false);
  });

  it("keeps undeclared variables local to each operator call", () => {
    const environment = new Map<string, RuntimeValue>([["temp", 99]]);
    const result = evaluateProgram(
      "[temp <- a + b ; temp]{a x b}>(20) ; 3 x 4",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBe(7);
    expect(environment.get("temp")).toBe(99);
  });

  it("does not implicitly read an undeclared external variable from an operator body", () => {
    const environment = new Map<string, RuntimeValue>([["outside", 5]]);
    const result = evaluateProgram(
      "[outside]{a x b}>(20) ; 3 x 4",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBeNull();
    expect(environment.get("outside")).toBe(5);
  });

  it("creates a missing declared external variable through direct assignment", () => {
    const environment = new Map<string, RuntimeValue>();
    const result = evaluateProgram(
      "[created <- a ; b]{a x b [created]}>(20) ; 3 x 4",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBe(4);
    expect(environment.get("created")).toBe(3);
  });

  it("writes declared external variables and their array elements", () => {
    const environment = new Map<string, RuntimeValue>([
      ["calls", 0],
      ["items", [0, 0]],
    ]);
    const result = evaluateProgram(
      "[calls +<- 1 ; items @ a <- b ; calls]{a x b [calls items]}>(20) ; 1 x 9",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBe(1);
    expect(environment.get("calls")).toBe(1);
    expect(environment.get("items")).toEqual([0, 9]);
  });

  it("shares the root environment through nested user operators", () => {
    const environment = new Map<string, RuntimeValue>([["calls", 0]]);
    const result = evaluateProgram(
      "[calls +<- a ; b]{a addCall b [calls]}>(30) ; [a addCall b]{a x b}>(20) ; 2 x 7",
      DEFAULT_OPERATOR_CONFIG,
      environment,
    );

    expect(result.value).toBe(7);
    expect(environment.get("calls")).toBe(2);
  });

  it("lets one user-defined operator call an earlier definition", () => {
    const result = evaluateProgram(`
[a + b]{a y b}>(20) ;
[a y b * 2]{a x b}>(30) ;
3 x 4
`);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(11);
    expect(result.reparses).toBe(2);
  });

  it("uses an operator defined inside another operator body", () => {
    const result = evaluateProgram(
      "[[c + d]{c y d}>(0) ; a y b]{a x b}>(20) ; 1 x 2",
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(3);
  });

  it("does not leak a nested operator definition outside its call scope", () => {
    const result = evaluateProgram(
      "[[c + d]{c y d}>(0) ; a y b]{a x b}>(20) ; 1 x 2 ; 3 y 4",
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBeNull();
  });

  it("passes local operator definitions into deeper user-operator calls", () => {
    const result = evaluateProgram(
      "[a y b]{a z b}>(30) ; [[c + d]{c y d}>(0) ; a z b]{a x b}>(20) ; 1 x 2",
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(3);
  });

  it("rebuilds an operator body for a nested definition's actual precedence", () => {
    const result = evaluateProgram(
      "[[c * 10 + d]{c y d}>(110) ; a + b y 2]{a x b}>(30) ; 1 x 2",
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(23);
  });

  it("keeps precedence changes inside a user-operator call", () => {
    const result = evaluateProgram(`
[a * 10 + b]{a y b}>(20) ;
[0 {y} 110 ; a + b y 2]{a x b}>(30) ;
inside <- 1 x 2 ;
outside <- 1 + 2 y 2 ;
inside * 100 + outside
`);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(2332);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "y")?.precedence,
    ).toBe(20);
  });

  it("inherits an outer precedence change inside a user-operator call", () => {
    const result = evaluateProgram(`
[a * 10 + b]{a y b}>(20) ;
[a + b y 2]{a x b}>(30) ;
0 {y} 110 ;
1 x 2
`);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(23);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "y")?.precedence,
    ).toBe(110);
  });

  it("keeps associativity changes inside a user-operator call", () => {
    const result = evaluateProgram(`
[a - b]{a y b}>(20) ;
[0 <{y} 0 ; a y b y 1]{a x b}>(30) ;
inside <- 10 x 3 ;
outside <- 10 y 3 y 1 ;
inside * 100 + outside
`);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(806);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "y")?.associativity,
    ).toBe("left");
  });

  it("inherits an outer associativity change inside a user-operator call", () => {
    const result = evaluateProgram(`
[a - b]{a y b}>(20) ;
[a y b y 1]{a x b}>(30) ;
0 <{y} 0 ;
10 x 3
`);

    expect(result.completed).toBe(true);
    expect(result.value).toBe(8);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "y")?.associativity,
    ).toBe("right");
  });

  it("propagates exceptions from a user-defined operator body", () => {
    const result = evaluateProgram("[a ^! b]{a x b}>(20) ; 1 x 404 !? 7");

    expect(result.completed).toBe(true);
    expect(result.value).toBe(7);
  });

  it("rejects malformed and duplicate operator definitions", () => {
    expect(() => parseExpression("[a]{a x a}>(20)")).toThrow(
      "左右の仮引数には異なる名前が必要です",
    );
    expect(() => parseExpression("[a]{a x b}>(20) ; [c]{c x d}>(30)")).toThrow(
      "演算子「x」は複数回定義されています",
    );
    expect(() => parseExpression("[a + b]{a + b}>(20)")).toThrow(
      "演算子「+」はすでに定義されています",
    );
    expect(() => parseExpression("[a]{a x b item}>(20)")).toThrow(
      "外部変数は「[name ...]」の形式で指定してください",
    );
    expect(() => parseExpression("[a]{a x b [item, other]}>(20)")).toThrow(
      "外部変数名を空白区切りのidentifierで指定してください",
    );
    expect(() => parseExpression("[a]{a x b [item item]}>(20)")).toThrow(
      "外部変数名が重複しています",
    );
    expect(() => parseExpression("[a]{a x b [a]}>(20)")).toThrow(
      "仮引数と外部変数には異なる名前が必要です",
    );
  });

  it("does not register a definition whose precedence is not an integer", () => {
    const result = traceProgram("[a + b]{a x b}>(1.5) ; 3 x 4");

    expect(result.completed).toBe(true);
    expect(result.value).toBeNull();
    expect(result.reparses).toBe(0);
    expect(
      result.steps.some(({ detail }) =>
        detail.includes("優先度は整数である必要があります"),
      ),
    ).toBe(true);
  });

  it("parses precedence and associativity control as ternary expressions", () => {
    const config = withOperator("x", -10);

    expect(parseExpression("a { x } -20", config)).toMatchObject({
      type: "DynamicOperatorExpression",
      action: "precedence",
      left: { name: "a" },
      target: { type: "OperatorReference", symbol: "x" },
      right: { type: "UnaryExpression", operator: "-" },
    });
    expect(parseExpression("a {x}> b", config)).toMatchObject({
      type: "DynamicOperatorExpression",
      action: "left",
      target: { symbol: "x" },
    });
    expect(parseExpression("a <{x} b", config)).toMatchObject({
      type: "DynamicOperatorExpression",
      action: "right",
      target: { symbol: "x" },
    });
  });

  it("reserves braces while allowing operators that overlap the control prefix", () => {
    const config = [
      ...cloneConfig(DEFAULT_OPERATOR_CONFIG),
      { symbol: "<", precedence: 5, associativity: "left" as const },
      { symbol: "x", precedence: 5, associativity: "left" as const },
    ];

    expect(validateOperatorSymbol("{L1}")).toBe(
      "演算子に丸括弧、角括弧または波括弧は使用できません",
    );
    expect(validateOperatorSymbol("[x]")).toBe(
      "演算子に丸括弧、角括弧または波括弧は使用できません",
    );
    expect(parseExpression("0 <{x} 1", config)).toMatchObject({
      type: "DynamicOperatorExpression",
      action: "right",
      target: { symbol: "x" },
    });
  });

  it("allows operators beginning with a decimal point", () => {
    expect(validateOperatorSymbol(".")).toBeNull();
    expect(validateOperatorSymbol("..")).toBeNull();
    expect(validateOperatorSymbol("1.")).toBe(
      "演算子を数字から始めることはできません",
    );

    const dotConfig = withOperator(".", 15);
    expect(parseExpression("left . right", dotConfig)).toMatchObject({
      type: "BinaryExpression",
      operator: ".",
      left: { type: "Identifier", name: "left" },
      right: { type: "Identifier", name: "right" },
    });
    expect(parseExpression("1.5 . 2", dotConfig)).toMatchObject({
      operator: ".",
      left: { type: "NumberLiteral", value: 1.5 },
      right: { type: "NumberLiteral", value: 2 },
    });

    const rangeConfig = withOperator("..", 15);
    expect(parseExpression("0..100", rangeConfig)).toMatchObject({
      type: "BinaryExpression",
      operator: "..",
      left: { type: "NumberLiteral", value: 0 },
      right: { type: "NumberLiteral", value: 100 },
    });
    expect(() => parseExpression(".5", dotConfig)).toThrow(ParseError);
  });

  it("rebuilds the whole AST and resumes at the same control node", () => {
    const config = withOperator("x", -10);
    const environment = new Map<string, RuntimeValue>([["a", 0]]);
    const result = evaluateProgram(
      "a {x} -20 ; c <- 1 ; d <- 1 x f <- 1",
      config,
      environment,
    );

    expect(result.completed).toBe(true);
    expect(result.reparses).toBe(1);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "x")?.precedence,
    ).toBe(-20);
    expect(environment.has("c")).toBe(false);
    expect(environment.has("d")).toBe(false);
    expect(environment.get("f")).toBe(1);
    expect(result.ast).toMatchObject({
      type: "BinaryExpression",
      operator: "x",
      left: { type: "DynamicOperatorExpression", action: "precedence" },
    });
  });

  it("passes an unavailable predecessor to the ancestor after resuming", () => {
    const trace = traceProgram(
      "0 {;} 100 ; [a + b]{a x b}>(100) ; 0 + 0 {x} 0 + 0 {x} 110",
    );

    expect(trace.completed).toBe(true);
    expect(trace.value).toBeNull();
    expect(trace.reparses).toBe(4);
    expect(trace.steps.some(({ detail }) => detail.includes("を再開"))).toBe(
      false,
    );
    expect(
      trace.steps.some(({ detail }) => detail.includes("規則を確認")),
    ).toBe(false);
    expect(trace.steps.at(-2)?.detail).toBe("二項演算子 + を評価");
    expect(trace.steps.at(-1)?.detail).toBe("実行完了");

    const sequenceTrace = traceProgram(
      "0 ; 0 {x} 0 ; 0 {x} 20",
      withOperator("x", 10).map((definition) =>
        definition.symbol === ";"
          ? { ...definition, precedence: 10 }
          : definition,
      ),
    );
    expect(sequenceTrace.value).toBe(20);
    expect(
      sequenceTrace.steps.some(({ detail }) => detail.includes("を再開")),
    ).toBe(false);
  });

  it("allows a resumed control node to keep newly grouped descendants skipped", () => {
    const config = withOperator("x", 10).map((definition) =>
      definition.symbol === ";"
        ? { ...definition, precedence: 10 }
        : definition,
    );

    expect(evaluateProgram("0 {x} 0 ; 1 ; 0 {x} -30 ; 2", config).value).toBe(
      2,
    );
  });

  it("can move an earlier subtree after the current node by changing associativity", () => {
    const config = withOperator("y", -10);
    const environment = new Map<string, RuntimeValue>([["counter", 0]]);
    const result = evaluateProgram(
      "(counter +<- 1) y (0 <{y} 0)",
      config,
      environment,
    );

    expect(result.completed).toBe(true);
    expect(result.reparses).toBe(1);
    expect(environment.get("counter")).toBe(2);
    expect(
      result.operatorConfig.find(({ symbol }) => symbol === "y")?.associativity,
    ).toBe("right");
  });

  it("expresses the Brainfuck echo loop , [ . , ] with dynamic operators", () => {
    const input = [65, 66, 0];
    const output: number[] = [];
    const io: EvaluationIO = {
      read(_stream, count) {
        return Array.from({ length: count }, () => input.shift() ?? 0);
      },
      write(_stream, value) {
        const items = Array.isArray(value) ? value : [value];
        output.push(...items.map(Number));
        return items.length;
      },
    };
    const source = `[right]{left x right}>(-10) ;
[right]{left y right}>(-10) ;
(0 {y}> 0) ;
a <- (0 ? 1) @ 0 ;
a {x} -20 ;
1 ! (a # 1)
y
(0 <{y} 0)
x
0`;
    const environment = new Map<string, RuntimeValue>();
    const result = evaluateProgram(
      source,
      DEFAULT_OPERATOR_CONFIG,
      environment,
      io,
    );

    expect(result.completed).toBe(true);
    expect(output).toEqual([65, 66]);
    expect(environment.get("a")).toBe(0);
    expect(result.reparses).toBeGreaterThanOrEqual(5);
  });

  it("parses identifiers as expression nodes", () => {
    const ast = parseExpression("a + firstName * 3");

    expect(ast).toMatchObject({
      operator: "+",
      left: { type: "Identifier", name: "a", start: 0, end: 1 },
      right: {
        operator: "*",
        left: { type: "Identifier", name: "firstName", start: 4, end: 13 },
        right: { value: 3 },
      },
    });
    expect(evaluateExpression(ast)).toBeNull();
  });

  it("supports underscores and digits after the first identifier character", () => {
    expect(parseExpression("_temp2 / value_10")).toMatchObject({
      operator: "/",
      left: { type: "Identifier", name: "_temp2" },
      right: { type: "Identifier", name: "value_10" },
    });
  });

  it("distinguishes word operators from longer identifiers", () => {
    const config = withOperator("mod", 15);
    expect(parseExpression("firstName mod count2", config)).toMatchObject({
      operator: "mod",
      left: { type: "Identifier", name: "firstName" },
      right: { type: "Identifier", name: "count2" },
    });

    const prefixConfig = withOperator("first", 15);
    expect(parseExpression("firstName + 1", prefixConfig)).toMatchObject({
      operator: "+",
      left: { type: "Identifier", name: "firstName" },
      right: { value: 1 },
    });

    const extendedConfig = withOperator("mod=", 15);
    expect(parseExpression("left mod= right", extendedConfig)).toMatchObject({
      operator: "mod=",
      left: { type: "Identifier", name: "left" },
      right: { type: "Identifier", name: "right" },
    });
  });

  it("supports decimals, whitespace, and unary operators", () => {
    const ast = parseExpression(" - 4 * (+2.5) ");

    expect(evaluateExpression(ast)).toBe(-10);
    expect(ast).toMatchObject({
      operator: "*",
      left: { type: "UnaryExpression", operator: "-" },
      right: { type: "UnaryExpression", operator: "+" },
    });
  });

  it.each([
    ["", 0],
    ["1 +", 3],
    ["(1 + 2", 6],
    ["1..2 + 3", 1],
    ["1 % 2", 2],
  ])("reports invalid input: %s", (source, position) => {
    expect(() => parseExpression(source)).toThrow(ParseError);
    try {
      parseExpression(source);
    } catch (error) {
      expect((error as ParseError).position).toBe(position);
    }
  });
});

function findNode(
  node: ExpressionNode,
  predicate: (node: ExpressionNode) => boolean,
): ExpressionNode | null {
  if (predicate(node)) return node;
  if (node.type === "UnaryExpression") {
    return findNode(node.argument, predicate);
  }
  if (node.type === "BinaryExpression") {
    return findNode(node.left, predicate) ?? findNode(node.right, predicate);
  }
  if (node.type === "DynamicOperatorExpression") {
    return (
      findNode(node.left, predicate) ??
      findNode(node.target, predicate) ??
      findNode(node.right, predicate)
    );
  }
  if (node.type === "OperatorDefinitionExpression") {
    return (
      findNode(node.precedence, predicate) ??
      findNode(node.target, predicate) ??
      findNode(node.body, predicate)
    );
  }
  return null;
}

function withRule(
  operator: string,
  rule: Partial<Pick<OperatorConfig[number], "precedence" | "associativity">>,
): OperatorConfig {
  return cloneConfig(DEFAULT_OPERATOR_CONFIG).map((definition) =>
    definition.symbol === operator ? { ...definition, ...rule } : definition,
  );
}

function withOperator(
  symbol: string,
  precedence: number,
  associativity: Associativity = "left",
): OperatorConfig {
  return [
    ...cloneConfig(DEFAULT_OPERATOR_CONFIG),
    { symbol, precedence, associativity },
  ];
}

function cloneConfig(config: OperatorConfig): OperatorConfig {
  return config.map((definition) => ({ ...definition }));
}
