import { runtimeMessage } from "./runtimeMessages";
import { t, language, localizedHref } from "./i18n";
import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  DEFAULT_OPERATOR_CONFIG,
  isRuntimeException,
  isUnitValue,
  parseExpression,
  ParseError,
  type Associativity,
  type BinaryOperator,
  type ExpressionNode,
  type OperatorConfig,
  type OperatorDefinition,
  type ProgramExecutionSession,
  type ProgramTraceStep,
  type RuntimeValue,
  validateOperatorSymbol,
} from "./parser";
import {
  allowsRecursionFromSearch,
  createBrowserProgramSession,
} from "./browserRuntime";
import {
  getPrecedenceLevels,
  moveOperatorToLevel,
  moveOperatorToNewLevel,
  normalizeOperatorPrecedence,
  removeOperator,
} from "./operatorLayout";
import {
  getTreeLayout,
  type TreeDetailDistance,
  type TreeLayoutNode,
} from "./evaluationOrder";
import { SiteHeader } from "./SiteHeader";

const examples = [
  { label: "四則演算", source: "1 + 2 * 3 - 8 / 4" },
  { label: "連接と代入", source: "a <- 3 ; b <- a + 2 ; a * b" },
  {
    label: "配列",
    source: "items <- 1, 2, 3 ; items @ 1 <- 9 ; items",
  },
  {
    label: "標準入出力",
    source: "(* Copy up to 8 bytes from stdin to stdout. *)\n1 ! (0 ? 8)",
    stdin: "Hello!\n",
  },
  { label: "例外", source: "1 ^! 404 !? 7" },
];

const EXECUTION_HISTORY_LIMIT = 2_000;
const NORMAL_EXECUTION_BATCH_SIZE = 500;
const DEFAULT_STEP_DELAY_MS = 250;
const AST_DETAIL_DISTANCES = [
  1,
  2,
  3,
  5,
  8,
  "infinity",
] as const satisfies readonly TreeDetailDistance[];

type ExecutionMode = "normal" | "step";
type EditorTab = "source" | "operators";
type StreamTab = 0 | 1 | 2;

type AstNodeProps = {
  node: ExpressionNode;
  role?: string;
};

function formatOperatorDeclaration(
  node: Extract<ExpressionNode, { type: "OperatorDefinitionExpression" }>,
): string {
  const externals =
    node.externalVariables.length === 0
      ? ""
      : ` [${node.externalVariables.join(" ")}]`;
  return `${node.leftParameter} ${node.target.symbol} ${node.rightParameter}${externals}`;
}

function AstNode({ node, role }: AstNodeProps) {
  const isBinary = node.type === "BinaryExpression";
  const isUnary = node.type === "UnaryExpression";
  const isDynamic = node.type === "DynamicOperatorExpression";
  const isDefinition = node.type === "OperatorDefinitionExpression";
  const isOperatorReference = node.type === "OperatorReference";
  const isIdentifier = node.type === "Identifier";
  const kind = node.type
    .replace("Expression", " expr")
    .replace("Literal", " literal");
  const value =
    node.type === "NumberLiteral"
      ? node.raw
      : node.type === "Identifier"
        ? node.name
        : node.type === "OperatorReference"
          ? node.symbol
          : node.type === "DynamicOperatorExpression"
            ? node.action === "precedence"
              ? `{ ${node.target.symbol} }`
              : node.action === "left"
                ? `{ ${node.target.symbol} }>`
                : `<{ ${node.target.symbol} }`
            : node.type === "OperatorDefinitionExpression"
              ? node.associativity === "left"
                ? `{ ${formatOperatorDeclaration(node)} }>`
                : `<{ ${formatOperatorDeclaration(node)} }`
              : node.operator;

  return (
    <div
      className={`ast-node ast-node--${isBinary || isDynamic || isDefinition ? "operator" : isUnary ? "unary" : isIdentifier ? "identifier" : isOperatorReference ? "operator-reference" : "number"}`}
    >
      {role && <span className="node-role">{role}</span>}
      <span className="node-kind">{kind}</span>
      <strong title={value}>{value}</strong>
      <span className="node-range">
        {node.start}…{node.end}
      </span>
    </div>
  );
}

type PositionedTreeProps = {
  root: ExpressionNode;
  operatorConfig: OperatorConfig;
  showEvaluationOrder: boolean;
  activeNode?: ExpressionNode | null;
  detailDistance: TreeDetailDistance;
};

const TREE_NODE_WIDTH = 138;
const TREE_NODE_HEIGHT = 62;
const TREE_COLUMN_WIDTH = 162;
const COMPACT_ROW_HEIGHT = 124;
const EVALUATION_ROW_HEIGHT = 116;
const EVALUATION_EDGE_BEND_OFFSET = 26;
const TREE_VERTICAL_PADDING = 36;
const TREE_SIDE_PADDING = 64;

function PositionedTree({
  root,
  operatorConfig,
  showEvaluationOrder,
  activeNode,
  detailDistance,
}: PositionedTreeProps) {
  const layout = getTreeLayout(root, operatorConfig, showEvaluationOrder, {
    activeNode,
    detailDistance,
  });
  const rowHeight = showEvaluationOrder
    ? EVALUATION_ROW_HEIGHT
    : COMPACT_ROW_HEIGHT;
  const width = layout.width * TREE_COLUMN_WIDTH + TREE_SIDE_PADDING * 2;
  const height =
    TREE_VERTICAL_PADDING * 2 +
    (layout.rows - 1) * rowHeight +
    TREE_NODE_HEIGHT;
  const nodesById = new Map(layout.nodes.map((node) => [node.id, node]));

  return (
    <div
      className={`positioned-tree ${showEvaluationOrder ? "positioned-tree--evaluation" : ""}`}
      style={{ width, height }}
      role="tree"
      aria-label={
        showEvaluationOrder
          ? t("評価順を反映した構文木。下から上へ進みます")
          : t("抽象構文木")
      }
    >
      {layout.edges.map((edge) => {
        const parent = nodesById.get(edge.parentId)!;
        const child = nodesById.get(edge.childId)!;
        const parentX = TREE_SIDE_PADDING + parent.x * TREE_COLUMN_WIDTH;
        const parentY = TREE_VERTICAL_PADDING + parent.row * rowHeight;
        const childX = TREE_SIDE_PADDING + child.x * TREE_COLUMN_WIDTH;
        const childY = TREE_VERTICAL_PADDING + child.row * rowHeight;
        const edgeStartY = parentY + TREE_NODE_HEIGHT;
        const middleY = showEvaluationOrder
          ? edgeStartY + EVALUATION_EDGE_BEND_OFFSET
          : edgeStartY + (childY - edgeStartY) / 2;

        return (
          <div
            className="positioned-tree-edge"
            key={`${edge.parentId}:${edge.childId}`}
            aria-hidden="true"
          >
            <i
              style={{
                left: parentX,
                top: edgeStartY,
                height: middleY - edgeStartY,
              }}
            />
            <i
              style={{
                left: Math.min(parentX, childX),
                top: middleY,
                width: Math.max(1, Math.abs(childX - parentX)),
              }}
            />
            <i
              style={{
                left: childX,
                top: middleY,
                height: childY - middleY,
              }}
            />
          </div>
        );
      })}
      {layout.nodes.map((node) => (
        <PositionedTreeNode
          key={node.id}
          node={node}
          top={TREE_VERTICAL_PADDING + node.row * rowHeight}
          left={TREE_SIDE_PADDING + node.x * TREE_COLUMN_WIDTH}
          showEvaluationOrder={showEvaluationOrder}
          isActive={node.node === activeNode}
        />
      ))}
    </div>
  );
}

type PositionedTreeNodeProps = {
  node: TreeLayoutNode;
  top: number;
  left: number;
  showEvaluationOrder: boolean;
  isActive: boolean;
};

function PositionedTreeNode({
  node,
  top,
  left,
  showEvaluationOrder,
  isActive,
}: PositionedTreeNodeProps) {
  const isOmitted = node.omittedCount !== undefined;
  return (
    <div
      className={`positioned-tree-node ${isActive && !isOmitted ? "is-active" : ""}`}
      style={{ top, left, width: TREE_NODE_WIDTH }}
      role="treeitem"
      aria-current={isActive && !isOmitted ? "step" : undefined}
      aria-label={
        isOmitted
          ? language === "ja"
            ? `${node.omittedCount}個のASTノードを省略`
            : `${node.omittedCount} AST nodes collapsed`
          : undefined
      }
    >
      {showEvaluationOrder && !isOmitted && (
        <span className="evaluation-step-number">
          {String(node.order).padStart(2, "0")}
          <small>{node.order === 1 ? "first" : "step"}</small>
        </span>
      )}
      {isOmitted ? (
        <div className="ast-node ast-node--omitted">
          {node.role && <span className="node-role">{node.role}</span>}
          <span className="node-kind">collapsed</span>
          <strong aria-hidden="true">…</strong>
          <span className="node-range">{node.omittedCount} nodes</span>
        </div>
      ) : (
        <AstNode node={node.node} role={node.role} />
      )}
      {showEvaluationOrder && !isOmitted && node.associativity && (
        <span className="evaluation-associativity">
          {node.associativity}
          <small>assoc.</small>
        </span>
      )}
      {showEvaluationOrder && !isOmitted && node.isRoot && (
        <span className="evaluation-result">result</span>
      )}
    </div>
  );
}

type OperatorBoardProps = {
  config: OperatorConfig;
  onChange: (config: OperatorConfig) => void;
};

function OperatorBoard({ config, onChange }: OperatorBoardProps) {
  const [draggedOperator, setDraggedOperator] = useState<BinaryOperator | null>(
    null,
  );
  const [activeDropTarget, setActiveDropTarget] = useState<string | null>(null);
  const levels = getPrecedenceLevels(config);
  const associativities: Associativity[] = ["left", "right"];

  const operatorFromEvent = (event: DragEvent) =>
    event.dataTransfer.getData("text/plain") || draggedOperator;

  const prepareDrop = (event: DragEvent, target: string) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setActiveDropTarget(target);
  };

  const dropOnLevel = (
    event: DragEvent,
    precedence: number,
    associativity: Associativity,
  ) => {
    event.preventDefault();
    const operator = operatorFromEvent(event);
    if (operator) {
      onChange(
        moveOperatorToLevel(config, operator, precedence, associativity),
      );
    }
    setActiveDropTarget(null);
    setDraggedOperator(null);
  };

  const dropOnGap = (
    event: DragEvent,
    gapIndex: number,
    associativity: Associativity,
  ) => {
    event.preventDefault();
    const operator = operatorFromEvent(event);
    if (operator) {
      onChange(
        moveOperatorToNewLevel(config, operator, gapIndex, associativity),
      );
    }
    setActiveDropTarget(null);
    setDraggedOperator(null);
  };

  const dropOnDelete = (event: DragEvent) => {
    event.preventDefault();
    const operator = operatorFromEvent(event);
    if (operator) {
      onChange(removeOperator(config, operator));
    }
    setActiveDropTarget(null);
    setDraggedOperator(null);
  };

  const renderGap = (gapIndex: number) => (
    <div className="precedence-gap" key={`gap-${gapIndex}`}>
      <span>new</span>
      {associativities.map((associativity) => {
        const target = `gap:${gapIndex}:${associativity}`;
        return (
          <div
            key={associativity}
            className={`precedence-gap-cell ${activeDropTarget === target ? "is-active" : ""}`}
            aria-label={
              language === "ja"
                ? `新しい優先度の${associativity === "left" ? "左" : "右"}結合へドロップ`
                : `Drop at a new ${associativity}-associative precedence level`
            }
            onDragOver={(event) => prepareDrop(event, target)}
            onDrop={(event) => dropOnGap(event, gapIndex, associativity)}
          >
            <i />
            <small>new level</small>
          </div>
        );
      })}
    </div>
  );

  return (
    <div className={`precedence-board ${draggedOperator ? "is-dragging" : ""}`}>
      <div className="precedence-board-labels" aria-hidden="true">
        <span>priority</span>
        <span>left associative</span>
        <span>right associative</span>
      </div>
      {renderGap(0)}
      {levels.map((precedence, levelIndex) => (
        <div className="precedence-level-group" key={precedence}>
          <div className="precedence-level">
            <strong>{precedence}</strong>
            {associativities.map((associativity) => {
              const target = `level:${precedence}:${associativity}`;
              const definitions = config.filter(
                (definition) =>
                  definition.precedence === precedence &&
                  definition.associativity === associativity,
              );
              return (
                <div
                  key={associativity}
                  className={`precedence-cell ${activeDropTarget === target ? "is-active" : ""}`}
                  aria-label={
                    language === "ja"
                      ? `優先度 ${precedence} の${associativity === "left" ? "左" : "右"}結合`
                      : `${associativity}-associative, precedence ${precedence}`
                  }
                  onDragOver={(event) => prepareDrop(event, target)}
                  onDrop={(event) =>
                    dropOnLevel(event, precedence, associativity)
                  }
                >
                  {definitions.length === 0 && <small>drop</small>}
                  {definitions.map((definition) => (
                    <OperatorChip
                      key={definition.symbol}
                      definition={definition}
                      isDragging={draggedOperator === definition.symbol}
                      onDragStart={(event) => {
                        event.dataTransfer.effectAllowed = "move";
                        event.dataTransfer.setData(
                          "text/plain",
                          definition.symbol,
                        );
                        setDraggedOperator(definition.symbol);
                      }}
                      onDragEnd={() => {
                        setDraggedOperator(null);
                        setActiveDropTarget(null);
                      }}
                    />
                  ))}
                </div>
              );
            })}
          </div>
          {renderGap(levelIndex + 1)}
        </div>
      ))}
      <div
        className={`operator-delete-zone ${activeDropTarget === "delete" ? "is-active" : ""}`}
        aria-label={t("演算子の削除領域")}
        onDragOver={(event) => prepareDrop(event, "delete")}
        onDrop={dropOnDelete}
      >
        <span aria-hidden="true">×</span>
        <strong>Drop to remove</strong>
        <small>{t("演算子をここへドロップして削除")}</small>
      </div>
    </div>
  );
}

type OperatorChipProps = {
  definition: OperatorDefinition;
  isDragging: boolean;
  onDragStart: (event: DragEvent<HTMLDivElement>) => void;
  onDragEnd: () => void;
};

function OperatorChip({
  definition,
  isDragging,
  onDragStart,
  onDragEnd,
}: OperatorChipProps) {
  return (
    <div
      className={`operator-chip ${isDragging ? "is-dragging" : ""}`}
      draggable
      tabIndex={0}
      aria-label={
        language === "ja"
          ? `演算子 ${definition.symbol}。ドラッグして優先度・結合方向を変更、または削除領域へ移動`
          : `Operator ${definition.symbol}. Drag to change precedence or associativity, or delete`
      }
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
    >
      <span aria-hidden="true">⠿</span>
      <code>{definition.symbol}</code>
    </div>
  );
}

type ExecutionInspectorProps = {
  steps: ProgramTraceStep[];
  currentIndex: number;
  initialOperatorConfig: OperatorConfig;
  isAutoRunning: boolean;
  stepDelayMs: number;
  onChange: (index: number) => void;
  onNext: () => void;
  onToggleAutoRun: () => void;
  onStepDelayChange: (delay: number) => void;
  onReset: () => void;
};

function ExecutionInspector({
  steps,
  currentIndex,
  initialOperatorConfig,
  isAutoRunning,
  stepDelayMs,
  onChange,
  onNext,
  onToggleAutoRun,
  onStepDelayChange,
  onReset,
}: ExecutionInspectorProps) {
  const step = steps[currentIndex];
  if (step === undefined) return null;
  const latestStep = steps.at(-1)!;
  const isTerminated =
    latestStep.event === "complete" || latestStep.event === "halt";
  const isAtLatest = currentIndex === steps.length - 1;
  const executionStatus =
    latestStep.event === "complete"
      ? "complete"
      : latestStep.event === "halt"
        ? "halted"
        : "running";
  const initialRules = new Map(
    initialOperatorConfig.map((definition) => [definition.symbol, definition]),
  );
  const rules = [...step.operatorConfig].sort(
    (left, right) =>
      right.precedence - left.precedence ||
      left.symbol.localeCompare(right.symbol),
  );

  return (
    <section className="execution-inspector" aria-label={t("ステップ実行状態")}>
      <header>
        <div>
          <span>
            STEP {String(step.index).padStart(3, "0")} · {executionStatus}
          </span>
          <strong>{runtimeMessage(step.detail)}</strong>
        </div>
        <output>{formatMaybeValue(step.value)}</output>
      </header>

      <div className="execution-transport">
        <button type="button" onClick={onReset}>
          Reset
        </button>
        <button
          type="button"
          onClick={() => onChange(currentIndex - 1)}
          disabled={currentIndex === 0}
          aria-label={t("前のステップ")}
        >
          ←
        </button>
        <input
          type="range"
          min={0}
          max={Math.max(0, steps.length - 1)}
          value={currentIndex}
          onChange={(event) => onChange(Number(event.currentTarget.value))}
          aria-label={t("実行ステップ")}
        />
        <button
          type="button"
          onClick={onNext}
          disabled={isAtLatest && isTerminated}
          aria-label={t("次のステップ")}
        >
          →
        </button>
        <button
          type="button"
          onClick={onToggleAutoRun}
          disabled={isTerminated}
          aria-label={
            isAutoRunning
              ? t("連続ステップ実行を停止")
              : t("連続ステップ実行を開始または再開")
          }
        >
          {isAutoRunning ? "Stop" : latestStep.index === 0 ? "Start" : "Resume"}
        </button>
        <label className="step-delay">
          <span>Delay</span>
          <input
            type="range"
            min={0}
            max={1000}
            step={10}
            value={stepDelayMs}
            onChange={(event) =>
              onStepDelayChange(Number(event.currentTarget.value))
            }
            aria-label={t("ステップ間隔（ミリ秒）")}
          />
          <output>{stepDelayMs} ms</output>
        </label>
      </div>

      <p className="execution-history-note">
        generated through step {latestStep.index}
        {steps[0]!.index > 0
          ? ` · retained ${steps[0]!.index}…${latestStep.index}`
          : ""}
      </p>

      <div className="execution-state-grid">
        <section>
          <h3>Variables</h3>
          {step.environment.length === 0 ? (
            <p className="state-empty">no bindings</p>
          ) : (
            <dl className="variable-state">
              {step.environment.map(([name, value]) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>{formatRuntimeValue(value)}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>

        <section>
          <h3>Streams</h3>
          <div className="stream-state-list">
            {step.streams.map((stream) => (
              <article key={stream.id}>
                <strong>stream {stream.id}</strong>
                <span>consumed {stream.consumed}</span>
                <code>in {formatStreamValues(stream.remaining)}</code>
                <code>out {formatStreamValues(stream.output)}</code>
              </article>
            ))}
          </div>
        </section>

        <section className="operator-state-section">
          <h3>Runtime operators · {step.reparses} rebuilds</h3>
          <div className="operator-state-list">
            {rules.map((rule) => {
              const initial = initialRules.get(rule.symbol);
              const changed =
                initial?.precedence !== rule.precedence ||
                initial?.associativity !== rule.associativity;
              return (
                <div className={changed ? "is-changed" : ""} key={rule.symbol}>
                  <code>{rule.symbol}</code>
                  <span>{rule.precedence}</span>
                  <span>{rule.associativity}</span>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </section>
  );
}

type ExecutionView = {
  session: ProgramExecutionSession | null;
  steps: ProgramTraceStep[];
  currentIndex: number;
};

function createExecutionView(
  session: ProgramExecutionSession | null,
): ExecutionView {
  return {
    session,
    steps: session === null ? [] : [session.initialStep],
    currentIndex: 0,
  };
}

function appendExecutionSteps(
  view: ExecutionView,
  generated: ProgramTraceStep[],
): ExecutionView {
  const combined = [...view.steps, ...generated];
  const steps = combined.slice(-EXECUTION_HISTORY_LIMIT);
  return {
    ...view,
    steps,
    currentIndex: steps.length - 1,
  };
}

export default function App() {
  const allowRecursion = allowsRecursionFromSearch(window.location.search);
  const [source, setSource] = useState("1 + 2 * 3");
  const [stdin, setStdin] = useState("");
  const [executionRevision, setExecutionRevision] = useState(0);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("normal");
  const [editorTab, setEditorTab] = useState<EditorTab>("source");
  const [streamTab, setStreamTab] = useState<StreamTab>(0);
  const [isRunning, setIsRunning] = useState(false);
  const [isAutoStepping, setIsAutoStepping] = useState(false);
  const [stepDelayMs, setStepDelayMs] = useState(DEFAULT_STEP_DELAY_MS);
  const [view, setView] = useState<"tree" | "json">("tree");
  const [showEvaluationOrder, setShowEvaluationOrder] = useState(false);
  const [astDetailDistanceIndex, setAstDetailDistanceIndex] = useState(
    AST_DETAIL_DISTANCES.length - 1,
  );
  const [operatorConfig, setOperatorConfig] = useState<OperatorConfig>(() =>
    cloneOperatorConfig(DEFAULT_OPERATOR_CONFIG),
  );
  const [newOperator, setNewOperator] = useState("");
  const [newOperatorError, setNewOperatorError] = useState<string | null>(null);
  const treeScrollRef = useRef<HTMLDivElement>(null);

  const parsed = useMemo(() => {
    try {
      const ast = parseExpression(source, operatorConfig);
      return { ast, error: null };
    } catch (error) {
      return {
        ast: null,
        error:
          error instanceof ParseError
            ? error
            : new ParseError(t("解析できませんでした"), 0),
      };
    }
  }, [source, operatorConfig]);

  const executionSession = useMemo(() => {
    void executionRevision;
    return parsed.ast === null
      ? null
      : createBrowserProgramSession(source, operatorConfig, stdin, {
          allowRecursion,
        });
  }, [
    allowRecursion,
    executionRevision,
    operatorConfig,
    parsed.ast,
    source,
    stdin,
  ]);
  const [executionView, setExecutionView] = useState<ExecutionView>(() =>
    createExecutionView(null),
  );
  useEffect(
    () => setExecutionView(createExecutionView(executionSession)),
    [executionSession],
  );
  const activeExecutionView =
    executionView.session === executionSession
      ? executionView
      : createExecutionView(executionSession);
  const currentStep =
    activeExecutionView.steps[activeExecutionView.currentIndex] ?? null;
  const displayedAst = currentStep?.ast ?? parsed.ast;
  const displayedOperatorConfig = currentStep?.operatorConfig ?? operatorConfig;
  const astDetailDistance =
    AST_DETAIL_DISTANCES[astDetailDistanceIndex] ?? "infinity";
  const answer = currentStep?.value ?? null;
  const stdout = formatStreamOutput(
    currentStep?.streams.find(({ id }) => id === 1)?.output ?? [],
  );
  const stderr = formatStreamOutput(
    currentStep?.streams.find(({ id }) => id === 2)?.output ?? [],
  );
  const latestExecutionStep = activeExecutionView.steps.at(-1) ?? null;
  const latestExecutionIndex = latestExecutionStep?.index;
  const normalExecutionStatus =
    latestExecutionStep?.event === "complete"
      ? "complete"
      : latestExecutionStep?.event === "halt"
        ? "halted"
        : isRunning
          ? "running"
          : latestExecutionStep?.event === "initial"
            ? "ready"
            : "paused";

  useEffect(() => {
    if (
      executionMode !== "step" ||
      view !== "tree" ||
      currentStep?.node === null ||
      currentStep?.node === undefined
    ) {
      return;
    }

    const container = treeScrollRef.current;
    const activeNode = container?.querySelector<HTMLElement>(
      ".positioned-tree-node.is-active",
    );
    if (container === null || activeNode === undefined || activeNode === null) {
      return;
    }

    const containerRect = container.getBoundingClientRect();
    const nodeRect = activeNode.getBoundingClientRect();
    const left =
      container.scrollLeft +
      nodeRect.left -
      containerRect.left -
      (container.clientWidth - nodeRect.width) / 2;
    const top =
      container.scrollTop +
      nodeRect.top -
      containerRect.top -
      (container.clientHeight - nodeRect.height) / 2;

    const behavior = window.matchMedia("(prefers-reduced-motion: reduce)")
      .matches
      ? "auto"
      : "smooth";

    container.scrollTo({
      left: Math.max(
        0,
        Math.min(left, container.scrollWidth - container.clientWidth),
      ),
      top: Math.max(
        0,
        Math.min(top, container.scrollHeight - container.clientHeight),
      ),
      behavior,
    });

    if (container.scrollHeight <= container.clientHeight + 1) {
      window.scrollTo({
        top: Math.max(
          0,
          window.scrollY +
            nodeRect.top -
            (window.innerHeight - nodeRect.height) / 2,
        ),
        behavior,
      });
    }
  }, [
    astDetailDistance,
    currentStep,
    executionMode,
    showEvaluationOrder,
    view,
  ]);

  useEffect(() => {
    setIsRunning(false);
    setIsAutoStepping(false);
  }, [source, stdin, operatorConfig]);

  useEffect(() => {
    if (executionMode !== "normal" || !isRunning || executionSession === null) {
      return;
    }

    const timer = window.setTimeout(() => {
      const generated: ProgramTraceStep[] = [];
      let terminated = false;
      for (let count = 0; count < NORMAL_EXECUTION_BATCH_SIZE; count += 1) {
        const nextStep = executionSession.next();
        if (nextStep === null) {
          terminated = true;
          break;
        }
        generated.push(nextStep);
        if (nextStep.event === "complete" || nextStep.event === "halt") {
          terminated = true;
          break;
        }
      }
      if (generated.length > 0) {
        setExecutionView((current) => {
          const base =
            current.session === executionSession
              ? current
              : createExecutionView(executionSession);
          return appendExecutionSteps(base, generated);
        });
      }
      if (terminated) setIsRunning(false);
    }, 0);

    return () => window.clearTimeout(timer);
  }, [latestExecutionIndex, executionMode, executionSession, isRunning]);

  useEffect(() => {
    if (
      executionMode !== "step" ||
      !isAutoStepping ||
      executionSession === null
    ) {
      return;
    }

    if (
      latestExecutionStep?.event === "complete" ||
      latestExecutionStep?.event === "halt"
    ) {
      setIsAutoStepping(false);
      return;
    }

    const timer = window.setTimeout(() => {
      const nextStep = executionSession.next();
      if (nextStep === null) {
        setIsAutoStepping(false);
        return;
      }
      setExecutionView((current) => {
        const base =
          current.session === executionSession
            ? current
            : createExecutionView(executionSession);
        return appendExecutionSteps(base, [nextStep]);
      });
      if (nextStep.event === "complete" || nextStep.event === "halt") {
        setIsAutoStepping(false);
      }
    }, stepDelayMs);

    return () => window.clearTimeout(timer);
  }, [
    executionMode,
    executionSession,
    isAutoStepping,
    latestExecutionIndex,
    latestExecutionStep?.event,
    stepDelayMs,
  ]);

  const changeExecutionStep = (index: number) => {
    setIsAutoStepping(false);
    setExecutionView({
      ...activeExecutionView,
      currentIndex: Math.max(
        0,
        Math.min(index, activeExecutionView.steps.length - 1),
      ),
    });
  };

  const advanceExecution = () => {
    setIsAutoStepping(false);
    if (
      activeExecutionView.currentIndex <
      activeExecutionView.steps.length - 1
    ) {
      changeExecutionStep(activeExecutionView.currentIndex + 1);
      return;
    }
    const nextStep = executionSession?.next() ?? null;
    if (nextStep !== null) {
      setExecutionView(appendExecutionSteps(activeExecutionView, [nextStep]));
    }
  };

  const toggleAutoStepping = () => {
    if (isAutoStepping) {
      setIsAutoStepping(false);
      return;
    }
    setExecutionView({
      ...activeExecutionView,
      currentIndex: Math.max(0, activeExecutionView.steps.length - 1),
    });
    setIsAutoStepping(true);
  };

  const changeStepDelay = (delay: number) => {
    setStepDelayMs(Math.max(0, Math.min(1000, Math.round(delay))));
  };

  const changeExecutionMode = (mode: ExecutionMode) => {
    setExecutionMode(mode);
    setIsRunning(false);
    setIsAutoStepping(false);
    if (mode === "normal") setShowEvaluationOrder(false);
  };

  const runNormally = () => {
    setIsAutoStepping(false);
    setExecutionRevision((revision) => revision + 1);
    setIsRunning(true);
  };

  return (
    <main className="app-shell">
      <SiteHeader active="playground" title="Opelang Playground" />

      <section
        className="workbench"
        id="runtime"
        aria-label={t("opelang実行環境")}
      >
        <div className="editor-pane">
          <div className="pane-heading">
            <div>
              <h2>Source</h2>
              <p>{t("プログラムと演算子規則")}</p>
            </div>
          </div>

          <div
            className="pane-tabs"
            role="tablist"
            aria-label={t("ソース設定")}
          >
            <button
              type="button"
              role="tab"
              id="source-tab"
              aria-controls="source-panel"
              aria-selected={editorTab === "source"}
              className={editorTab === "source" ? "is-active" : ""}
              onClick={() => setEditorTab("source")}
            >
              program.ope
            </button>
            <button
              type="button"
              role="tab"
              id="operators-tab"
              aria-controls="operators-panel"
              aria-selected={editorTab === "operators"}
              className={editorTab === "operators" ? "is-active" : ""}
              onClick={() => setEditorTab("operators")}
            >
              Operator precedence
            </button>
          </div>

          <div
            className="source-tab-panel"
            id="source-panel"
            role="tabpanel"
            aria-labelledby="source-tab"
            hidden={editorTab !== "source"}
          >
            <label htmlFor="expression">source code</label>
            <div
              className={`expression-box ${parsed.error ? "expression-box--error" : ""}`}
            >
              <span className="prompt" aria-hidden="true">
                ›
              </span>
              <textarea
                id="expression"
                value={source}
                onChange={(event) => setSource(event.target.value)}
                spellCheck={false}
                autoCapitalize="off"
                autoComplete="off"
                aria-describedby={parsed.error ? "parse-error" : "parse-help"}
              />
            </div>

            {parsed.error ? (
              <div
                className="parse-message parse-message--error"
                id="parse-error"
                role="alert"
              >
                <span>Syntax error · {parsed.error.position}</span>
                <strong>{runtimeMessage(parsed.error.message)}</strong>
                <div className="error-source" aria-hidden="true">
                  <code>{source || " "}</code>
                  <span style={{ marginLeft: `${parsed.error.position}ch` }}>
                    ^
                  </span>
                </div>
              </div>
            ) : (
              <div
                className="parse-message parse-message--ready"
                id="parse-help"
              >
                <span>Syntax</span>
                <strong>Ready</strong>
              </div>
            )}

            <div className="examples">
              <span>Samples</span>
              <div>
                {examples.map((example) => (
                  <button
                    type="button"
                    key={example.label}
                    title={example.source}
                    onClick={() => {
                      setSource(example.source);
                      if (example.stdin !== undefined) {
                        setStdin((current) => current || example.stdin);
                        setStreamTab(0);
                      }
                    }}
                  >
                    {t(example.label)}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <section
            className="operator-rules"
            id="operators-panel"
            role="tabpanel"
            aria-labelledby="operators-tab"
            hidden={editorTab !== "operators"}
          >
            <div className="operator-rules-heading">
              <div>
                <h3 id="operator-rules-title">Operator rules</h3>
                <p>{t("上ほど高優先度。左右のカラムが結合方向です")}</p>
                <p>
                  <a href={localizedHref("/document/operators")}>
                    {t("演算子のドキュメント")}
                  </a>
                </p>
              </div>
              <div className="operator-rules-actions">
                <button
                  type="button"
                  title={t("現在の順序を保ったまま、優先度を10刻みに整列")}
                  onClick={() =>
                    setOperatorConfig((config) =>
                      normalizeOperatorPrecedence(config),
                    )
                  }
                >
                  10-step
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setOperatorConfig(
                      cloneOperatorConfig(DEFAULT_OPERATOR_CONFIG),
                    )
                  }
                >
                  Reset
                </button>
              </div>
            </div>
            <OperatorBoard
              config={operatorConfig}
              onChange={setOperatorConfig}
            />
            <details className="standard-operators">
              <summary>Standard operators</summary>
              <dl>
                <div>
                  <dt>a @ b</dt>
                  <dd>{t("配列 a の index b を返す。代入先にも使用可能")}</dd>
                </div>
                <div>
                  <dt>value # count</dt>
                  <dd>{t("値または配列を count 回繰り返す")}</dd>
                </div>
                <div>
                  <dt>a , b</dt>
                  <dd>{t("a と b を1段の配列へ連結する")}</dd>
                </div>
                <div>
                  <dt>stream read count / ?</dt>
                  <dd>{t("最大 count 要素を読み、配列を返す")}</dd>
                </div>
                <div>
                  <dt>stream write value / !</dt>
                  <dd>{t("値を書き、実際に書いた要素数を返す")}</dd>
                </div>
                <div>
                  <dt>a &amp;&amp; b / a || b</dt>
                  <dd>{t("左辺に応じて右辺を短絡評価する")}</dd>
                </div>
                <div>
                  <dt>condition throw value / ^!</dt>
                  <dd>
                    {t("非ゼロなら value を例外として送出し、0ならunitを返す")}
                  </dd>
                </div>
                <div>
                  <dt>protected catch fallback / !?</dt>
                  <dd>{t("例外時だけ反対側を評価してその結果を返す")}</dd>
                </div>
                <div>
                  <dt>target !?&lt;- protected / protected -&gt;!? target</dt>
                  <dd>
                    {t(
                      "例外ならpayloadをtargetへ代入して返し、正常値なら代入せず返す",
                    )}
                  </dd>
                </div>
                <div>
                  <dt>
                    {
                      "[body]{a x b [names]}>(priority) / [body]<{a x b [names]}(priority)"
                    }
                  </dt>
                  <dd>
                    {t(
                      "優先度・結合方向・本体を持つ二項演算子を定義。本体内の定義は呼び出しローカル",
                    )}
                  </dd>
                </div>
                <div>
                  <dt>&lt;&lt; / &gt;&gt; / &gt;&gt;&gt;</dt>
                  <dd>
                    {t("32-bit 左シフト・算術右シフト・ゼロ埋め右シフト")}
                  </dd>
                </div>
                <div>
                  <dt>rol / ror</dt>
                  <dd>{t("32-bit 左ローテート・右ローテート")}</dd>
                </div>
                <div>
                  <dt>&amp; / | / ^</dt>
                  <dd>32-bit AND・OR・XOR</dd>
                </div>
                <div>
                  <dt>a &lt;- b</dt>
                  <dd>{t("a に b を代入し、b を返す")}</dd>
                </div>
                <div>
                  <dt>a -&gt; b</dt>
                  <dd>{t("b に a を代入し、a を返す")}</dd>
                </div>
                <div>
                  <dt>a op&lt;- b / a -&gt;op b</dt>
                  <dd>
                    {t("矢印側の識別子を op の結果で更新し、更新後の値を返す")}
                  </dd>
                </div>
                <div>
                  <dt>{"a { x } b"}</dt>
                  <dd>{t("a が 0 なら演算子 x の優先度を b に変更")}</dd>
                </div>
                <div>
                  <dt>{"a { x }> b / a <{ x } b"}</dt>
                  <dd>
                    {t(
                      "a が 0 なら演算子 x を左結合／右結合に変更。本体内では呼び出しローカル",
                    )}
                  </dd>
                </div>
                <div>
                  <dt>a ; b</dt>
                  <dd>{t("左結合は b、右結合は a を返す")}</dd>
                </div>
              </dl>
            </details>
            <form
              className="add-operator"
              onSubmit={(event) => {
                event.preventDefault();
                const symbol = newOperator.trim();
                const symbolError = validateOperatorSymbol(symbol);
                if (symbolError !== null) {
                  setNewOperatorError(symbolError);
                  return;
                }
                if (
                  operatorConfig.some(
                    (definition) => definition.symbol === symbol,
                  )
                ) {
                  setNewOperatorError(`演算子「${symbol}」は定義済みです`);
                  return;
                }
                setOperatorConfig((current) => [
                  ...current,
                  { symbol, precedence: 10, associativity: "left" },
                ]);
                setNewOperator("");
                setNewOperatorError(null);
              }}
            >
              <label htmlFor="new-operator">New operator</label>
              <div>
                <input
                  id="new-operator"
                  value={newOperator}
                  onChange={(event) => {
                    setNewOperator(event.currentTarget.value);
                    setNewOperatorError(null);
                  }}
                  placeholder={t("例: @ / %%")}
                  spellCheck={false}
                  autoComplete="off"
                  aria-invalid={newOperatorError !== null}
                  aria-describedby={
                    newOperatorError ? "new-operator-error" : undefined
                  }
                />
                <button type="submit">Add</button>
              </div>
              {newOperatorError && (
                <p id="new-operator-error" role="alert">
                  {runtimeMessage(newOperatorError)}
                </p>
              )}
              <small>
                {t(
                  "空白と括弧（()、[]、{}）は使用できません。数字から始めることもできません。",
                )}
              </small>
            </form>
          </section>

          <details className="grammar" hidden={editorTab !== "operators"}>
            <summary>Grammar</summary>
            <pre>{`expression → binary(-∞)
binary(p)  → unary (OP binary(next_priority))*
unary      → ("+" | "-") unary | primary
primary    → IDENTIFIER | NUMBER | "(" expression ")"

OP = longest configured symbol
comment    = "(*" (text | comment)* "*)"
dynamic OP = "{" OP "}" | "{" OP "}>" | "<{" OP "}"
next_priority = priority + 1  (* left *)
next_priority = priority      (* right *)`}</pre>
          </details>
        </div>

        <div className="tree-pane">
          <div className="pane-heading pane-heading--tree">
            <div>
              <h2>Execution &amp; steps</h2>
              <p>
                {displayedAst
                  ? `${countNodes(displayedAst)} AST nodes${executionMode === "step" && currentStep?.reparses ? ` · ${currentStep.reparses} rebuilds` : ""}`
                  : "Waiting for valid syntax"}
              </p>
            </div>
            <div className="tree-controls">
              <div
                className="execution-mode-switch"
                aria-label={t("実行モード")}
              >
                <button
                  type="button"
                  className={executionMode === "normal" ? "is-active" : ""}
                  onClick={() => changeExecutionMode("normal")}
                  aria-pressed={executionMode === "normal"}
                >
                  Run
                </button>
                <button
                  type="button"
                  className={executionMode === "step" ? "is-active" : ""}
                  onClick={() => changeExecutionMode("step")}
                  aria-pressed={executionMode === "step"}
                >
                  Step
                </button>
              </div>
              <div className="view-switch" aria-label={t("表示形式")}>
                <button
                  type="button"
                  className={view === "tree" ? "is-active" : ""}
                  onClick={() => setView("tree")}
                  aria-pressed={view === "tree"}
                >
                  Tree
                </button>
                <button
                  type="button"
                  className={view === "json" ? "is-active" : ""}
                  onClick={() => setView("json")}
                  aria-pressed={view === "json"}
                >
                  JSON
                </button>
              </div>
            </div>
          </div>

          {executionMode === "normal" && (
            <div className="normal-execution-controls normal-execution-controls--tree">
              <button
                type="button"
                onClick={isRunning ? () => setIsRunning(false) : runNormally}
                disabled={parsed.ast === null}
              >
                {isRunning ? "Stop" : "Run program"}
              </button>
              <span className={`status-${normalExecutionStatus}`}>
                {normalExecutionStatus === "halted"
                  ? runtimeMessage(
                      latestExecutionStep?.detail ?? normalExecutionStatus,
                    )
                  : normalExecutionStatus}
              </span>
              <div className="program-result">
                <span>Program result</span>
                <output
                  title={
                    answer === null
                      ? t("実行結果はまだありません")
                      : formatRuntimeValue(answer)
                  }
                >
                  {answer === null ? "—" : formatRuntimeValue(answer)}
                </output>
              </div>
            </div>
          )}

          {executionMode === "step" && activeExecutionView.steps.length > 0 && (
            <ExecutionInspector
              steps={activeExecutionView.steps}
              currentIndex={activeExecutionView.currentIndex}
              initialOperatorConfig={operatorConfig}
              isAutoRunning={isAutoStepping}
              stepDelayMs={stepDelayMs}
              onChange={changeExecutionStep}
              onNext={advanceExecution}
              onToggleAutoRun={toggleAutoStepping}
              onStepDelayChange={changeStepDelay}
              onReset={() => {
                setIsAutoStepping(false);
                setExecutionRevision((revision) => revision + 1);
              }}
            />
          )}

          {view === "tree" && (
            <div className="evaluation-options">
              <span>Tree layout</span>
              <div className="ast-detail-control">
                <span>Detail radius</span>
                <div>
                  <input
                    type="range"
                    min={0}
                    max={AST_DETAIL_DISTANCES.length - 1}
                    step={1}
                    value={astDetailDistanceIndex}
                    onChange={(event) =>
                      setAstDetailDistanceIndex(
                        Number(event.currentTarget.value),
                      )
                    }
                    aria-label={t("AST詳細表示範囲")}
                    aria-valuetext={
                      astDetailDistance === "infinity"
                        ? t("省略なし")
                        : language === "ja"
                          ? `${astDetailDistance}近傍`
                          : `${astDetailDistance} hops`
                    }
                  />
                  <span className="ast-detail-marks">
                    {AST_DETAIL_DISTANCES.map((distance, index) => (
                      <button
                        type="button"
                        className={
                          index === astDetailDistanceIndex ? "is-active" : ""
                        }
                        key={distance}
                        onClick={() => setAstDetailDistanceIndex(index)}
                        aria-label={`${t("AST詳細表示範囲")}: ${distance === "infinity" ? t("省略なし") : language === "ja" ? `${distance}近傍` : `${distance} hops`}`}
                      >
                        {distance === "infinity" ? t("なし") : distance}
                      </button>
                    ))}
                  </span>
                </div>
                <output>
                  {astDetailDistance === "infinity"
                    ? t("省略なし")
                    : language === "ja"
                      ? `${astDetailDistance}近傍`
                      : `${astDetailDistance} hops`}
                </output>
              </div>
              {executionMode === "step" && (
                <label className="evaluation-toggle">
                  <span>Eval order</span>
                  <input
                    type="checkbox"
                    role="switch"
                    checked={showEvaluationOrder}
                    onChange={(event) =>
                      setShowEvaluationOrder(event.currentTarget.checked)
                    }
                  />
                  <i aria-hidden="true" />
                </label>
              )}
            </div>
          )}

          <div className="visualization" aria-live="polite">
            {displayedAst ? (
              view === "tree" ? (
                <div
                  className={`tree-scroll ${showEvaluationOrder ? "tree-scroll--evaluation" : ""}`}
                  ref={treeScrollRef}
                >
                  <PositionedTree
                    root={displayedAst}
                    operatorConfig={displayedOperatorConfig}
                    showEvaluationOrder={showEvaluationOrder}
                    activeNode={
                      executionMode === "step" ? currentStep?.node : null
                    }
                    detailDistance={astDetailDistance}
                  />
                </div>
              ) : (
                <textarea
                  className="json-view"
                  value={JSON.stringify(displayedAst, null, 2)}
                  aria-label={t(
                    "AST JSON。フォーカス中は全選択でJSON全体を選択できます",
                  )}
                  readOnly
                  spellCheck={false}
                />
              )
            ) : (
              <div className="empty-tree">
                <span aria-hidden="true">∅</span>
                <p>{t("有効な式になると、ここに構文木が現れます。")}</p>
              </div>
            )}
          </div>

          <div className="legend" aria-label={t("凡例")}>
            <span>
              <i className="legend-dot legend-dot--operator" /> binary
            </span>
            <span>
              <i className="legend-dot legend-dot--unary" /> unary
            </span>
            <span>
              <i className="legend-dot legend-dot--number" /> number
            </span>
            <span>
              <i className="legend-dot legend-dot--identifier" /> identifier
            </span>
            <span className="legend-range">0…5 = source range</span>
          </div>
        </div>

        <section className="io-pane" aria-labelledby="streams-title">
          <div className="io-heading">
            <div>
              <h2 id="streams-title">Standard streams</h2>
              <p>{t("入力とプログラムの出力")}</p>
            </div>
          </div>
          <div
            className="stream-tabs"
            role="tablist"
            aria-label={t("標準ストリーム")}
          >
            {(
              [
                [0, "stdin"],
                [1, "stdout"],
                [2, "stderr"],
              ] as const
            ).map(([id, label]) => (
              <button
                type="button"
                role="tab"
                key={id}
                id={`stream-${id}-tab`}
                aria-controls={`stream-${id}-panel`}
                aria-selected={streamTab === id}
                className={streamTab === id ? "is-active" : ""}
                onClick={() => setStreamTab(id)}
              >
                <strong>{id}</strong>
                <span>{label}</span>
              </button>
            ))}
          </div>
          <div className="stream-panels">
            <label
              id="stream-0-panel"
              role="tabpanel"
              aria-labelledby="stream-0-tab"
              hidden={streamTab !== 0}
            >
              <span>stream 0 · editable input</span>
              <textarea
                value={stdin}
                onChange={(event) => setStdin(event.currentTarget.value)}
                placeholder={t("標準入力として渡すテキスト")}
                spellCheck={false}
              />
            </label>
            <label
              id="stream-1-panel"
              role="tabpanel"
              aria-labelledby="stream-1-tab"
              hidden={streamTab !== 1}
            >
              <span>stream 1 · program output</span>
              <textarea value={stdout} placeholder={t("標準出力")} readOnly />
            </label>
            <label
              id="stream-2-panel"
              role="tabpanel"
              aria-labelledby="stream-2-tab"
              hidden={streamTab !== 2}
            >
              <span>stream 2 · error output</span>
              <textarea
                value={stderr}
                placeholder={t("標準エラー出力")}
                readOnly
              />
            </label>
          </div>
        </section>
      </section>
    </main>
  );
}

function countNodes(node: ExpressionNode): number {
  if (
    node.type === "NumberLiteral" ||
    node.type === "Identifier" ||
    node.type === "OperatorReference"
  ) {
    return 1;
  }
  if (node.type === "UnaryExpression") return 1 + countNodes(node.argument);
  if (node.type === "DynamicOperatorExpression") {
    return (
      1 +
      countNodes(node.left) +
      countNodes(node.target) +
      countNodes(node.right)
    );
  }
  if (node.type === "OperatorDefinitionExpression") {
    return (
      1 +
      countNodes(node.precedence) +
      countNodes(node.target) +
      countNodes(node.body)
    );
  }
  return 1 + countNodes(node.left) + countNodes(node.right);
}

function cloneOperatorConfig(config: OperatorConfig): OperatorConfig {
  return config.map((definition) => ({ ...definition }));
}

function formatRuntimeValue(value: RuntimeValue): string {
  if (typeof value === "number") return String(value);
  if (isUnitValue(value)) return "()";
  if (isRuntimeException(value)) {
    return `exception(${formatRuntimeValue(value.value)})`;
  }

  const preview = value
    .slice(0, 6)
    .map((item) => (Array.isArray(item) ? "[…]" : formatRuntimeValue(item)));
  const remainder = value.length > preview.length ? ", …" : "";
  return `[${preview.join(", ")}${remainder}] · ${value.length} items`;
}

function formatMaybeValue(value: RuntimeValue | null): string {
  return value === null ? "—" : formatRuntimeValue(value);
}

function formatStreamOutput(values: RuntimeValue[]): string {
  const bytes = flattenRuntimeValues(values).map((value) => value & 0xff);
  return new TextDecoder().decode(Uint8Array.from(bytes));
}

function formatStreamValues(values: RuntimeValue[]): string {
  const bytes = flattenRuntimeValues(values).map((value) => value & 0xff);
  if (bytes.length === 0) return "[]";
  const text = new TextDecoder()
    .decode(Uint8Array.from(bytes))
    .replaceAll("\n", "\\n")
    .replaceAll("\r", "\\r")
    .replaceAll("\t", "\\t");
  return `[${bytes.join(", ")}] “${text}”`;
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
