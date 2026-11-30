"""Controle de apresentações: PageDown/PageUp, as mesmas teclas dos apresentadores (clickers) do mercado."""
from agent.services.keys import press_key

VK_PRIOR, VK_NEXT = 0x21, 0x22
SLIDE_KEYS = {"previous": VK_PRIOR, "next": VK_NEXT}


class Slides:
    def press(self, direction: str) -> None:
        press_key(SLIDE_KEYS[direction])
