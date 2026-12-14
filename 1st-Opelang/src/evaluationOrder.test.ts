import { describe, expect, it } from "vitest";
import { getEvaluationOrder, getTreeLayout } from "./evaluationOrder";
import {
  parseExpression,
  type ExpressionNode,
  type OperatorConfig,
} from "./parser";

const leftAssociative: OperatorConfig = [
  { symbol: "+", precedence: 10, associativity: "left" },
];

describe("evaluation order", () => {
  it("evaluates the left node before the right node for a left-associative operator", () => {
    const ast = parseExpression("a + b", leftAssociative);
    const steps = getEvaluationOrder(ast, leftAssociative);

    expect(steps.map(({ node }) => nodeLabel(node))).toEqual(["a", "b", "+"]);
    expect(steps.map(({ order }) => order)).toEqual([1, 2, 3]);
  });

  it("evaluates the right node before the left node for a right-associative operator", () => {
    const rightAssociative: OperatorConfig = [
      { symbol: "+", precedence: 10, associativity: "right" },
    ];
    const ast = parseExpression("a + b", rightAssociative);

    expect(
      getEvaluationOrder(ast, rightAssociative).map(({ node }) =>
        nodeLabel(node),
      ),
    ).toEqual(["b", "a", "+"]);
  });

  it("gives every nested node its own evaluation step", () => {
    const config: OperatorConfig = [
      ...leftAssociative,
      { symbol: "*", precedence: 20, associativity: "right" },
    ];
    const ast = parseExpression("a + b * c", config);

    expect(
      getEvaluationOrder(ast, config).map(({ node }) => nodeLabel(node)),
    ).toEqual(["a", "c", "b", "*", "+"]);
  });

  it("keeps horizontal positions unchanged while separating evaluation rows", () => {
    const config: OperatorConfig = [
      ...leftAssociative,
      { symbol: "*", precedence: 20, associativity: "left" },
    ];
    const ast = parseExpression("a + b * c", config);
    const compact = getTreeLayout(ast, config, false);
    const evaluation = getTreeLayout(ast, config, true);

    expect(evaluation.nodes.map(({ x }) => x)).toEqual(
      compact.nodes.map(({ x }) => x),
    );
    expect(new Set(evaluation.nodes.map(({ row }) => row)).size).toBe(
      evaluation.nodes.length,
    );
  });

  it("shows the throw condition before its payload even if regrouped to the right", () => {
    const config: OperatorConfig = [
      { symbol: "^!", precedence: 10, associativity: "right" },
    ];
    const ast = parseExpression("condition ^! payload", config);

    expect(
      getEvaluationOrder(ast, config).map(({ node }) => nodeLabel(node)),
    ).toEqual(["condition", "payload", "^!"]);
  });

  it("shows the protected expression before a catch-assignment target", () => {
    const config: OperatorConfig = [
      { symbol: "!?<-", precedence: -20, associativity: "right" },
      { symbol: "->!?", precedence: -20, associativity: "left" },
    ];

    expect(
      getEvaluationOrder(
        parseExpression("target !?<- protected", config),
        config,
      ).map(({ node }) => nodeLabel(node)),
    ).toEqual(["protected", "target", "!?<-"]);
    expect(
      getEvaluationOrder(
        parseExpression("protected ->!? target", config),
        config,
      ).map(({ node }) => nodeLabel(node)),
    ).toEqual(["protected", "target", "->!?"]);
  });

  it("includes a user-defined operator's precedence, symbol, and body in its tree", () => {
    const ast = parseExpression("[a + b]{a x b}>(20)");
    const config: OperatorConfig = [
      { symbol: "+", precedence: 10, associativity: "left" },
      { symbol: "x", precedence: 0, associativity: "left" },
    ];

    expect(
      getEvaluationOrder(ast, config).map(({ node }) => nodeLabel(node)),
    ).toEqual(["20", "x", "a", "b", "+", "[x]"]);
    const layout = getTreeLayout(ast, config, false);
    expect(layout.nodes).toHaveLength(6);
    expect(
      layout.nodes
        .filter(
          ({ role }) =>
            role === "body" || role === "target" || role === "precedence",
        )
        .sort((left, right) => left.x - right.x)
        .map(({ role }) => role),
    ).toEqual(["body", "target", "precedence"]);
  });

  it("collapses components outside the root and active-node neighborhoods", () => {
    const ast = parseExpression("a + b + c + d + e + f", leftAssociative);
    const activeNode = getEvaluationOrder(ast, leftAssociative).find(
      ({ node }) => node.type === "Identifier" && node.name === "d",
    )!.node;
    const fullLayout = getTreeLayout(ast, leftAssociative, false);
    const collapsedLayout = getTreeLayout(ast, leftAssociative, false, {
      activeNode,
      detailDistance: 0,
    });
    const detailedNodes = collapsedLayout.nodes.filter(
      ({ omittedCount }) => omittedCount === undefined,
    );

    expect(detailedNodes.map(({ node }) => node)).toEqual([ast, activeNode]);
    expect(
      detailedNodes.length +
        collapsedLayout.nodes.reduce(
          (count, node) => count + (node.omittedCount ?? 0),
          0,
        ),
    ).toBe(fullLayout.nodes.length);
    expect(collapsedLayout.edges).toHaveLength(
      collapsedLayout.nodes.length - 1,
    );
  });

  it("shows the complete tree at infinite detail distance", () => {
    const ast = parseExpression("a + b + c + d", leftAssociative);
    const activeNode = getEvaluationOrder(ast, leftAssociative).find(
      ({ node }) => node.type === "Identifier" && node.name === "b",
    )!.node;
    const layout = getTreeLayout(ast, leftAssociative, false, {
      activeNode,
      detailDistance: "infinity",
    });

    expect(layout.nodes).toHaveLength(
      getEvaluationOrder(ast, leftAssociative).length,
    );
    expect(
      layout.nodes.every(({ omittedCount }) => omittedCount === undefined),
    ).toBe(true);
  });
});

function nodeLabel(node: ExpressionNode): string {
  if (node.type === "NumberLiteral") return node.raw;
  if (node.type === "Identifier") return node.name;
  if (node.type === "OperatorReference") return node.symbol;
  if (node.type === "DynamicOperatorExpression") {
    return `{${node.target.symbol}}`;
  }
  if (node.type === "OperatorDefinitionExpression") {
    return `[${node.target.symbol}]`;
  }
  return node.operator;
}
