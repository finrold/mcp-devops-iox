"""Geração de arquivos a partir de blueprints: validação, renderização e escrita."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import FileSystemLoader, StrictUndefined
from jinja2.exceptions import TemplateError, UndefinedError
from jinja2.sandbox import SandboxedEnvironment

from . import catalog
from .errors import BlueprintError, DestinoError, ParametroError
from .models import BlueprintSpec

_TIPOS_ESPERADOS: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "number": (int, float),
    "bool": bool,
    "list": list,
    "map": dict,
}


def _tipo_confere(tipo: str, valor: Any) -> bool:
    if tipo == "number" and isinstance(valor, bool):
        return False
    return isinstance(valor, _TIPOS_ESPERADOS[tipo])


def validate_destino(destino: str) -> Path:
    """Rejeita destino vazio ou só com espaços (Req 18.3). Não toca o disco."""
    if not isinstance(destino, str) or not destino.strip():
        raise DestinoError("diretorio_destino não pode ser vazio nem conter só espaços")
    return Path(destino)


def resolve_params(spec: BlueprintSpec, parametros: dict) -> dict:
    """Valida os parâmetros contra o descritor e aplica defaults. Sem efeitos."""
    parametros = parametros or {}
    declarados = {p.name: p for p in spec.parameters}
    erros: list[str] = []

    desconhecidos = sorted(str(n) for n in parametros if n not in declarados)
    if desconhecidos:
        erros.append("parâmetros desconhecidos: " + ", ".join(desconhecidos))

    ausentes = sorted(
        p.name
        for p in spec.parameters
        if p.required and not p.has_default and p.name not in parametros
    )
    if ausentes:
        erros.append("parâmetros obrigatórios ausentes: " + ", ".join(ausentes))

    resolvidos: dict[str, Any] = {}
    for p in spec.parameters:
        if p.name in parametros:
            valor = parametros[p.name]
            if not _tipo_confere(p.type, valor):
                erros.append(
                    f"parâmetro '{p.name}': tipo esperado '{p.type}', "
                    f"recebido '{type(valor).__name__}'"
                )
            resolvidos[p.name] = valor
        else:
            resolvidos[p.name] = p.default if p.has_default else None

    if erros:
        raise ParametroError("; ".join(erros))
    return resolvidos


def _nome_saida(nome: str) -> str:
    """Nome do template sem '.j2'. Rejeita separadores de caminho (Req 8.8)."""
    if "/" in nome or "\\" in nome or Path(nome).name != nome or nome in ("", ".", ".."):
        raise BlueprintError(f"Nome de template inválido (contém separador de caminho): {nome!r}")
    return nome[: -len(".j2")] if nome.endswith(".j2") else nome


def select_templates(spec: BlueprintSpec, bp_dir: Path, ctx: dict) -> list[str]:
    """Templates *.tf.j2 do primeiro nível, mais os condicionais com flag True."""
    condicionais = spec.conditional_files
    nomes = {
        f.name
        for f in bp_dir.glob("*.tf.j2")
        if f.is_file() and f.name not in condicionais
    }
    for arquivo, flag in condicionais.items():
        if ctx.get(flag) is True:
            nomes.add(arquivo)
    return sorted(nomes)


def render_all(bp_dir: Path, nomes: list[str], ctx: dict) -> dict[str, str]:
    """Renderiza tudo em memória. Valores de parâmetros são dados, não templates."""
    env = SandboxedEnvironment(
        loader=FileSystemLoader(str(bp_dir)),
        undefined=StrictUndefined,
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    saida: dict[str, str] = {}
    for nome in nomes:
        destino = _nome_saida(nome)
        try:
            saida[destino] = env.get_template(nome).render(**ctx)
        except UndefinedError as exc:
            raise BlueprintError(
                f"Template '{nome}': variável indefinida: {exc.message}"
            ) from exc
        except TemplateError as exc:
            raise BlueprintError(f"Template '{nome}': erro de renderização: {exc}") from exc
    return saida


def generate(root: Path, caminho: str, destino: str, parametros: dict) -> list[str]:
    destino_path = validate_destino(destino)
    bp_dir = catalog.resolve_blueprint_dir(root, caminho)
    spec = catalog.load_spec(bp_dir)
    ctx = resolve_params(spec, parametros)
    nomes = select_templates(spec, bp_dir, ctx)
    conteudos = render_all(bp_dir, nomes, ctx)

    destino_abs = destino_path.resolve()
    conflitos = sorted(n for n in conteudos if (destino_abs / n).exists() or (destino_abs / n).is_symlink())
    if conflitos:
        raise DestinoError(
            "arquivos já existem no destino, nada foi escrito: " + ", ".join(conflitos)
        )

    destino_abs.mkdir(parents=True, exist_ok=True)
    criados: list[Path] = []
    try:
        for nome in sorted(conteudos):
            alvo = destino_abs / nome
            with open(alvo, "x", encoding="utf-8", newline="") as f:
                criados.append(alvo)
                f.write(conteudos[nome])
    except BaseException:
        for alvo in criados:
            try:
                alvo.unlink()
            except OSError:
                pass
        raise
    return [str(destino_abs / n) for n in sorted(conteudos)]
