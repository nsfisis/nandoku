import type { Associativity, ExpressionNode, OperatorConfig } from "./parser";

export type EvaluationRole =
  | "left"
  | "right"
  | "argument"
  | "target"
  | "precedence"
  | "body";

export type EvaluationStep = {
  node: ExpressionNode;
  order: number;
  role?: EvaluationRole;
  associativity?: Associativity;
};

export type TreeLayoutNode = EvaluationStep & {
  id: number;
  x: number;
  row: number;
  isRoot: boolean;
  omittedCount?: number;
};

export type TreeLayoutEdge = {
  parentId: number;
  childId: number;
};

export type TreeLayout = {
  nodes: TreeLayoutNode[];
  edges: TreeLayoutEdge[];
  width: number;
  rows: number;
};

export type TreeDetailDistance = number | "infinity";

export type TreeLayoutOptions = {
  activeNode?: ExpressionNode | null;
  detailDistance?: TreeDetailDistance;
};

export function getEvaluationOrder(
  root: ExpressionNode,
  operatorConfig: OperatorConfig,
): EvaluationStep[] {
  const rules = new Map(
    operatorConfig.map((definition) => [definition.symbol, definition]),
  );
  const steps: Omit<EvaluationStep, "order">[] = [];

  const visit = (node: ExpressionNode, role?: EvaluationRole) => {
    if (node.type === "BinaryExpression") {
      const configuredAssociativity =
        rules.get(node.operator)?.associativity ?? "left";
      const associativity =
        node.operator === "!?<-"
          ? "right"
          : isLeftToRightShortCircuit(node.operator) || node.operator === "->!?"
            ? "left"
            : configuredAssociativity;
      const children: [ExpressionNode, EvaluationRole][] =
        associativity === "left"
          ? [
              [node.left, "left"],
              [node.right, "right"],
            ]
          : [
              [node.right, "right"],
              [node.left, "left"],
            ];

      for (const [child, childRole] of children) {
        visit(child, childRole);
      }
      steps.push({ node, role, associativity });
      return;
    }

    if (node.type === "DynamicOperatorExpression") {
      const associativity =
        rules.get(node.target.symbol)?.associativity ?? "left";
      const children: [ExpressionNode, EvaluationRole][] =
        associativity === "left"
          ? [
              [node.left, "left"],
              [node.right, "right"],
            ]
          : [
              [node.right, "right"],
              [node.left, "left"],
            ];

      for (const [child, childRole] of children) {
        visit(child, childRole);
      }
      visit(node.target, "target");
      steps.push({ node, role, associativity });
      return;
    }

    if (node.type === "OperatorDefinitionExpression") {
      visit(node.precedence, "precedence");
      visit(node.target, "target");
      visit(node.body, "body");
      steps.push({ node, role, associativity: node.associativity });
      return;
    }

    if (node.type === "UnaryExpression") {
      visit(node.argument, "argument");
    }
    steps.push({ node, role });
  };

  visit(root);
  return steps.map((step, index) => ({ ...step, order: index + 1 }));
}

function isLeftToRightShortCircuit(operator: string): boolean {
  return (
    operator === "&&" ||
    operator === "||" ||
    operator === "throw" ||
    operator === "^!"
  );
}

export function getTreeLayout(
  root: ExpressionNode,
  operatorConfig: OperatorConfig,
  showEvaluationOrder: boolean,
  options: TreeLayoutOptions = {},
): TreeLayout {
  const evaluationSteps = getEvaluationOrder(root, operatorConfig);
  const stepByNode = new Map(evaluationSteps.map((step) => [step.node, step]));
  const detailedNodes = getDetailedNodes(
    root,
    options.activeNode,
    options.detailDistance ?? "infinity",
  );
  const displayRoot = buildDisplayTree(root, undefined, detailedNodes);
  const nodes: TreeLayoutNode[] = [];
  const edges: TreeLayoutEdge[] = [];
  const evaluationAnchorById = new Map<number, number>();
  let nextId = 0;
  let deepestRow = 0;

  const position = (
    displayNode: DisplayTreeNode,
    left: number,
    depth: number,
  ): { id: number; width: number; x: number } => {
    const id = nextId;
    nextId += 1;
    const step = stepByNode.get(displayNode.node)!;
    const positionedNode: TreeLayoutNode = {
      ...step,
      id,
      role: displayNode.role,
      row: depth,
      x: left + 0.5,
      isRoot: displayNode === displayRoot,
      omittedCount: displayNode.omittedNodes?.length,
    };
    nodes.push(positionedNode);
    deepestRow = Math.max(deepestRow, depth);
    evaluationAnchorById.set(
      id,
      displayNode.omittedNodes === undefined
        ? step.order
        : Math.max(
            ...displayNode.omittedNodes.map(
              (omittedNode) => stepByNode.get(omittedNode)!.order,
            ),
          ),
    );

    let childLeft = left;
    const children = displayNode.children.map((child) => {
      const positionedChild = position(child, childLeft, depth + 1);
      childLeft += positionedChild.width;
      edges.push({ parentId: id, childId: positionedChild.id });
      return positionedChild;
    });
    const width =
      children.reduce((total, child) => total + child.width, 0) || 1;
    positionedNode.x = left + width / 2;
    return { id, width, x: positionedNode.x };
  };

  const rootPosition = position(displayRoot, 0, 0);
  if (showEvaluationOrder) {
    const rowById = new Map(
      [...nodes]
        .sort(
          (left, right) =>
            evaluationAnchorById.get(left.id)! -
              evaluationAnchorById.get(right.id)! || left.id - right.id,
        )
        .map((node, index, orderedNodes) => [
          node.id,
          orderedNodes.length - index - 1,
        ]),
    );
    for (const node of nodes) node.row = rowById.get(node.id)!;
  }

  return {
    nodes,
    edges,
    width: rootPosition.width,
    rows: showEvaluationOrder ? nodes.length : deepestRow + 1,
  };
}

type StructuralChild = {
  node: ExpressionNode;
  role: EvaluationRole;
};

type DisplayTreeNode = {
  node: ExpressionNode;
  role?: EvaluationRole;
  children: DisplayTreeNode[];
  omittedNodes?: ExpressionNode[];
};

function getStructuralChildren(node: ExpressionNode): StructuralChild[] {
  if (node.type === "BinaryExpression") {
    return [
      { node: node.left, role: "left" },
      { node: node.right, role: "right" },
    ];
  }
  if (node.type === "DynamicOperatorExpression") {
    return [
      { node: node.left, role: "left" },
      { node: node.target, role: "target" },
      { node: node.right, role: "right" },
    ];
  }
  if (node.type === "OperatorDefinitionExpression") {
    return [
      { node: node.body, role: "body" },
      { node: node.target, role: "target" },
      { node: node.precedence, role: "precedence" },
    ];
  }
  if (node.type === "UnaryExpression") {
    return [{ node: node.argument, role: "argument" }];
  }
  return [];
}

function getDetailedNodes(
  root: ExpressionNode,
  activeNode: ExpressionNode | null | undefined,
  detailDistance: TreeDetailDistance,
): Set<ExpressionNode> | null {
  if (detailDistance === "infinity") return null;

  const adjacency = new Map<ExpressionNode, ExpressionNode[]>();
  const connect = (left: ExpressionNode, right: ExpressionNode) => {
    adjacency.get(left)!.push(right);
    adjacency.get(right)!.push(left);
  };
  const visit = (node: ExpressionNode) => {
    adjacency.set(node, []);
    for (const child of getStructuralChildren(node)) {
      visit(child.node);
      connect(node, child.node);
    }
  };
  visit(root);

  const distance = Math.max(0, Math.floor(detailDistance));
  const detailedNodes = new Set<ExpressionNode>();
  const centers = [root];
  if (
    activeNode !== null &&
    activeNode !== undefined &&
    adjacency.has(activeNode)
  ) {
    centers.push(activeNode);
  }

  for (const center of centers) {
    const queue: { node: ExpressionNode; distance: number }[] = [
      { node: center, distance: 0 },
    ];
    const visited = new Set<ExpressionNode>([center]);
    for (let index = 0; index < queue.length; index += 1) {
      const current = queue[index]!;
      detailedNodes.add(current.node);
      if (current.distance === distance) continue;
      for (const neighbor of adjacency.get(current.node) ?? []) {
        if (visited.has(neighbor)) continue;
        visited.add(neighbor);
        queue.push({ node: neighbor, distance: current.distance + 1 });
      }
    }
  }
  return detailedNodes;
}

function buildDisplayTree(
  node: ExpressionNode,
  role: EvaluationRole | undefined,
  detailedNodes: Set<ExpressionNode> | null,
): DisplayTreeNode {
  if (detailedNodes === null || detailedNodes.has(node)) {
    return {
      node,
      role,
      children: getStructuralChildren(node).map((child) =>
        buildDisplayTree(child.node, child.role, detailedNodes),
      ),
    };
  }

  const omittedNodes: ExpressionNode[] = [];
  const boundaryChildren: DisplayTreeNode[] = [];
  const collectOmittedComponent = (omittedNode: ExpressionNode) => {
    omittedNodes.push(omittedNode);
    for (const child of getStructuralChildren(omittedNode)) {
      if (detailedNodes.has(child.node)) {
        boundaryChildren.push(
          buildDisplayTree(child.node, child.role, detailedNodes),
        );
      } else {
        collectOmittedComponent(child.node);
      }
    }
  };
  collectOmittedComponent(node);

  return {
    node,
    role,
    children: boundaryChildren,
    omittedNodes,
  };
}
