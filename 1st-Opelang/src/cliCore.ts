import {
  DEFAULT_OPERATOR_CONFIG,
  isRuntimeException,
  isUnitValue,
  ParseError,
  traceProgram,
  type EvaluationIO,
  type ProgramStreamSnapshot,
  type RuntimeValue,
} from "./parser.js";

export type CliHost = {
  readTextFile: (path: string) => string;
  readStdin: () => number[];
  writeStdout: (value: string | number[]) => void;
  writeStderr: (value: string | number[]) => void;
};

export function runCli(args: string[], host: CliHost): number {
  const options = parseArguments(args);
  if (options.kind === "help") {
    host.writeStdout(`${usage()}\n`);
    return 0;
  }
  if (options.kind === "error") {
    host.writeStderr(`${options.message}\n\n${usage()}\n`);
    return 2;
  }

  try {
    const source = host.readTextFile(options.file);
    const streams = new CliStreams(host.readStdin());
    const trace = traceProgram(
      source,
      DEFAULT_OPERATOR_CONFIG,
      new Map(),
      streams.io,
      {
        maxSteps: options.maxSteps,
        allowRecursion: options.allowRecursion,
        snapshotStreams: () => streams.snapshot(),
      },
    );

    streams.flush(host);
    if (options.trace) {
      for (const step of trace.steps) {
        const variables = step.environment
          .map(([name, value]) => `${name}=${formatValue(value)}`)
          .join(", ");
        host.writeStderr(
          `[${String(step.index).padStart(4, "0")}] ${step.event} ${step.detail}` +
            `${variables ? ` | ${variables}` : ""}\n`,
        );
      }
    }
    if (!trace.completed) {
      const haltDetail = trace.steps.at(-1)?.detail;
      host.writeStderr(`opelang: ${haltDetail ?? "execution limit reached"}\n`);
      return 1;
    }
    if (options.printResult) {
      host.writeStdout(`${formatValue(trace.value)}\n`);
    }
    return 0;
  } catch (error) {
    if (error instanceof ParseError) {
      let source = "";
      try {
        source = host.readTextFile(options.file);
      } catch {
        // The original error remains more useful.
      }
      const { line, column } = sourcePosition(source, error.position);
      host.writeStderr(`${options.file}:${line}:${column}: ${error.message}\n`);
      return 1;
    }
    host.writeStderr(
      `opelang: ${error instanceof Error ? error.message : String(error)}\n`,
    );
    return 1;
  }
}

type ParsedArguments =
  | { kind: "help" }
  | { kind: "error"; message: string }
  | {
      kind: "run";
      file: string;
      trace: boolean;
      printResult: boolean;
      maxSteps: number;
      allowRecursion: boolean;
    };

function parseArguments(args: string[]): ParsedArguments {
  let trace = false;
  let printResult = false;
  let maxSteps = 100_000;
  let allowRecursion = false;
  const files: string[] = [];

  for (let index = 0; index < args.length; index += 1) {
    const argument = args[index]!;
    if (argument === "--help" || argument === "-h") return { kind: "help" };
    if (argument === "--trace") {
      trace = true;
      continue;
    }
    if (argument === "--print-result") {
      printResult = true;
      continue;
    }
    if (argument === "--allow-recursion") {
      allowRecursion = true;
      continue;
    }
    if (argument === "--max-steps") {
      const raw = args[index + 1];
      const parsed = raw === undefined ? Number.NaN : Number(raw);
      if (!Number.isInteger(parsed) || parsed <= 0) {
        return {
          kind: "error",
          message: "--max-steps requires a positive integer",
        };
      }
      maxSteps = parsed;
      index += 1;
      continue;
    }
    if (argument.startsWith("-")) {
      return { kind: "error", message: `unknown option: ${argument}` };
    }
    files.push(argument);
  }

  if (files.length !== 1) {
    return { kind: "error", message: "exactly one .ope file is required" };
  }
  const file = files[0]!;
  if (!file.toLowerCase().endsWith(".ope")) {
    return { kind: "error", message: `not an .ope file: ${file}` };
  }
  return {
    kind: "run",
    file,
    trace,
    printResult,
    maxSteps,
    allowRecursion,
  };
}

class CliStreams {
  private readonly input: number[];
  private inputCursor = 0;
  private readonly output = new Map<number, RuntimeValue[]>();

  constructor(input: number[]) {
    this.input = [...input];
  }

  readonly io: EvaluationIO = {
    read: (stream, count) => {
      if (stream !== 0) return [];
      const items = this.input.slice(
        this.inputCursor,
        this.inputCursor + count,
      );
      this.inputCursor += items.length;
      return items;
    },
    write: (stream, value) => {
      const items = Array.isArray(value) ? value : [value];
      const target = this.output.get(stream) ?? [];
      target.push(...items);
      this.output.set(stream, target);
      return items.length;
    },
  };

  snapshot(): ProgramStreamSnapshot[] {
    const ids = new Set([0, 1, 2, ...this.output.keys()]);
    return [...ids]
      .sort((left, right) => left - right)
      .map((id) => ({
        id,
        consumed: id === 0 ? this.inputCursor : 0,
        remaining: id === 0 ? this.input.slice(this.inputCursor) : [],
        output: [...(this.output.get(id) ?? [])],
      }));
  }

  flush(host: CliHost) {
    host.writeStdout(toBytes(this.output.get(1) ?? []));
    host.writeStderr(toBytes(this.output.get(2) ?? []));
  }
}

function toBytes(values: RuntimeValue[]): number[] {
  return values.flatMap((value) =>
    typeof value === "number"
      ? [Math.trunc(value) & 0xff]
      : Array.isArray(value)
        ? toBytes(value)
        : [],
  );
}

function sourcePosition(source: string, position: number) {
  const before = source.slice(0, position);
  const lines = before.split("\n");
  return { line: lines.length, column: (lines.at(-1)?.length ?? 0) + 1 };
}

function formatValue(value: RuntimeValue | null): string {
  if (value === null) return "—";
  if (typeof value === "number") return String(value);
  if (isUnitValue(value)) return "()";
  if (isRuntimeException(value)) {
    return `exception(${formatValue(value.value)})`;
  }
  return `[${value.map(formatValue).join(", ")}]`;
}

function usage() {
  return `Usage: opelang [options] <program.ope>

Options:
  --trace            print every evaluation step to stderr
  --print-result     print the final expression value to stdout
  --max-steps <n>    stop after n evaluation steps (default: 100000)
  -h, --help         show this help`;
}
