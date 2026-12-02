"""Atalhos fixos da aba Controle (VS Code, GitHub, Firefox, Git Bash, Figma, Spotify).

O celular só conhece o id: o alvo (executável, atalho do menu Iniciar, site ou protocolo) é resolvido aqui,
no notebook, e aberto pelo mesmo Launcher dos demais apps (maximizado e em primeiro plano).
"""
import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Pinned:
    id: str
    name: str
    kind: str                         # glifo genérico (static/icons.svg) enquanto não há ícone real
    paths: tuple[str, ...] = ()       # locais de instalação usuais; %VARIAVEIS% são expandidas
    start_menu: tuple[str, ...] = ()  # nome exato no menu Iniciar: acha o app em qualquer pasta
    fallback: str | None = None       # site/protocolo, quando não há app instalado (ou o atalho é um site)


PINNED = (
    Pinned("vscode", "VS Code", "code-xml",
           paths=(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
                  r"%ProgramFiles%\Microsoft VS Code\Code.exe",
                  r"%ProgramFiles(x86)%\Microsoft VS Code\Code.exe"),
           start_menu=("Visual Studio Code",)),
    Pinned("github", "GitHub", "git-branch", fallback="https://github.com"),
    Pinned("firefox", "Firefox", "globe",
           paths=(r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
                  r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
                  r"%LOCALAPPDATA%\Mozilla Firefox\firefox.exe"),
           start_menu=("Firefox",)),
    Pinned("gitbash", "Git Bash", "terminal",
           paths=(r"%ProgramFiles%\Git\git-bash.exe",
                  r"%ProgramFiles(x86)%\Git\git-bash.exe",
                  r"%LOCALAPPDATA%\Programs\Git\git-bash.exe"),
           start_menu=("Git Bash",)),
    Pinned("figma", "Figma", "pen-tool",
           paths=(r"%LOCALAPPDATA%\Figma\Figma.exe",),
           start_menu=("Figma",), fallback="https://www.figma.com"),
    Pinned("spotify", "Spotify", "music",
           paths=(r"%APPDATA%\Spotify\Spotify.exe",),
           start_menu=("Spotify",), fallback="spotify:"),
)


class PinnedShortcuts:
    def __init__(self, launcher, exists=os.path.isfile, environ=None,
                 pinned: tuple[Pinned, ...] = PINNED):
        self._launcher, self._exists, self._pinned = launcher, exists, pinned
        self._environ = os.environ if environ is None else environ

    def _expand(self, template: str) -> str | None:
        """Expande %VAR%; None se alguma variável não existe (ex.: ProgramFiles(x86) em Windows 32 bits)."""
        missing = []

        def value(match):
            found = self._environ.get(match.group(1))
            if not found:
                missing.append(match.group(1))
            return found or match.group(0)

        path = re.sub(r"%([^%]+)%", value, template)
        return None if missing else path

    def get(self, shortcut_id: str) -> Pinned | None:
        return next((p for p in self._pinned if p.id == shortcut_id), None)

    def target(self, pinned: Pinned) -> str | None:
        """Alvo a abrir: instalação conhecida, menu Iniciar ou site/protocolo. None = indisponível."""
        for template in pinned.paths:
            path = self._expand(template)
            if path and self._exists(path):
                return path
        wanted = {n.lower() for n in pinned.start_menu}
        if wanted:
            for entry in self._launcher.catalog():
                if entry["name"].lower() in wanted:
                    return entry["target"]
        return pinned.fallback

    def items(self) -> list[dict]:
        """[{id, name, kind, available}] na ordem fixa. O alvo nunca sai do notebook."""
        return [{"id": p.id, "name": p.name, "kind": p.kind, "available": self.target(p) is not None}
                for p in self._pinned]

    def targets(self) -> list[str]:
        """Alvos já resolvidos dos atalhos disponíveis (para preparar os ícones com antecedência)."""
        return [t for t in (self.target(p) for p in self._pinned) if t]
