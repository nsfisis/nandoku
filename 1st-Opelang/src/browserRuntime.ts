import {
  createProgramExecutionSession,
  type EvaluationIO,
  type OperatorConfig,
  type ProgramExecutionSession,
  type ProgramStreamSnapshot,
  type RuntimeValue,
} from "./parser";

export function createBrowserProgramSession(
  source: string,
  operatorConfig: OperatorConfig,
  stdin: string,
  options: { allowRecursion?: boolean } = {},
): ProgramExecutionSession {
  const streams = new BrowserStreams([...new TextEncoder().encode(stdin)]);
  return createProgramExecutionSession(
    source,
    operatorConfig,
    new Map(),
    streams.io,
    {
      allowRecursion: options.allowRecursion,
      snapshotStreams: () => streams.snapshot(),
    },
  );
}

export function allowsRecursionFromSearch(search: string): boolean {
  return new URLSearchParams(search).get("allowRecursion") === "1";
}

class BrowserStreams {
  private readonly input: number[];
  private inputCursor = 0;
  private readonly output = new Map<number, RuntimeValue[]>();

  constructor(input: number[]) {
    this.input = input;
  }

  readonly io: EvaluationIO = {
    read: (stream, count) => {
      if (stream !== 0) return [];
      const result = this.input.slice(
        this.inputCursor,
        this.inputCursor + count,
      );
      this.inputCursor += result.length;
      return result;
    },
    write: (stream, value) => {
      const values = Array.isArray(value) ? value : [value];
      const output = this.output.get(stream) ?? [];
      output.push(...values);
      this.output.set(stream, output);
      return values.length;
    },
  };

  snapshot(): ProgramStreamSnapshot[] {
    const streamIds = new Set([0, 1, ...this.output.keys()]);
    return [...streamIds]
      .sort((left, right) => left - right)
      .map((id) => ({
        id,
        consumed: id === 0 ? this.inputCursor : 0,
        remaining: id === 0 ? this.input.slice(this.inputCursor) : [],
        output: [...(this.output.get(id) ?? [])],
      }));
  }
}
