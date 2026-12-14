import re
import string
from collections.abc import Callable
from dataclasses import dataclass

from src.program_state import ProgramState
from src.runnable import Runnable

type NoArgHandler = Callable[[Runnable, ProgramState], int | None]
type ArgHandler = Callable[[Runnable, ProgramState, int], int | None]


@dataclass(frozen=True)
class NoArgCommand:
    handler: NoArgHandler


@dataclass(frozen=True)
class ArgCommand:
    handler: ArgHandler


type Command = NoArgCommand | ArgCommand


def __get_char_code(runner: Runnable, program_state: ProgramState) -> int:
    char = program_state.take_command()
    if char is None:
        return -1

    return ord(char)


def __copy_quoted_commands(runner: Runnable, program_state: ProgramState) -> None:
    text = ""
    while char := program_state.take_command():
        if char == '"':
            break
        text += char

    runner.global_state.copy(text)


def __copy_all_commands(runner: Runnable, program_state: ProgramState) -> None:
    text = ""
    while char := program_state.take_command():
        text += char

    runner.global_state.copy(text)


def __ignore_all_commands(runner: Runnable, program_state: ProgramState) -> None:
    while program_state.take_command():
        pass


def __parse_int(runner: Runnable, program_state: ProgramState) -> int:
    match = re.match(r"\s*[+-]?[0-9]+", program_state.get_selection(), flags=re.ASCII)
    if match is None:
        return 0

    return int(match.group())


def __copy_sub_program_result(runner: Runnable, program_state: ProgramState) -> None:
    sub_program_state = ProgramState(program_state.get_selection())
    text = runner.run(sub_program_state)

    runner.global_state.copy(text)


def __copy_char_set_selection(runner: Runnable, program_state: ProgramState) -> None:
    runner.global_state.copy(program_state.get_char_set_selection())


def __cut_selection(runner: Runnable, program_state: ProgramState) -> None:
    runner.global_state.copy(program_state.get_selection())
    program_state.replace_selection("")


def __copy_selection(runner: Runnable, program_state: ProgramState) -> None:
    runner.global_state.copy(program_state.get_selection())


def __delete_selection(runner: Runnable, program_state: ProgramState) -> None:
    program_state.replace_selection("")


def __paste_selection(runner: Runnable, program_state: ProgramState) -> None:
    program_state.replace_selection(runner.global_state.clipboard)


def __set_start_pos(runner: Runnable, program_state: ProgramState, arg: int) -> None:
    program_state.start_pos = arg


def __set_end_pos(runner: Runnable, program_state: ProgramState, arg: int) -> None:
    program_state.end_pos = arg


def __select_line(runner: Runnable, program_state: ProgramState, arg: int) -> None:
    normal_pos = program_state.get_normal_code_pos(arg)

    start_pos = program_state.code.rfind("\n", 0, normal_pos) + 1

    end_pos = program_state.code.find("\n", normal_pos) + 1
    if end_pos == 0:
        end_pos = len(program_state.code)

    program_state.select(start_pos, end_pos)


def __select_all(runner: Runnable, program_state: ProgramState) -> None:
    program_state.select(0, len(program_state.code))


def __select_first_occurence(runner: Runnable, program_state: ProgramState) -> None:
    normal_start_pos, normal_end_pos, is_inverted = program_state.get_normal_selector()

    if is_inverted:
        normal_start_pos, normal_end_pos = normal_end_pos, normal_start_pos

    search_str = program_state.code[normal_start_pos:normal_end_pos]

    if is_inverted:
        start_pos = program_state.code.rfind(search_str)
    else:
        start_pos = program_state.code.find(search_str)

    end_pos = start_pos + len(search_str)

    program_state.select(start_pos, end_pos)


def __swap_start_end_pos(runner: Runnable, program_state: ProgramState) -> None:
    program_state.start_pos, program_state.end_pos = (
        program_state.end_pos,
        program_state.start_pos,
    )


def __get_start_pos(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos


def __get_end_pos(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.end_pos


def __add_to_start_pos(runner: Runnable, program_state: ProgramState, arg: int) -> None:
    program_state.start_pos += arg


def __add_to_end_pos(runner: Runnable, program_state: ProgramState, arg: int) -> None:
    program_state.end_pos += arg


def __get_start_add_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos + program_state.end_pos


def __get_start_sub_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos - program_state.end_pos


def __get_start_mul_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos * program_state.end_pos


def __get_start_div_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos // program_state.end_pos


def __get_start_mod_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos % program_state.end_pos


def __get_start_eq_end(runner: Runnable, program_state: ProgramState) -> int:
    return int(program_state.start_pos == program_state.end_pos)


def __get_start_lt_end(runner: Runnable, program_state: ProgramState) -> int:
    return int(program_state.start_pos < program_state.end_pos)


def __get_start_gt_end(runner: Runnable, program_state: ProgramState) -> int:
    return int(program_state.start_pos > program_state.end_pos)


def __get_start_and_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos & program_state.end_pos


def __get_start_or_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos | program_state.end_pos


def __get_start_xor_end(runner: Runnable, program_state: ProgramState) -> int:
    return program_state.start_pos ^ program_state.end_pos


PUNCTUATION_COMMANDS: dict[str, Command] = {
    "'": NoArgCommand(__get_char_code),
    '"': NoArgCommand(__copy_quoted_commands),
    "`": NoArgCommand(__copy_all_commands),
    "#": NoArgCommand(__ignore_all_commands),
    "$": NoArgCommand(__parse_int),
    "!": NoArgCommand(__copy_sub_program_result),
    "?": NoArgCommand(__copy_char_set_selection),
    ".": NoArgCommand(__cut_selection),
    ":": NoArgCommand(__copy_selection),
    ",": NoArgCommand(__delete_selection),
    ";": NoArgCommand(__paste_selection),
    "[": ArgCommand(__set_start_pos),
    "]": ArgCommand(__set_end_pos),
    "_": ArgCommand(__select_line),
    "~": NoArgCommand(__select_all),
    "@": NoArgCommand(__select_first_occurence),
    "\\": NoArgCommand(__swap_start_end_pos),
    "(": NoArgCommand(__get_start_pos),
    ")": NoArgCommand(__get_end_pos),
    "{": ArgCommand(__add_to_start_pos),
    "}": ArgCommand(__add_to_end_pos),
    "+": NoArgCommand(__get_start_add_end),
    "-": NoArgCommand(__get_start_sub_end),
    "*": NoArgCommand(__get_start_mul_end),
    "/": NoArgCommand(__get_start_div_end),
    "%": NoArgCommand(__get_start_mod_end),
    "=": NoArgCommand(__get_start_eq_end),
    "<": NoArgCommand(__get_start_lt_end),
    ">": NoArgCommand(__get_start_gt_end),
    "&": NoArgCommand(__get_start_and_end),
    "|": NoArgCommand(__get_start_or_end),
    "^": NoArgCommand(__get_start_xor_end),
}

BLANK_CHARS = frozenset(string.whitespace)


def get_command(command_char: str) -> Command | None:
    command = PUNCTUATION_COMMANDS.get(command_char)
    if command is not None:
        return command

    if "0" <= command_char <= "9":
        return NoArgCommand(lambda _, __: int(command_char))

    if "A" <= command_char <= "Z":
        return NoArgCommand(lambda _, state: state.get_var(command_char))

    if "a" <= command_char <= "z":
        return ArgCommand(lambda _, state, arg: state.set_var(command_char, arg))

    if command_char in BLANK_CHARS:
        return NoArgCommand(lambda _, __: None)

    # non-ASCII char
    if command_char > "\u007f":
        return NoArgCommand(lambda runner, _: runner.global_state.copy(command_char))

    # non-blank control char
    return None
