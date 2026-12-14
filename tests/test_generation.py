"""Testes de exemplo para generator.generate com o blueprint real."""

from __future__ import annotations

from pathlib import Path

import pytest

import mcp_devops_iox
from mcp_devops_iox import generator
from mcp_devops_iox.errors import DestinoError, ParametroError

ROOT = Path(mcp_devops_iox.__file__).parent / "blueprints"
CAMINHO = "aws/landing-zone/padrao"
BASE = {"nome_projeto": "demo"}


def _gerar(destino, parametros=None):
    return generator.generate(ROOT, CAMINHO, str(destino), parametros if parametros is not None else dict(BASE))


def _nomes(destino: Path) -> set[str]:
    return {p.name for p in destino.iterdir()} if destino.exists() else set()


def test_sem_vpn_nao_gera_vpn_tf(tmp_path):
    dest = tmp_path / "out"
    _gerar(dest, {**BASE, "com_vpn": False})
    assert _nomes(dest) == {"main.tf", "variables.tf", "outputs.tf"}


def test_com_vpn_gera_vpn_tf(tmp_path):
    dest = tmp_path / "out"
    _gerar(
        dest,
        {**BASE, "com_vpn": True, "ip_publico_on_premise": "200.1.2.3", "cidrs_on_premise": ["192.168.0.0/16"]},
    )
    assert _nomes(dest) == {"main.tf", "variables.tf", "outputs.tf", "vpn.tf"}


def test_nome_projeto_ausente(tmp_path):
    dest = tmp_path / "out"
    with pytest.raises(ParametroError):
        _gerar(dest, {})
    assert _nomes(dest) == set()


def test_destino_aninhado_inexistente_e_criado(tmp_path):
    dest = tmp_path / "a" / "b" / "c"
    _gerar(dest)
    assert dest.is_dir() and (dest / "main.tf").is_file()


def test_conflito_nao_altera_nada(tmp_path):
    dest = tmp_path / "out"
    dest.mkdir()
    existente = dest / "main.tf"
    existente.write_text("original", encoding="utf-8")
    with pytest.raises(DestinoError):
        _gerar(dest)
    assert existente.read_text(encoding="utf-8") == "original"
    assert _nomes(dest) == {"main.tf"}


@pytest.mark.parametrize("destino", ["", "   "])
def test_destino_em_branco(destino):
    with pytest.raises(DestinoError):
        _gerar(destino)


def test_determinismo(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _gerar(a)
    _gerar(b)
    assert _nomes(a) == _nomes(b)
    for nome in _nomes(a):
        assert (a / nome).read_bytes() == (b / nome).read_bytes()


def test_parametro_desconhecido(tmp_path):
    dest = tmp_path / "out"
    with pytest.raises(ParametroError):
        _gerar(dest, {**BASE, "inexistente": 1})
    assert _nomes(dest) == set()


def test_tipo_errado(tmp_path):
    dest = tmp_path / "out"
    with pytest.raises(ParametroError):
        _gerar(dest, {**BASE, "com_vpn": "sim"})
    assert _nomes(dest) == set()


def test_retorna_caminhos_absolutos(tmp_path):
    dest = tmp_path / "out"
    caminhos = _gerar(dest)
    assert isinstance(caminhos, list) and caminhos
    for c in caminhos:
        assert Path(c).is_absolute()
        assert Path(c).is_file()
