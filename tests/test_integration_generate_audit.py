"""Integração geração + auditoria com o blueprint real (Req 10.4)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import mcp_devops_iox
from mcp_devops_iox import auditor, generator, tf_runner

ROOT = Path(mcp_devops_iox.__file__).parent / "blueprints"
CAMINHO = "aws/landing-zone/padrao"
BASE = {"nome_projeto": "demo"}
VPN = {
    **BASE,
    "com_vpn": True,
    "ip_publico_on_premise": "203.0.113.10",
    "cidrs_on_premise": ["10.10.0.0/16"],
}
PROIBIDAS = {"termo_bloqueado", "description_ausente"}


@pytest.mark.parametrize("parametros", [BASE, VPN], ids=["defaults", "com_vpn"])
def test_blueprint_gerado_e_aprovado_pelo_auditor(tmp_path, parametros):
    destino = tmp_path / "out"
    generator.generate(ROOT, CAMINHO, str(destino), dict(parametros))

    rel = auditor.audit(str(destino), which=lambda _: None)

    regras = {a["regra"] for a in rel["achados"]}
    assert not (regras & PROIBIDAS), rel["achados"]
    assert rel["totais"]["erro"] == 0, rel["achados"]
    assert rel["aprovado"] is True


@pytest.mark.skipif(shutil.which("terraform") is None, reason="terraform ausente do PATH")
def test_saida_gerada_passa_terraform_fmt(tmp_path):
    destino = tmp_path / "out"
    generator.generate(ROOT, CAMINHO, str(destino), dict(VPN))

    def so_fmt(args, cwd, timeout=tf_runner.TIMEOUT_PADRAO):
        if args[1] == "fmt":
            return tf_runner.run(args, cwd, timeout)
        return tf_runner.RunResult(0, "", "")

    findings, info = tf_runner.run_checks(destino, runner=so_fmt)

    assert info["executadas"] is True
    assert [f for f in findings if f.regra == "terraform_fmt"] == []
