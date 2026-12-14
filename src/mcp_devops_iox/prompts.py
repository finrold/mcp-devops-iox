"""Carrega e renderiza o prompt de entrevista (prompts/grill_me_arquitetura.md).

Este módulo coexiste com o diretório ``prompts/`` (sem ``__init__.py``): o
módulo ``prompts.py`` tem precedência na importação e o diretório guarda só dados.
"""
from __future__ import annotations

from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
PROMPT_FILE = "grill_me_arquitetura.md"


def render_prompt(orgao: str, sistema: str, root: Path | None = None) -> str:
    """Devolve o texto do prompt com ``$orgao`` e ``$sistema`` substituídos.

    A substituição é de passada única (``safe_substitute``): os valores
    recebidos nunca são reinterpretados como template. ``root`` permite
    apontar para outro diretório de prompts (usado em testes).
    """
    base = Path(root) if root is not None else PROMPTS_DIR
    texto = (base / PROMPT_FILE).read_text(encoding="utf-8")
    return Template(texto).safe_substitute(orgao=orgao, sistema=sistema)
