"""Integrações com o Windows. Cada serviço é uma classe pequena e substituível em testes."""
from dataclasses import dataclass

from agent.services.audio import WindowsAudio
from agent.services.display import WindowsDisplay
from agent.services.launcher import Launcher
from agent.services.media import MediaKeys
from agent.services.shortcuts import PinnedShortcuts
from agent.services.slides import Slides
from agent.services.system import SystemService


@dataclass
class Services:
    audio: object
    display: object
    media: object
    launcher: object
    system: object
    slides: object
    shortcuts: object = None  # atalhos fixos da aba Controle; por padrão usam o catálogo do próprio launcher

    def __post_init__(self):
        if self.shortcuts is None:
            self.shortcuts = PinnedShortcuts(self.launcher)


def default_services(cache_dir=None) -> Services:
    return Services(
        audio=WindowsAudio(),
        display=WindowsDisplay(),
        media=MediaKeys(),
        launcher=Launcher(cache_dir),
        system=SystemService(),
        slides=Slides(),
    )
