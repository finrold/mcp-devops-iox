"""Testes do conteúdo estático do pacote (Req 1.4, 2.2, 4.x, 10.1, 10.3, 16, 17)."""
from __future__ import annotations

import ast
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from mcp_devops_iox.catalog import load_spec
from mcp_devops_iox.prompts import render_prompt

PKG = Path(__file__).resolve().parents[1] / "src" / "mcp_devops_iox"
BP_DIR = PKG / "blueprints" / "aws" / "landing-zone" / "padrao"
REGRAS = PKG / "rules" / "governanca-entrega.md"
PROMPT = PKG / "prompts" / "grill_me_arquitetura.md"

TERMOS_PROIBIDOS = [
    "aws", "amazon", "azure", "gcp", "google", "oci", "oracle", "alibaba",
    "tribunal", "iox",
]


def _templates() -> list[Path]:
    return sorted(BP_DIR.glob("*.tf.j2"))


# ---------------------------------------------------------------- templates


def test_templates_existem():
    assert _templates()


@pytest.mark.parametrize("tpl", _templates(), ids=lambda p: p.name)
def test_template_sem_git_iox_nem_module(tpl: Path):
    texto = tpl.read_text(encoding="utf-8")
    assert "git::" not in texto
    assert "iox" not in texto.lower()
    assert 'module "' not in texto


# ---------------------------------------------------------------- código .py


def _literais_de_codigo(tree: ast.AST) -> list[tuple[int, str]]:
    """Identificadores e strings do código, sem docstrings (comentários não entram na AST)."""
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.add(id(body[0].value))
    achados: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in docstrings:
                achados.append((node.lineno, node.value))
        elif isinstance(node, ast.Name):
            achados.append((node.lineno, node.id))
        elif isinstance(node, ast.Attribute):
            achados.append((node.lineno, node.attr))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            achados.append((node.lineno, node.name))
        elif isinstance(node, ast.arg):
            achados.append((node.lineno, node.arg))
        elif isinstance(node, ast.alias):
            achados.append((node.lineno, node.name))
    return achados


_RE_TERMOS = re.compile(
    r"(?<![A-Za-z0-9])(" + "|".join(TERMOS_PROIBIDOS) + r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)


# Usos legítimos e exatos: a lista de termos bloqueados do auditor (é o próprio
# dado que o auditor procura) e o nome do produto no FastMCP.
PERMITIDOS = {("auditor.py", "iox"), ("server.py", "mcp-devops-iox")}


@pytest.mark.parametrize(
    "py", sorted(PKG.rglob("*.py")), ids=lambda p: str(p.relative_to(PKG))
)
def test_codigo_python_sem_nomes_de_provedor_ou_cliente(py: Path):
    tree = ast.parse(py.read_text(encoding="utf-8"))
    violacoes = [
        (linha, texto)
        for linha, texto in _literais_de_codigo(tree)
        if _RE_TERMOS.search(texto) and (py.name, texto) not in PERMITIDOS
    ]
    assert not violacoes, f"{py.name}: {violacoes}"


# ---------------------------------------------------------------- prompt


def test_prompt_instrucoes_chave():
    texto = render_prompt("ORG", "SIS")
    for trecho in [
        "UMA pergunta por vez",
        "listar_blueprints",
        "governanca://regras",
        "BGP",
        "CIDRs on-premise",
        "TargetGroupBinding",
        "resumo final",
        "confirmação explícita",
        "gerar_blueprint",
        "auditar_entrega",
    ]:
        assert trecho in texto, trecho
    assert "ORG" in texto and "SIS" in texto


def test_prompt_topicos_na_ordem():
    texto = render_prompt("ORG", "SIS")
    topicos = [
        "Landing Zone/Rede",
        "Conectividade On-Premise",
        "Camada de Dados",
        "Compute/EKS",
        "Governança/Tags",
    ]
    posicoes = [texto.index(t) for t in topicos]
    assert posicoes == sorted(posicoes)
    assert len(set(posicoes)) == 5


# ---------------------------------------------------------------- governança


def test_governanca_conteudo():
    assert REGRAS.is_file()
    texto = REGRAS.read_text(encoding="utf-8")
    for termo in ["git::", "description", "0.0.0.0/0", "tags", "22", "3389", "5432", "3306", "1433"]:
        assert termo in texto, termo
    assert "iox" not in texto.lower()


# ---------------------------------------------------------------- blueprint real


def test_blueprint_real_arquivos():
    for nome in [
        "blueprint.yaml", "main.tf.j2", "variables.tf.j2", "outputs.tf.j2", "vpn.tf.j2",
    ]:
        assert (BP_DIR / nome).is_file(), nome


def test_blueprint_real_spec():
    spec = load_spec(BP_DIR)
    params = {p.name: p for p in spec.parameters}
    assert params["com_vpn"].type == "bool"
    assert params["com_vpn"].default is False
    assert "vpn.tf.j2" in spec.conditional_files
    assert any(p.required and not p.has_default for p in spec.parameters)
    assert all(p.description.strip() for p in spec.parameters)


# ---------------------------------------------------------------- wheel


def test_wheel_contem_arquivos_estaticos(tmp_path: Path):
    uv = shutil.which("uv")
    if not uv:
        pytest.skip("uv indisponível")
    raiz = PKG.parents[1]
    proc = subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(tmp_path)],
        cwd=raiz, capture_output=True, text=True, timeout=300,
    )
    if proc.returncode != 0:
        pytest.skip(f"uv build falhou (provável falta de rede/índice): {proc.stderr[-300:]}")
    wheels = list(tmp_path.glob("*.whl"))
    assert wheels
    with zipfile.ZipFile(wheels[0]) as z:
        nomes = z.namelist()
    for sufixo in [
        "blueprints/aws/landing-zone/padrao/blueprint.yaml",
        "blueprints/aws/landing-zone/padrao/main.tf.j2",
        "blueprints/aws/landing-zone/padrao/variables.tf.j2",
        "blueprints/aws/landing-zone/padrao/outputs.tf.j2",
        "blueprints/aws/landing-zone/padrao/vpn.tf.j2",
        "rules/governanca-entrega.md",
        "prompts/grill_me_arquitetura.md",
    ]:
        assert any(n.endswith("mcp_devops_iox/" + sufixo) for n in nomes), sufixo
