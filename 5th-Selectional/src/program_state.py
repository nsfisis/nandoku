from collections import deque
from dataclasses import dataclass, field


@dataclass
class ProgramState:
    code: str
    start_pos: int = field(default=0, init=False)
    end_pos: int = field(init=False)

    __vars: list[int] = field(init=False)
    __command_queue: deque[str] = field(init=False)
    __pending_result: int | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        line_end_pos = self.code.find("\n") + 1
        if line_end_pos == 0:
            line_end_pos = len(self.code)
        self.end_pos = line_end_pos

        self.__vars = [0] * 26
        self.__command_queue = deque[str]()

    def __get_normal_pos_base(self, pos: int, length: int) -> int:
        return pos % (length + 1)

    def get_normal_code_pos(self, pos: int) -> int:
        return self.__get_normal_pos_base(pos, len(self.code))

    def get_normal_selector(self) -> tuple[int, int, int]:
        normal_start_pos = self.get_normal_code_pos(self.start_pos)
        normal_end_pos = self.get_normal_code_pos(self.end_pos)
        is_inverted = normal_start_pos > normal_end_pos
        return (normal_start_pos, normal_end_pos, is_inverted)

    def get_selection(self) -> str:
        normal_start_pos, normal_end_pos, is_inverted = self.get_normal_selector()

        if is_inverted:
            normal_start_pos, normal_end_pos = normal_end_pos, normal_start_pos

        selection = self.code[normal_start_pos:normal_end_pos]

        if is_inverted:
            selection = selection[::-1]

        return selection

    def select(self, normal_start_pos: int, normal_end_pos: int) -> None:
        _, _, is_inverted = self.get_normal_selector()

        if is_inverted != (normal_start_pos > normal_end_pos):
            normal_start_pos, normal_end_pos = normal_end_pos, normal_start_pos

        self.start_pos = normal_start_pos
        self.end_pos = normal_end_pos

    def __get_normal_char_set_pos(self, pos: int) -> int:
        return self.__get_normal_pos_base(pos, 0x110000)

    def get_char_set_selection(self) -> str:
        normal_start_pos = self.__get_normal_char_set_pos(self.start_pos)
        normal_end_pos = self.__get_normal_char_set_pos(self.end_pos)

        is_inverted = normal_start_pos > normal_end_pos

        if is_inverted:
            normal_start_pos, normal_end_pos = normal_end_pos, normal_start_pos

        selection = "".join(map(chr, range(normal_start_pos, normal_end_pos)))

        if is_inverted:
            selection = selection[::-1]

        return selection

    def replace_selection(self, new_str: str) -> None:
        normal_start_pos, normal_end_pos, is_inverted = self.get_normal_selector()

        if is_inverted:
            normal_start_pos, normal_end_pos = normal_end_pos, normal_start_pos
            new_str = new_str[::-1]

        prefix = self.code[:normal_start_pos]
        suffix = self.code[normal_end_pos:]

        self.code = prefix + new_str + suffix
        self.start_pos = len(prefix)
        self.end_pos = len(prefix) + len(new_str)

    def get_var(self, key: str) -> int:
        return self.__vars[ord(key) - 0x41]

    def set_var(self, key: str, value: int) -> None:
        self.__vars[ord(key) - 0x61] = value

    def has_pending_result(self) -> bool:
        return self.__pending_result is not None

    def consume_argument(self) -> int:
        if self.__pending_result is None:
            return -1

        value = self.__pending_result
        self.__pending_result = None
        return value

    def set_result(self, value: int) -> None:
        self.__pending_result = value

    def take_pending_result(self) -> int | None:
        value = self.__pending_result
        self.__pending_result = None
        return value

    def enque_selection(self) -> bool:
        selection = self.get_selection()
        if len(selection) == 0:
            return False

        self.__command_queue.extend(selection)
        return True

    def take_command(self) -> str | None:
        if not self.__command_queue:
            return None

        return self.__command_queue.popleft()

    def get_debug_info(self) -> dict[str, str]:
        return {
            "command_queue": "".join(self.__command_queue),
            "pending_result": str(self.__pending_result),
        }
