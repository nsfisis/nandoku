import { describe, expect, it } from "vitest";
import {
  allowsRecursionFromSearch,
  createBrowserProgramSession,
} from "./browserRuntime";
import { DEFAULT_OPERATOR_CONFIG } from "./parser";

describe("browser runtime", () => {
  it("only consumes streams as requested steps are generated", () => {
    const session = createBrowserProgramSession(
      "a <- (0 ? 1) @ 0 ; 1 ! (a # 1)",
      DEFAULT_OPERATOR_CONFIG,
      "A",
    );
    const initialInput = session.initialStep.streams.find(({ id }) => id === 0);
    expect(initialInput).toMatchObject({ consumed: 0, remaining: [65] });

    const steps = [session.initialStep];
    for (;;) {
      const step = session.next();
      if (step === null) break;
      steps.push(step);
    }

    const readStep = steps.find(
      ({ node }) => node?.type === "BinaryExpression" && node.operator === "?",
    );
    expect(readStep?.streams.find(({ id }) => id === 0)).toMatchObject({
      consumed: 1,
      remaining: [],
    });
    expect(steps.at(-1)?.streams.find(({ id }) => id === 1)?.output).toEqual([
      65,
    ]);
  });

  it("exposes standard output and standard error as separate streams", () => {
    const session = createBrowserProgramSession(
      "1 ! 65 ; 2 ! 69",
      DEFAULT_OPERATOR_CONFIG,
      "",
    );
    let latest = session.initialStep;
    for (;;) {
      const step = session.next();
      if (step === null) break;
      latest = step;
    }

    expect(latest.streams.find(({ id }) => id === 1)?.output).toEqual([65]);
    expect(latest.streams.find(({ id }) => id === 2)?.output).toEqual([69]);
  });

  it("continues an infinite program beyond the former browser limits", () => {
    const config = [
      ...DEFAULT_OPERATOR_CONFIG,
      { symbol: "y", precedence: -10, associativity: "left" as const },
    ];
    const session = createBrowserProgramSession(
      "(0 {y}> 0) y (0 <{y} 0)",
      config,
      "",
    );

    let latest = session.initialStep;
    for (let index = 0; index < 10_050; index += 1) {
      const step = session.next();
      expect(step).not.toBeNull();
      latest = step!;
    }

    expect(latest.index).toBe(10_050);
    expect(latest.event).not.toBe("halt");
    expect(session.getResult().completed).toBe(false);
  });

  it("rebuilds and executes source-defined operators step by step", () => {
    const session = createBrowserProgramSession(
      "[a + b * 2]{a x b}>(20) ; 3 x 4",
      DEFAULT_OPERATOR_CONFIG,
      "",
    );
    const steps = [session.initialStep];
    for (;;) {
      const step = session.next();
      if (step === null) break;
      steps.push(step);
    }

    expect(steps.some(({ event }) => event === "rebuild")).toBe(true);
    expect(
      steps.some(({ node }) => node?.type === "OperatorDefinitionExpression"),
    ).toBe(true);
    expect(session.getResult()).toMatchObject({
      completed: true,
      value: 11,
      reparses: 1,
    });
  });

  it("uses a query parameter as the recursion escape hatch", () => {
    expect(allowsRecursionFromSearch("?allowRecursion=1")).toBe(true);
    expect(allowsRecursionFromSearch("?allowRecursion=true")).toBe(false);
    expect(allowsRecursionFromSearch("")).toBe(false);
  });

  it("rejects recursion by default and permits an explicit opt-in", () => {
    const source =
      "[(a && ((a - 1) fact (a * b))) || b]{a fact b}>(30) ; 5 fact 1";
    const rejected = createBrowserProgramSession(
      source,
      DEFAULT_OPERATOR_CONFIG,
      "",
    );
    let rejectedLatest = rejected.initialStep;
    for (;;) {
      const step = rejected.next();
      if (step === null) break;
      rejectedLatest = step;
    }
    expect(rejectedLatest).toMatchObject({
      event: "halt",
      detail:
        "ユーザー定義演算子の再帰呼び出しは禁止されています (fact → fact)",
    });

    const allowed = createBrowserProgramSession(
      source,
      DEFAULT_OPERATOR_CONFIG,
      "",
      { allowRecursion: true },
    );
    for (;;) {
      if (allowed.next() === null) break;
    }
    expect(allowed.getResult()).toMatchObject({
      completed: true,
      value: 120,
    });
  });
});
