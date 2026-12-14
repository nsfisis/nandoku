import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  evaluateProgram,
  type EvaluationIO,
  type RuntimeValue,
} from "./parser";

type SampleExpectation = {
  file: string;
  value: RuntimeValue | null;
};

const valueSamples: SampleExpectation[] = [
  { file: "01-variables.ope", value: 69.8 },
  { file: "02-swap.ope", value: 73 },
  { file: "03-array-update.ope", value: [1, 2, 30, 4] },
  { file: "04-bit-pack.ope", value: 16_744_512 },
  { file: "07-short-circuit.ope", value: 0 },
  { file: "08-catch.ope", value: 0 },
  { file: "09-catch-bind.ope", value: 404 },
  { file: "10-pair-operator.ope", value: 37 },
  { file: "11-counted-operator.ope", value: [25, 19, 2] },
  { file: "15-evaluation-failure.ope", value: null },
];

describe("commented sample programs", () => {
  for (const sample of valueSamples) {
    it(`executes ${sample.file}`, () => {
      const result = evaluateProgram(readSample(sample.file));

      expect(result.completed).toBe(true);
      expect(result.value).toEqual(sample.value);
    });
  }

  it("copies up to eight input bytes", () => {
    const streams = createStreams([111, 112, 101, 108, 97, 110, 103, 33, 63]);
    const result = evaluateProgram(
      readSample("05-copy-eight.ope"),
      undefined,
      undefined,
      streams.io,
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(8);
    expect(streams.output.get(1)).toEqual([
      111, 112, 101, 108, 97, 110, 103, 33,
    ]);
  });

  it("writes ERROR and a newline to stderr", () => {
    const streams = createStreams([]);
    const result = evaluateProgram(
      readSample("06-stderr.ope"),
      undefined,
      undefined,
      streams.io,
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(6);
    expect(streams.output.get(2)).toEqual([69, 82, 82, 79, 82, 10]);
  });

  it("echoes input one byte at a time until EOF", () => {
    const input = [111, 112, 101, 108, 97, 110, 103];
    const streams = createStreams(input);
    const result = evaluateProgram(
      readSample("echo.ope"),
      undefined,
      undefined,
      streams.io,
    );

    expect(result.completed).toBe(true);
    expect(result.value).toBe(0);
    expect(result.reparses).toBe(17);
    expect(streams.output.get(1)).toEqual(input);
  });

  it.each([
    { input: "48 18\n", output: "6\n" },
    { input: "1071 462\n", output: "21\n" },
    { input: "13 13", output: "13\n" },
    { input: "0 5", output: "5\n" },
  ])(
    "parses natural numbers and prints their GCD: $input",
    ({ input, output }) => {
      const inputBytes = [...new TextEncoder().encode(input)];
      const streams = createStreams(inputBytes);
      const result = evaluateProgram(
        readSample("13-gcd.ope"),
        undefined,
        undefined,
        streams.io,
      );

      expect(result.completed).toBe(true);
      expect(result.value).toBe(output.length);
      expect(streams.output.get(1)).toEqual([
        ...new TextEncoder().encode(output),
      ]);
    },
  );

  it("reproduces the complete quine source on stdout", () => {
    const source = readSample("14-quine.ope");
    const streams = createStreams([]);
    const result = evaluateProgram(source, undefined, undefined, streams.io);

    expect(result.completed).toBe(true);
    expect(streams.output.get(1)).toEqual([
      ...new TextEncoder().encode(source),
    ]);
  });
});

function readSample(file: string): string {
  return readFileSync(new URL(`../examples/${file}`, import.meta.url), "utf8");
}

function createStreams(input: RuntimeValue[]) {
  const unread = [...input];
  const output = new Map<number, RuntimeValue[]>();
  const io: EvaluationIO = {
    read(stream, count) {
      if (stream !== 0) return null;
      return unread.splice(0, count);
    },
    write(stream, value) {
      const items = Array.isArray(value) ? value : [value];
      output.set(stream, [...(output.get(stream) ?? []), ...items]);
      return items.length;
    },
  };
  return { io, output };
}
