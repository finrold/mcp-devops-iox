"""Testes de exemplo do auditor (Req 11, 12, 13, 15, 19.6). Sem terraform."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from mcp_devops_iox.auditor import audit
from mcp_devops_iox.errors import AuditoriaError

SEM_TF = lambda _: None  # noqa: E731


def rodar(raiz: Path, extras=None) -> dict:
    return audit(str(raiz), extras, which=SEM_TF)


def escrever(raiz: Path, nome: str, texto: str) -> Path:
    p = raiz / nome
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    return p


def regras(rel: dict, regra: str) -> list[dict]:
    return [a for a in rel["achados"] if a["regra"] == regra]


def sg(porta_ini, porta_fim, cidr="0.0.0.0/0", extra="") -> str:
    return (
        'resource "aws_security_group_rule" "r" {\n'
        '  type        = "ingress"\n'
        f"  from_port   = {porta_ini}\n"
        f"  to_port     = {porta_fim}\n"
        '  protocol    = "tcp"\n'
        f'  cidr_blocks = ["{cidr}"]\n'
        f"{extra}"
        "}\n"
    )


def test_projeto_limpo_aprovado(tmp_path):
    escrever(
        tmp_path,
        "main.tf",
        'variable "a" {\n  description = "ok"\n}\n'
        'output "b" {\n  description = "ok"\n  value = 1\n}\n',
    )
    rel = rodar(tmp_path)
    assert rel["aprovado"] is True
    assert rel["achados"] == []
    assert rel["totais"] == {"erro": 0, "alerta": 0}


def test_git_e_iox_com_linha_correta(tmp_path):
    escrever(
        tmp_path,
        "main.tf",
        '# ok\nsource = "git::https://x"\n\n# dono: iox\n',
    )
    rel = rodar(tmp_path)
    achados = regras(rel, "termo_bloqueado")
    assert {(a["linha"], a["severidade"]) for a in achados} == {(2, "erro"), (4, "erro")}
    assert rel["aprovado"] is False


@pytest.mark.parametrize("texto", ["iox_vpc", "vpc_iox", "iox-vpc"])
def test_iox_com_underscore_ou_hifen_gera_achado(tmp_path, texto):
    if "_" in texto:
        # '_' faz parte de [A-Za-z0-9_] mas o lookaround só bloqueia alfanuméricos
        pass
    escrever(tmp_path, "a.tf", f"# {texto}\n")
    assert len(regras(rodar(tmp_path), "termo_bloqueado")) == 1


@pytest.mark.parametrize("texto", ["ioxide", "audiox1"])
def test_iox_dentro_de_palavra_sem_achado(tmp_path, texto):
    escrever(tmp_path, "a.tf", f"# {texto}\n")
    assert regras(rodar(tmp_path), "termo_bloqueado") == []


def test_termos_extras_alfanumerico_e_literal(tmp_path):
    escrever(tmp_path, "a.tf", "# acme\n# acmecorp\n# cliente.com.br\n# clienteXcom\n")
    rel = rodar(tmp_path, ["acme", "cliente.com"])
    linhas = sorted(a["linha"] for a in regras(rel, "termo_bloqueado"))
    # 'acme' só na linha 1 (palavra inteira); literal 'cliente.com' só na 3
    assert linhas == [1, 3]


def test_case_insensitive(tmp_path):
    escrever(tmp_path, "a.tf", "# IOX\n# Git::x\n")
    assert len(regras(rodar(tmp_path), "termo_bloqueado")) == 2


@pytest.mark.parametrize(
    "texto",
    [
        'variable "a" {\n  type = string\n}\n',
        'variable "a" {\n  description = ""\n}\n',
        'output "o" {\n  value = 1\n}\n',
        'output "o" {\n  description = ""\n  value = 1\n}\n',
    ],
)
def test_description_ausente_ou_vazia(tmp_path, texto):
    escrever(tmp_path, "a.tf", texto)
    rel = rodar(tmp_path)
    achados = regras(rel, "description_ausente")
    assert len(achados) == 1
    assert achados[0]["severidade"] == "erro"
    assert achados[0]["linha"] == 1
    assert rel["aprovado"] is False


def test_porta_22_aberta_e_alerta_aprovado_continua(tmp_path):
    escrever(tmp_path, "a.tf", sg(22, 22))
    rel = rodar(tmp_path)
    achados = regras(rel, "porta_sensivel_aberta")
    assert len(achados) == 1
    assert achados[0]["severidade"] == "alerta"
    assert "22" in achados[0]["mensagem"]
    assert achados[0]["linha"] == 6
    assert rel["aprovado"] is True
    assert rel["totais"] == {"erro": 0, "alerta": 1}


def test_porta_8080_sem_achado(tmp_path):
    escrever(tmp_path, "a.tf", sg(8080, 8080))
    assert regras(rodar(tmp_path), "porta_sensivel_aberta") == []


def test_egress_aberto_sem_achado(tmp_path):
    texto = sg(22, 22).replace('"ingress"', '"egress"')
    escrever(tmp_path, "a.tf", texto)
    assert regras(rodar(tmp_path), "porta_sensivel_aberta") == []


def test_intervalo_20_30_cobre_porta_22(tmp_path):
    escrever(tmp_path, "a.tf", sg(20, 30))
    achados = regras(rodar(tmp_path), "porta_sensivel_aberta")
    assert len(achados) == 1
    assert "22" in achados[0]["mensagem"]


def test_diretorio_inexistente(tmp_path):
    with pytest.raises(AuditoriaError):
        rodar(tmp_path / "nao_existe")


def test_sem_arquivos_tf_gera_alerta(tmp_path):
    rel = rodar(tmp_path)
    achados = regras(rel, "sem_arquivos_tf")
    assert len(achados) == 1
    assert achados[0]["severidade"] == "alerta"
    assert rel["aprovado"] is True


def test_tf_em_subdiretorio_e_varrido(tmp_path):
    escrever(tmp_path, "mod/sub/a.tf", "# iox\n")
    rel = rodar(tmp_path)
    achados = regras(rel, "termo_bloqueado")
    assert len(achados) == 1
    assert achados[0]["arquivo"].endswith("a.tf")


def test_arquivo_nao_tf_ignorado(tmp_path):
    escrever(tmp_path, "notas.md", "iox git::\n")
    escrever(tmp_path, "main.tf", "# limpo\n")
    rel = rodar(tmp_path)
    assert rel["achados"] == []


def test_auditoria_nao_modifica_arquivos(tmp_path):
    escrever(tmp_path, "a.tf", "# iox\n" + sg(22, 22))
    escrever(tmp_path, "sub/b.tf", 'variable "x" {}\n')

    def snapshot():
        return {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(tmp_path.rglob("*"))
            if p.is_file()
        }

    antes = snapshot()
    rodar(tmp_path)
    assert snapshot() == antes


def test_verificacoes_terraform_nao_executadas_com_motivo(tmp_path):
    escrever(tmp_path, "a.tf", "# ok\n")
    vt = rodar(tmp_path)["verificacoes_terraform"]
    assert vt["executadas"] is False
    assert isinstance(vt["motivo"], str) and vt["motivo"]
