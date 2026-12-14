class GlobalState:
    def __init__(self, clipboard: str) -> None:
        self.__clipboard: str = clipboard

    @property
    def clipboard(self) -> str:
        return self.__clipboard

    def copy(self, text: str) -> None:
        self.__clipboard = text
