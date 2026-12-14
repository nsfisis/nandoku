import { describe, expect, it } from "vitest";
import type { OperatorConfig } from "./parser";
import {
  getPrecedenceLevels,
  moveOperatorToLevel,
  moveOperatorToNewLevel,
  normalizeOperatorPrecedence,
  removeOperator,
} from "./operatorLayout";

const baseConfig: OperatorConfig = [
  { symbol: "+", precedence: 10, associativity: "left" },
  { symbol: "-", precedence: 10, associativity: "left" },
  { symbol: "*", precedence: 20, associativity: "left" },
  { symbol: "/", precedence: 20, associativity: "left" },
];

describe("operator layout", () => {
  it("moves an operator to an existing level and associativity column", () => {
    const result = moveOperatorToLevel(baseConfig, "+", 20, "right");
    expect(rule(result, "+")).toMatchObject({
      precedence: 20,
      associativity: "right",
    });
  });

  it("creates a new precedence above all levels", () => {
    const result = moveOperatorToNewLevel(baseConfig, "+", 0, "right");
    expect(rule(result, "+")).toMatchObject({
      precedence: 30,
      associativity: "right",
    });
    expect(getPrecedenceLevels(result)).toEqual([30, 20, 10]);
  });

  it("creates a new precedence between existing levels", () => {
    const result = moveOperatorToNewLevel(baseConfig, "+", 1, "left");
    expect(rule(result, "+").precedence).toBe(15);
    expect(getPrecedenceLevels(result)).toEqual([20, 15, 10]);
  });

  it("uses the visible gap even when the source level becomes empty", () => {
    const sparse: OperatorConfig = [
      { symbol: "*", precedence: 20, associativity: "left" },
      { symbol: "+", precedence: 10, associativity: "left" },
    ];
    const result = moveOperatorToNewLevel(sparse, "*", 1, "right");

    expect(rule(result, "*")).toMatchObject({
      precedence: 15,
      associativity: "right",
    });
    expect(getPrecedenceLevels(result)).toEqual([15, 10]);
  });

  it("creates a new precedence below all levels", () => {
    const result = moveOperatorToNewLevel(baseConfig, "*", 2, "left");
    expect(rule(result, "*").precedence).toBe(0);
    expect(getPrecedenceLevels(result)).toEqual([20, 10, 0]);
  });

  it("leaves the layout unchanged when no integer fits in the gap", () => {
    const adjacent: OperatorConfig = [
      { symbol: "+", precedence: 11, associativity: "left" },
      { symbol: "-", precedence: 10, associativity: "left" },
      { symbol: "@", precedence: 0, associativity: "left" },
    ];
    const result = moveOperatorToNewLevel(adjacent, "@", 1, "right");

    expect(result).toBe(adjacent);
    expect(getPrecedenceLevels(result)).toEqual([11, 10, 0]);
    expect(rule(result, "@")).toMatchObject({
      precedence: 0,
      associativity: "left",
    });
  });

  it("normalizes every level to 10-point increments on demand", () => {
    const irregular: OperatorConfig = [
      { symbol: "*", precedence: 103, associativity: "left" },
      { symbol: "+", precedence: 17, associativity: "left" },
      { symbol: "-", precedence: -4, associativity: "left" },
    ];
    const result = normalizeOperatorPrecedence(irregular);
    const levels = getPrecedenceLevels(result);

    expect(levels).toEqual([10, 0, -10]);
    expect(levels.every((precedence) => precedence % 10 === 0)).toBe(true);
    for (let index = 1; index < levels.length; index += 1) {
      expect(levels[index - 1]! - levels[index]!).toBe(10);
    }
  });

  it("keeps an already normalized layout unchanged by value", () => {
    expect(normalizeOperatorPrecedence(baseConfig)).toEqual(baseConfig);
  });

  it("removes only the dropped operator without mutating the config", () => {
    const result = removeOperator(baseConfig, "-");

    expect(result.map(({ symbol }) => symbol)).toEqual(["+", "*", "/"]);
    expect(baseConfig.map(({ symbol }) => symbol)).toEqual([
      "+",
      "-",
      "*",
      "/",
    ]);
  });
});

function rule(config: OperatorConfig, symbol: string) {
  return config.find((definition) => definition.symbol === symbol)!;
}
