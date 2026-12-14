from sys import stderr


def meta_color(s: str) -> str:
    return f"\x1b[1;2m{s}\x1b[m"


def uncntrl_char(c: str) -> str:
    code_point = ord(c)
    if code_point < 0x20:
        match c:
            case "\t":
                return c
            case "\n":
                return "\x1b[2m↵\n\x1b[22m"
            case _:
                return f"\x1b[2m{chr(code_point + 0x2400)}\x1b[22m"
    elif code_point == 0x7F:
        return "\x1b[2m␀\x1b[22m"
    return c


def uncntrl(s: str) -> str:
    return "".join(map(uncntrl_char, s))


def log_debug(msg: str) -> None:
    stderr.write(f"{msg}\n")
