"""Atalho de inicialização sem console (duplo clique ou entrada de execução automática)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.main import main  # noqa: E402

raise SystemExit(main())
