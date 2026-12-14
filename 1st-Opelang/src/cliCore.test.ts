import { describe, expect, it } from "vitest";
import { runCli, type CliHost } from "./cliCore";

describe("opelang CLI", () => {
  it("executes files containing nested comments", () => {
    const host = createHost(
      `(* explain the program
          (* comments may be nested *)
        *)
        value <- 40 ;
        value + 2 (* final result *)`,
      [],
    );

    expect(runCli(["--print-result", "commented.ope"], host)).toBe(0);
    expect(host.stdoutText).toBe("42\n");
    expect(host.stderrText).toBe("");
  });

  it("executes a .ope file with standard input and output streams", () => {
    const host = createHost("a <- (0 ? 1) @ 0 ; 1 ! (a # 1)", [65]);

    expect(runCli(["echo.ope"], host)).toBe(0);
    expect(host.stdoutBytes).toEqual([65]);
    expect(host.stderrText).toBe("");
  });

  it("can print the final value and an execution trace", () => {
    const host = createHost("a <- 1 ; a +<- 2", []);

    expect(runCli(["--trace", "--print-result", "value.ope"], host)).toBe(0);
    expect(host.stdoutText).toBe("3\n");
    expect(host.stderrText).toContain("実行完了");
    expect(host.stderrText).toContain("a=3");
  });

  it("writes a comma-constructed byte array", () => {
    const hello = [72, 101, 108, 108, 111, 44, 32, 119, 111, 114, 108, 100, 33];
    const host = createHost(`1 ! ${hello.join(", ")}`, []);

    expect(runCli(["hello.ope"], host)).toBe(0);
    expect(host.stdoutBytes).toEqual(hello);
    expect(host.stderrText).toBe("");
  });

  it("truncates numeric output and writes its low byte", () => {
    const host = createHost("1 ! 65.9, 256, -1", []);

    expect(runCli(["bytes.ope"], host)).toBe(0);
    expect(host.stdoutBytes).toEqual([65, 0, 255]);
    expect(host.stderrText).toBe("");
  });

  it("prints unit and unhandled exception results", () => {
    const unitHost = createHost("0 ^! 404", []);
    expect(runCli(["--print-result", "unit.ope"], unitHost)).toBe(0);
    expect(unitHost.stdoutText).toBe("()\n");

    const exceptionHost = createHost("1 ^! 404", []);
    expect(runCli(["--print-result", "exception.ope"], exceptionHost)).toBe(0);
    expect(exceptionHost.stdoutText).toBe("exception(404)\n");
  });

  it("prints evaluation failure distinctly from JavaScript undefined", () => {
    const host = createHost("missing", []);

    expect(runCli(["--print-result", "failure.ope"], host)).toBe(0);
    expect(host.stdoutText).toBe("—\n");
  });

  it("executes a source-defined binary operator", () => {
    const host = createHost("[a + b * 2]{a x b}>(20) ; 3 x 4", []);

    expect(runCli(["--print-result", "operator.ope"], host)).toBe(0);
    expect(host.stdoutText).toBe("11\n");
  });

  it("rejects recursion unless the hidden opt-in flag is present", () => {
    const source =
      "[(a && ((a - 1) fact (a * b))) || b]{a fact b}>(30) ; 5 fact 1";
    const rejected = createHost(source, []);

    expect(runCli(["recursive.ope"], rejected)).toBe(1);
    expect(rejected.stderrText).toContain("再帰呼び出しは禁止されています");

    const allowed = createHost(source, []);
    expect(
      runCli(["--allow-recursion", "--print-result", "recursive.ope"], allowed),
    ).toBe(0);
    expect(allowed.stdoutText).toBe("120\n");
  });

  it("does not advertise the recursion escape hatch in CLI help", () => {
    const host = createHost("", []);

    expect(runCli(["--help"], host)).toBe(0);
    expect(host.stdoutText).not.toContain("allow-recursion");
  });

  it("rejects files without the .ope extension", () => {
    const host = createHost("1 + 2", []);

    expect(runCli(["program.txt"], host)).toBe(2);
    expect(host.stderrText).toContain("not an .ope file");
  });
});

function createHost(source: string, stdin: number[]) {
  const stdoutBytes: number[] = [];
  const stderrBytes: number[] = [];
  let stdoutText = "";
  let stderrText = "";
  const host: CliHost & {
    stdoutBytes: number[];
    stderrBytes: number[];
    stdoutText: string;
    stderrText: string;
  } = {
    readTextFile: () => source,
    readStdin: () => [...stdin],
    writeStdout(value) {
      if (typeof value === "string") stdoutText += value;
      else stdoutBytes.push(...value);
      host.stdoutText = stdoutText;
    },
    writeStderr(value) {
      if (typeof value === "string") stderrText += value;
      else stderrBytes.push(...value);
      host.stderrText = stderrText;
    },
    stdoutBytes,
    stderrBytes,
    stdoutText,
    stderrText,
  };
  return host;
}
