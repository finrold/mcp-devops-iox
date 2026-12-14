"""Descoberta, listagem, detalhamento e resolução de caminho de blueprints."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from .errors import BlueprintError, CaminhoInvalidoError
from .models import BlueprintSpec, ParameterSpec

DESCRIPTOR = "blueprint.yaml"
_PATH_RE = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+){2}$")
_TYPES = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "bool": lambda v: isinstance(v, bool),
    "list": lambda v: isinstance(v, list),
    "map": lambda v: isinstance(v, dict),
}


def _caminho_de(bp_dir: Path) -> str:
    return "/".join(bp_dir.parts[-3:])


def load_spec(bp_dir: Path) -> BlueprintSpec:
    """Lê e valida o descritor. Levanta BlueprintError se for inválido."""
    caminho = _caminho_de(bp_dir)
    arq = bp_dir / DESCRIPTOR
    try:
        data = yaml.safe_load(arq.read_text(encoding="utf-8"))
    except OSError as e:
        raise BlueprintError(f"{caminho}: descritor ilegível ({e})") from e
    except yaml.YAMLError as e:
        raise BlueprintError(f"{caminho}: YAML inválido ({e})") from e
    if not isinstance(data, dict):
        raise BlueprintError(f"{caminho}: descritor deve ser um mapeamento")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise BlueprintError(f"{caminho}: 'name' ausente ou não é string não vazia")
    desc = data.get("description")
    if not isinstance(desc, str):
        raise BlueprintError(f"{caminho}: 'description' ausente ou não é string")
    raw_params = data.get("parameters")
    if not isinstance(raw_params, list):
        raise BlueprintError(f"{caminho}: 'parameters' ausente ou não é lista")

    params: list[ParameterSpec] = []
    seen: set[str] = set()
    for i, p in enumerate(raw_params):
        if not isinstance(p, dict):
            raise BlueprintError(f"{caminho}: parâmetro #{i} não é um mapeamento")
        pname = p.get("name")
        if not isinstance(pname, str) or not pname:
            raise BlueprintError(f"{caminho}: parâmetro #{i} sem 'name' válido")
        if pname in seen:
            raise BlueprintError(f"{caminho}: parâmetro duplicado '{pname}'")
        seen.add(pname)
        ptype = p.get("type")
        if ptype not in _TYPES:
            raise BlueprintError(
                f"{caminho}: parâmetro '{pname}' com tipo inválido {ptype!r}"
            )
        required = p.get("required", False)
        if not isinstance(required, bool):
            raise BlueprintError(f"{caminho}: 'required' de '{pname}' deve ser bool")
        has_default = "default" in p
        default = p.get("default") if has_default else None
        if has_default and not _TYPES[ptype](default):
            raise BlueprintError(
                f"{caminho}: default de '{pname}' não é do tipo {ptype}"
            )
        pdesc = p.get("description", "")
        if not isinstance(pdesc, str):
            raise BlueprintError(f"{caminho}: 'description' de '{pname}' não é string")
        params.append(
            ParameterSpec(pname, ptype, required, default, has_default, pdesc)
        )

    cond = data.get("conditional_files", {}) or {}
    if not isinstance(cond, dict):
        raise BlueprintError(f"{caminho}: 'conditional_files' deve ser mapeamento")
    bools = {p.name for p in params if p.type == "bool"}
    conditional: dict[str, str] = {}
    for arquivo, flag in cond.items():
        if (
            not isinstance(arquivo, str)
            or not arquivo.endswith(".j2")
            or "/" in arquivo
            or not (bp_dir / arquivo).is_file()
        ):
            raise BlueprintError(
                f"{caminho}: arquivo condicional '{arquivo}' não existe no blueprint"
            )
        if not isinstance(flag, str) or flag not in bools:
            raise BlueprintError(
                f"{caminho}: flag '{flag}' de '{arquivo}' não é parâmetro bool declarado"
            )
        conditional[arquivo] = flag

    return BlueprintSpec(caminho, name, desc, tuple(params), conditional)


def discover(root: Path) -> tuple[dict[str, BlueprintSpec], list[str]]:
    """Devolve {caminho: spec} e avisos de descritores inválidos."""
    specs: dict[str, BlueprintSpec] = {}
    avisos: list[str] = []
    root = Path(root)
    if not root.is_dir():
        return specs, avisos

    def subdirs(p: Path) -> list[Path]:
        return sorted(
            (c for c in p.iterdir() if c.is_dir() and not c.name.startswith(".")),
            key=lambda c: c.name,
        )

    for prov in subdirs(root):
        for cat in subdirs(prov):
            for bp in subdirs(cat):
                if not (bp / DESCRIPTOR).is_file():
                    continue
                caminho = f"{prov.name}/{cat.name}/{bp.name}"
                try:
                    specs[caminho] = load_spec(bp)
                except BlueprintError as e:
                    avisos.append(f"Blueprint omitido: {e}")
    return specs, avisos


def list_blueprints(root: Path, provider: str | None = None) -> dict:
    specs, avisos = discover(root)
    itens = [
        {"caminho": c, "description": s.description}
        for c, s in sorted(specs.items())
        if provider is None or c.split("/", 1)[0] == provider
    ]
    return {"blueprints": itens, "avisos": avisos}


def resolve_blueprint_dir(root: Path, caminho: str) -> Path:
    if not isinstance(caminho, str) or not _PATH_RE.match(caminho):
        raise CaminhoInvalidoError(f"Caminho de blueprint inválido: {caminho!r}")
    if any(seg in (".", "..") for seg in caminho.split("/")):
        raise CaminhoInvalidoError(f"Caminho de blueprint inválido: {caminho!r}")
    root_res = Path(root).resolve()
    alvo = (root_res / caminho).resolve()
    if not alvo.is_relative_to(root_res):
        raise CaminhoInvalidoError(
            f"Caminho de blueprint fora do diretório de blueprints: {caminho!r}"
        )
    if not (alvo / DESCRIPTOR).is_file():
        raise BlueprintError(f"Blueprint não encontrado: {caminho}")
    return alvo


def _jsonable_param(p: ParameterSpec) -> dict[str, Any]:
    return {
        "name": p.name,
        "type": p.type,
        "required": p.required,
        "default": p.default if p.has_default else None,
        "description": p.description,
    }


def detail_blueprint(root: Path, caminho: str) -> dict:
    bp_dir = resolve_blueprint_dir(root, caminho)
    spec = load_spec(bp_dir)
    return {
        "caminho": caminho,
        "name": spec.name,
        "description": spec.description,
        "parameters": [_jsonable_param(p) for p in spec.parameters],
        "conditional_files": dict(spec.conditional_files),
    }
