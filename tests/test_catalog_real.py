"""Testes de exemplo do catálogo usando o blueprint real (Req 5, 6, 19.2, 19.3)."""
from __future__ import annotations

import pytest

from mcp_devops_iox.catalog import detail_blueprint, list_blueprints
from mcp_devops_iox.errors import BlueprintError, CaminhoInvalidoError
from mcp_devops_iox.server import BLUEPRINTS_DIR

CAMINHO = "aws/landing-zone/padrao"


def test_listagem_sem_filtro_contem_landing_zone():
    res = list_blueprints(BLUEPRINTS_DIR)
    itens = {i["caminho"]: i for i in res["blueprints"]}
    assert CAMINHO in itens
    assert itens[CAMINHO]["description"]


def test_listagem_com_provider_aws():
    res = list_blueprints(BLUEPRINTS_DIR, provider="aws")
    caminhos = [i["caminho"] for i in res["blueprints"]]
    assert CAMINHO in caminhos
    assert all(c.startswith("aws/") for c in caminhos)


def test_listagem_provider_inexistente_retorna_lista_vazia():
    res = list_blueprints(BLUEPRINTS_DIR, provider="inexistente")
    assert res["blueprints"] == []


def test_detalhar_landing_zone_padrao():
    det = detail_blueprint(BLUEPRINTS_DIR, CAMINHO)
    assert det["caminho"] == CAMINHO
    params = {p["name"]: p for p in det["parameters"]}

    assert params["nome_projeto"]["type"] == "string"
    assert params["nome_projeto"]["required"] is True
    assert params["regiao"]["type"] == "string"
    assert params["regiao"]["default"] == "sa-east-1"
    assert params["regiao"]["required"] is False
    assert params["cidr_vpc"]["default"] == "10.0.0.0/16"
    assert params["zonas"]["type"] == "list"
    assert params["zonas"]["default"] == ["sa-east-1a", "sa-east-1b"]
    assert params["tags_obrigatorias"]["type"] == "map"
    assert params["tags_obrigatorias"]["default"] == {}
    assert params["com_vpn"]["type"] == "bool"
    assert params["com_vpn"]["default"] is False
    assert params["cidrs_on_premise"]["type"] == "list"
    assert det["conditional_files"] == {"vpn.tf.j2": "com_vpn"}


def test_detalhar_caminho_inexistente_cita_caminho():
    caminho = "aws/landing-zone/nao-existe"
    with pytest.raises(BlueprintError, match=caminho):
        detail_blueprint(BLUEPRINTS_DIR, caminho)


def test_detalhar_caminho_com_dotdot_e_invalido():
    with pytest.raises(CaminhoInvalidoError):
        detail_blueprint(BLUEPRINTS_DIR, "aws/../padrao")
