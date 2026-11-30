"""Gera packaging/icon.ico a partir do mesmo desenho usado na bandeja."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.tray import make_icon  # noqa: E402

make_icon(256).save(ROOT / "packaging" / "icon.ico",
                    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon.ico gerado")
