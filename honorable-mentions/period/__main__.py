import argparse
from util import *


if __name__ == "__main__":
    cli = argparse.ArgumentParser(prog="period",
                                  description=". CLI")

    cli.add_argument("filename", help=". file to run")
    cli.add_argument("-f", default="", help="read input from file F (default: no input)")
    cli.add_argument("-i", default="", help="read input from string I (default: no input)")
    cli.add_argument("-d", default="0", help="print debug information every D lines (default: no debug lines shown)")
    cli.add_argument("-l", default="0", help="loop at most L times (default: run indefinitely)")

    args = cli.parse_args()
    with open(args.filename, encoding="utf8") as file:
        if args.f:
            with open(args.f, encoding="utf8") as infile:
                input = infile.read()

        else:
            input = args.i

        evaluate(file.read(), input=input, debug=int(args.d), loop=int(args.l))
