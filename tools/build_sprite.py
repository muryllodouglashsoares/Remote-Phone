"""Gera static/icons.svg (sprite) a partir do pacote npm `lucide-static` (licença ISC).

Uso: npm pack lucide-static && tar xzf lucide-static-*.tgz -C /tmp/lucide
     python tools/build_sprite.py /tmp/lucide/package/icons
"""
import re
import sys
from pathlib import Path

ICONS = ["sliders-horizontal", "layout-grid", "timer", "volume-2", "volume-1", "volume-x", "sun", "skip-back",
         "skip-forward", "play", "pause", "plus", "minus", "trash-2", "pencil", "chevron-up", "chevron-down",
         "chevron-left", "chevron-right", "x", "check", "power", "presentation", "lock", "moon", "camera",
         "rotate-cw", "wifi-off", "battery-charging", "battery", "music", "search", "rotate-ccw",
         "bell", "bell-off", "smartphone", "monitor", "arrow-left", "arrow-right", "triangle-alert", "download",
         "maximize", "minimize", "globe", "folder", "settings", "calculator", "file-text", "activity", "terminal",
         "app-window", "mail", "lightbulb", "code-xml", "git-branch", "pen-tool"]

src = Path(sys.argv[1])
out = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none">']
for name in ICONS:
    body = re.search(r"<svg[^>]*>(.*)</svg>", (src / f"{name}.svg").read_text(encoding="utf-8"), re.S).group(1)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()
    out.append(f'<symbol id="i-{name}" viewBox="0 0 24 24">{body}</symbol>')
out.append("</svg>")
Path(__file__).resolve().parent.parent.joinpath("static", "icons.svg").write_text("\n".join(out), encoding="utf-8")
print(len(ICONS), "ícones")
