"""Leitura e concatenação das regras de governança (rules/*.md)."""

from __future__ import annotations

from pathlib import Path

SEM_REGRAS = "Nenhuma regra de governança disponível."


def read_rules(root: Path) -> str:
    """Concatena todos os ``*.md`` de ``root`` em ordem alfabética de nome.

    Cada arquivo é precedido por ``\\n\\n<!-- arquivo: NOME.md -->\\n\\n``.
    Sem arquivos, devolve uma mensagem informando a ausência de regras.
    """
    root = Path(root)
    arquivos = (
        sorted((p for p in root.glob("*.md") if p.is_file()), key=lambda p: p.name)
        if root.is_dir()
        else []
    )
    if not arquivos:
        return SEM_REGRAS
    return "".join(
        f"\n\n<!-- arquivo: {p.name} -->\n\n{p.read_text(encoding='utf-8')}"
        for p in arquivos
    )
