from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from sys import stdout

from src.program_state import ProgramState
from src.runner import Runner


@dataclass
class Args:
    source: str = ""
    input: str | None = None
    echo: str | None = None
    debug: bool | None = None


def get_input_str(args: Args) -> str:
    if args.input is not None:
        return Path(args.input).open(encoding="utf-8").read()

    if args.echo is not None:
        return args.echo

    return ""


def main() -> None:
    arg_parser = ArgumentParser()
    arg_parser.add_argument("source", type=str, help="source file path")
    arg_parser.add_argument("-i", "--input", type=str, help="file path to input")
    arg_parser.add_argument("-e", "--echo", type=str, help="string to input")
    arg_parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="enable debug mode",
    )
    args = arg_parser.parse_args(namespace=Args())

    Runner.is_debug_mode = bool(args.debug)

    code = Path(args.source).open(encoding="utf-8").read()
    input_text = get_input_str(args)

    runner = Runner(input_text)

    output_str = runner.run(ProgramState(code))
    # Runner.log_line("output", "")
    stdout.write(output_str)
