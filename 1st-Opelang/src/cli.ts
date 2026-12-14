#!/usr/bin/env node

import { readFileSync } from "node:fs";
import process from "node:process";
import { runCli } from "./cliCore.js";

const exitCode = runCli(process.argv.slice(2), {
  readTextFile: (path) => readFileSync(path, "utf8"),
  readStdin: () => [...readFileSync(0)],
  writeStdout: (value) =>
    typeof value === "string"
      ? process.stdout.write(value)
      : process.stdout.write(Buffer.from(value)),
  writeStderr: (value) =>
    typeof value === "string"
      ? process.stderr.write(value)
      : process.stderr.write(Buffer.from(value)),
});

process.exitCode = exitCode;
