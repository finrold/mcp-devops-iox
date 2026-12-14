"""Modelos de dados compartilhados."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    type: Literal["string", "number", "bool", "list", "map"]
    required: bool = False
    default: Any = None
    has_default: bool = False
    description: str = ""


@dataclass(frozen=True)
class BlueprintSpec:
    caminho: str
    name: str
    description: str
    parameters: tuple[ParameterSpec, ...]
    conditional_files: dict[str, str]  # {"vpn.tf.j2": "com_vpn"}


@dataclass(frozen=True)
class Finding:
    severidade: Literal["erro", "alerta"]
    # "termo_bloqueado" | "description_ausente" | "porta_sensivel_aberta" |
    # "terraform_fmt" | "terraform_validate" | "terraform_init" |
    # "terraform_timeout" | "sem_arquivos_tf"
    regra: str
    mensagem: str
    arquivo: str | None
    linha: int | None


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str
    stderr: str
