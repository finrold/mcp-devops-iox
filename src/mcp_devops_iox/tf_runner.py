"""Execução controlada de `terraform fmt` e `terraform validate`."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .models import Finding, RunResult

TIMEOUT_PADRAO = 120
_SUBCOMANDOS_PERMITIDOS = {"fmt", "validate"}
_RESUMOS_INIT = {"Missing required provider", "Module not installed"}

FMT_ARGS = ["terraform", "fmt", "-check", "-recursive", "-no-color"]
VALIDATE_ARGS = ["terraform", "validate", "-json", "-no-color"]


def run(args: list[str], cwd: Path, timeout: int = TIMEOUT_PADRAO) -> RunResult:
    """Executa terraform fmt/validate. Recusa qualquer outro subcomando."""
    if len(args) < 2 or args[0] != "terraform" or args[1] not in _SUBCOMANDOS_PERMITIDOS:
        raise ValueError(
            "Subcomando não permitido: apenas 'terraform fmt' e 'terraform validate'."
        )
    env = dict(os.environ)
    env.update({"TF_INPUT": "0", "TF_IN_AUTOMATION": "1", "CHECKPOINT_DISABLE": "1"})
    proc = subprocess.run(
        list(args),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
        env=env,
    )
    return RunResult(proc.returncode, proc.stdout or "", proc.stderr or "")


def classify_validate(stdout: str) -> str:
    """Devolve 'ok', 'init' ou 'erro' a partir do JSON de `validate -json`."""
    try:
        data = json.loads(stdout)
    except (ValueError, TypeError):
        return "erro"
    if not isinstance(data, dict):
        return "erro"
    if data.get("valid") is True:
        return "ok"
    diags = data.get("diagnostics")
    if not isinstance(diags, list):
        return "erro"
    erros = []
    for d in diags:
        if not isinstance(d, dict):
            return "erro"
        if d.get("severity") == "error":
            erros.append(d)
    if not erros:
        return "erro"
    for d in erros:
        summary = d.get("summary")
        detail = d.get("detail")
        if summary in _RESUMOS_INIT:
            continue
        if isinstance(detail, str) and "terraform init" in detail:
            continue
        return "erro"
    return "init"


def _saida(r: RunResult) -> str:
    return "\n".join(p for p in (r.stdout.strip(), r.stderr.strip()) if p)


def run_checks(diretorio: Path, runner=run, which=shutil.which) -> tuple[list[Finding], dict]:
    if which("terraform") is None:
        return [], {
            "executadas": False,
            "motivo": "binário terraform não encontrado no PATH",
        }
    findings: list[Finding] = []
    info: dict = {"executadas": True}

    def _timeout(args: list[str]) -> None:
        findings.append(
            Finding(
                "erro",
                "terraform_timeout",
                f"Comando excedeu o limite de {TIMEOUT_PADRAO}s: {' '.join(args)}",
                None,
                None,
            )
        )

    try:
        fmt = runner(FMT_ARGS, diretorio, TIMEOUT_PADRAO)
        if fmt.returncode != 0:
            findings.append(
                Finding(
                    "erro",
                    "terraform_fmt",
                    "terraform fmt -check encontrou arquivos fora do padrão:\n" + _saida(fmt),
                    None,
                    None,
                )
            )
    except subprocess.TimeoutExpired:
        _timeout(FMT_ARGS)

    try:
        val = runner(VALIDATE_ARGS, diretorio, TIMEOUT_PADRAO)
        if val.returncode != 0:
            if classify_validate(val.stdout) == "init":
                findings.append(
                    Finding(
                        "alerta",
                        "terraform_init",
                        "projeto não inicializado: terraform validate requer 'terraform init'.",
                        None,
                        None,
                    )
                )
            else:
                findings.append(
                    Finding(
                        "erro",
                        "terraform_validate",
                        "terraform validate falhou:\n" + _saida(val),
                        None,
                        None,
                    )
                )
    except subprocess.TimeoutExpired:
        _timeout(VALIDATE_ARGS)

    return findings, info
