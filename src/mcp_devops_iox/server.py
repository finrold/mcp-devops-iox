"""Servidor MCP (stdio) do mcp-devops-iox.

Este módulo só registra funções no FastMCP e injeta os diretórios de dados do
pacote. A lógica fica em catalog, generator, auditor, rules e prompts.
Nada deve ser escrito em stdout: o canal é o protocolo JSON-RPC. Logs vão
para stderr.
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import auditor, catalog, generator, prompts, rules
#from mcp_devops_iox import auditor, catalog, generator, prompts, rules

BLUEPRINTS_DIR = Path(__file__).parent / "blueprints"
RULES_DIR = Path(__file__).parent / "rules"

mcp = FastMCP("mcp-devops-iox")


@mcp.resource("governanca://regras")
def governanca_regras() -> str:
    """Regras de governança da IOX, concatenadas em ordem alfabética."""
    return rules.read_rules(RULES_DIR)


@mcp.prompt()
def grill_me_arquitetura(orgao: str, sistema: str) -> str:
    """Entrevista guiada de arquitetura para um órgão e um sistema."""
    return prompts.render_prompt(orgao, sistema)


@mcp.tool()
def listar_blueprints(provider: str | None = None) -> dict:
    """Lista os blueprints disponíveis.

    Use `provider` (por exemplo "aws") para filtrar pelo primeiro segmento do
    caminho. Retorna {"blueprints": [{"caminho", "description"}], "avisos": [...]}.
    Descritores inválidos são omitidos e aparecem em "avisos". Um provider sem
    blueprints devolve lista vazia, sem erro.
    """
    return catalog.list_blueprints(BLUEPRINTS_DIR, provider)


@mcp.tool()
def detalhar_blueprint(caminho_blueprint: str) -> dict:
    """Detalha um blueprint: descrição, parâmetros e arquivos condicionais.

    `caminho_blueprint` tem o formato "<provider>/<categoria>/<padrao>".
    Erros: caminho inválido (segmentos "..", absoluto, fora de três níveis ou
    fora da raiz de blueprints), blueprint inexistente ou descritor inválido.
    """
    return catalog.detail_blueprint(BLUEPRINTS_DIR, caminho_blueprint)


@mcp.tool()
def gerar_blueprint(
    caminho_blueprint: str, diretorio_destino: str, parametros: dict
) -> list[str]:
    """Gera arquivos Terraform de um blueprint em `diretorio_destino`.

    `parametros` é um mapa nome -> valor, com os tipos declarados no
    descritor. Retorna os caminhos absolutos dos arquivos criados. Nada é
    escrito se houver erro. Erros: caminho inválido, blueprint inexistente,
    destino vazio, parâmetros ausentes, desconhecidos ou de tipo errado,
    variável indefinida em template, ou arquivo já existente no destino.
    """
    return generator.generate(
        BLUEPRINTS_DIR, caminho_blueprint, diretorio_destino, parametros
    )


@mcp.tool()
def auditar_entrega(
    diretorio_projeto: str, termos_extras_bloqueados: list[str] | None = None
) -> dict:
    """Audita os arquivos .tf de um projeto, sem modificá-lo.

    Verifica termos bloqueados ("git::", "iox" e os extras informados),
    `description` em variable/output, portas sensíveis abertas a 0.0.0.0/0 e
    `terraform validate` quando o Terraform está disponível. Retorna o
    relatório com achados, totais e `aprovado` (verdadeiro sem achados de
    severidade erro). Erro: diretório inexistente ou inválido.
    """
    return auditor.audit(diretorio_projeto, termos_extras_bloqueados)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
