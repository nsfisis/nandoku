import sys

def parse(prog: str) -> list[list[str]]:
    return [i.split("/") for i in prog.splitlines() if not i.startswith("#")]


def apply_single(s: str, enc: str):
    if enc.startswith("+"):
        return s.encode(enc[1:])
    else:
        return s.decode(enc[1:])


def apply_rules(s: str, rules: list[str]):
    for rule in rules:
        s = apply_single(s, rule)
    return s


def execute(f: list[list[str]], inp: str):
    while True:
        for ruleset in f:
            try:
                inp = apply_rules(inp, ruleset)
                break
            except Exception:
                pass
        else:
            return inp


def main():
    assert len(sys.argv) > 1, "Please provide a file to execute"

    with open(sys.argv[1], "r") as f:
        contents = f.read()

    print(execute(parse(contents), input("Input: ")))


if __name__ == "__main__":
    main()
