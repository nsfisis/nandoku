import type { Associativity, BinaryOperator, OperatorConfig } from "./parser";

const PRECEDENCE_STEP = 10;

export function getPrecedenceLevels(config: OperatorConfig): number[] {
  return [...new Set(config.map(({ precedence }) => precedence))].sort(
    (left, right) => right - left,
  );
}

export function moveOperatorToLevel(
  config: OperatorConfig,
  operator: BinaryOperator,
  precedence: number,
  associativity: Associativity,
): OperatorConfig {
  return config.map((definition) =>
    definition.symbol === operator
      ? { ...definition, precedence, associativity }
      : definition,
  );
}

export function removeOperator(
  config: OperatorConfig,
  operator: BinaryOperator,
): OperatorConfig {
  return config.filter(({ symbol }) => symbol !== operator);
}

export function moveOperatorToNewLevel(
  config: OperatorConfig,
  operator: BinaryOperator,
  gapIndex: number,
  associativity: Associativity,
): OperatorConfig {
  if (!config.some(({ symbol }) => symbol === operator)) return config;

  const levels = getPrecedenceLevels(config);
  const targetGapIndex = Math.max(0, Math.min(gapIndex, levels.length));
  const precedence = precedenceForGap(levels, targetGapIndex);
  if (precedence === undefined) return config;

  return config.map((definition) =>
    definition.symbol === operator
      ? {
          ...definition,
          precedence,
          associativity,
        }
      : definition,
  );
}

export function normalizeOperatorPrecedence(
  config: OperatorConfig,
): OperatorConfig {
  const levels = getPrecedenceLevels(config);
  if (levels.length === 0) return config;

  const lowestPrecedence =
    Math.floor(levels[levels.length - 1]! / PRECEDENCE_STEP) * PRECEDENCE_STEP;
  const normalizedPrecedence = new Map(
    levels.map((precedence, index) => [
      precedence,
      lowestPrecedence + (levels.length - index - 1) * PRECEDENCE_STEP,
    ]),
  );

  return config.map((definition) => ({
    ...definition,
    precedence: normalizedPrecedence.get(definition.precedence)!,
  }));
}

function precedenceForGap(
  levels: number[],
  gapIndex: number,
): number | undefined {
  if (levels.length === 0) return PRECEDENCE_STEP;
  if (gapIndex <= 0) return levels[0]! + PRECEDENCE_STEP;
  if (gapIndex >= levels.length) {
    return levels[levels.length - 1]! - PRECEDENCE_STEP;
  }

  const upper = levels[gapIndex - 1]!;
  const lower = levels[gapIndex]!;
  if (upper - lower < 2) return undefined;
  return lower + Math.floor((upper - lower) / 2);
}
