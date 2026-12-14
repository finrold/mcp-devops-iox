"""Testes de tf_runner com duplos: nenhum teste executa o terraform real."""
from __future__ import annotations

import json
import subprocess

import pytest

from mcp_devops_iox import auditor, tf_runner
from mcp_devops_iox.models import RunResult

FMT = ["terraform", "fmt", "-check", "-recursive", "-no-color"]
VALIDATE = ["terraform", "validate", "-json", "-no-color"]


def _which_ok(_nome):
    return "/usr/bin/terraform"


def _validate_json(*diags):
    return json.dumps(
        {
            "valid": False,
            "diagnostics": [
                {"severity": "error", "summary": s, "detail": d} for s, d in diags
            ],
        }
    )


def _runner(fmt=None, validate=None, chamadas=None):
    fmt = fmt or RunResult(0, "", "")
    validate = validate or RunResult(0, json.dumps({"valid": True}), "")

    def fake(args, cwd, timeout=120):
        if chamadas is not None:
            chamadas.append(list(args))
        return fmt if args[1] == "fmt" else validate

    return fake


def _regras(findings):
    return [(f.severidade, f.regra) for f in findings]


def test_argumentos_exatos_e_apenas_fmt_validate(tmp_path):
    chamadas = []
    findings, info = tf_runner.run_checks(tmp_path, _runner(chamadas=chamadas), _which_ok)
    assert chamadas == [FMT, VALIDATE]
    assert findings == []
    assert info["executadas"] is True
    assert tf_runner.FMT_ARGS == FMT
    assert tf_runner.VALIDATE_ARGS == VALIDATE


def test_run_usa_shell_false_e_lista(monkeypatch, tmp_path):
    captura = {}

    def fake_run(args, **kwargs):
        captura["args"] = args
        captura["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, "out", "err")

    monkeypatch.setattr(tf_runner.subprocess, "run", fake_run)
    r = tf_runner.run(FMT, tmp_path)
    assert isinstance(captura["args"], list)
    assert captura["args"] == FMT
    assert captura["kwargs"]["shell"] is False
    assert captura["kwargs"]["timeout"] == 120
    assert r == RunResult(0, "out", "err")


@pytest.mark.parametrize("sub", ["init", "plan", "apply", "destroy", "import"])
def test_run_recusa_subcomandos_proibidos(monkeypatch, tmp_path, sub):
    def nao_deve_chamar(*a, **k):
        raise AssertionError("subprocess.run não deveria ser chamado")

    monkeypatch.setattr(tf_runner.subprocess, "run", nao_deve_chamar)
    with pytest.raises(ValueError):
        tf_runner.run(["terraform", sub], tmp_path)


def test_fmt_returncode_diferente_de_zero_gera_erro(tmp_path):
    r = _runner(fmt=RunResult(3, "main.tf\n", ""))
    findings, _ = tf_runner.run_checks(tmp_path, r, _which_ok)
    assert _regras(findings) == [("erro", "terraform_fmt")]
    assert "main.tf" in findings[0].mensagem


def test_validate_erro_de_sintaxe_gera_erro(tmp_path):
    out = _validate_json(("Argument or block definition required", "An argument was expected"))
    r = _runner(validate=RunResult(1, out, ""))
    findings, _ = tf_runner.run_checks(tmp_path, r, _which_ok)
    assert _regras(findings) == [("erro", "terraform_validate")]


def test_somente_falta_de_init_gera_alerta(tmp_path):
    out = _validate_json(
        ("Missing required provider", "run terraform init"),
        ("Module not installed", "This module is not yet installed."),
    )
    r = _runner(validate=RunResult(1, out, ""))
    findings, _ = tf_runner.run_checks(tmp_path, r, _which_ok)
    assert _regras(findings) == [("alerta", "terraform_init")]


def test_misto_init_e_sintaxe_gera_erro(tmp_path):
    out = _validate_json(
        ("Missing required provider", "run terraform init"),
        ("Unsupported argument", "An argument named foo is not expected here."),
    )
    r = _runner(validate=RunResult(1, out, ""))
    findings, _ = tf_runner.run_checks(tmp_path, r, _which_ok)
    assert _regras(findings) == [("erro", "terraform_validate")]


def test_json_ilegivel_gera_erro(tmp_path):
    r = _runner(validate=RunResult(1, "isto não é json", "boom"))
    findings, _ = tf_runner.run_checks(tmp_path, r, _which_ok)
    assert _regras(findings) == [("erro", "terraform_validate")]


def test_sem_binario_nao_executa_e_informa_motivo(tmp_path):
    chamadas = []
    findings, info = tf_runner.run_checks(
        tmp_path, _runner(chamadas=chamadas), lambda _n: None
    )
    assert findings == []
    assert info["executadas"] is False
    assert info["motivo"]
    assert chamadas == []


def test_timeout_gera_erro_citando_120(tmp_path):
    def runner(args, cwd, timeout=120):
        raise subprocess.TimeoutExpired(args, timeout)

    findings, _ = tf_runner.run_checks(tmp_path, runner, _which_ok)
    assert _regras(findings) == [
        ("erro", "terraform_timeout"),
        ("erro", "terraform_timeout"),
    ]
    assert all("120" in f.mensagem for f in findings)


def test_audit_sem_binario_nao_depende_do_terraform(tmp_path):
    (tmp_path / "main.tf").write_text(
        'variable "x" {\n  description = "x"\n}\n', encoding="utf-8"
    )

    def runner_proibido(*a, **k):
        raise AssertionError("runner não deveria ser chamado sem binário")

    report = auditor.audit(str(tmp_path), runner=runner_proibido, which=lambda _n: None)
    assert report["verificacoes_terraform"]["executadas"] is False
    assert report["verificacoes_terraform"]["motivo"]
    assert report["aprovado"] is True
