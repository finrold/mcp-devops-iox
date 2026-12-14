"""Auditor de entrega: varredura de arquivos .tf e geração de achados."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import tf_runner
from .errors import AuditoriaError
from .hcl_scan import Block, find_blocks
from .models import Finding

BASE_TERMS: tuple[str, ...] = ("git::", "iox")

_ALNUM_TERM = re.compile(r"[A-Za-z0-9_]+", re.ASCII)


# ---------------------------------------------------------------------------
# Termos bloqueados (Req 11)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompiledTerm:
    """Termo bloqueado com o padrão regex já compilado."""

    termo: str
    pattern: re.Pattern[str]


def compile_terms(extras: list[str] | None) -> list[CompiledTerm]:
    """Compila os termos base (`git::`, `iox`) e os extras.

    Extras têm as pontas aparadas, vazios são descartados e duplicatas
    (ignorando caixa) são removidas, mantendo a primeira ocorrência.
    """
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in [*BASE_TERMS, *(extras or [])]:
        termo = raw.strip()
        if not termo:
            continue
        chave = termo.lower()
        if chave in seen:
            continue
        seen.add(chave)
        ordered.append(termo)

    compiled: list[CompiledTerm] = []
    flags = re.IGNORECASE | re.ASCII
    for termo in ordered:
        escaped = re.escape(termo)
        if _ALNUM_TERM.fullmatch(termo):
            regex = rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"
        else:
            regex = escaped
        compiled.append(CompiledTerm(termo=termo, pattern=re.compile(regex, flags)))
    return compiled


def scan_terms(path: Path, text: str, terms: list[CompiledTerm]) -> list[Finding]:
    """Procura termos bloqueados em `text`, inclusive em comentários.

    Gera um achado `erro` / `termo_bloqueado` por ocorrência, com arquivo,
    linha (a partir de 1), termo configurado e trecho encontrado.
    """
    findings: list[Finding] = []
    arquivo = str(path)
    for numero, linha in enumerate(text.splitlines(), start=1):
        for term in terms:
            for match in term.pattern.finditer(linha):
                findings.append(
                    Finding(
                        severidade="erro",
                        regra="termo_bloqueado",
                        mensagem=(
                            f"Termo bloqueado '{term.termo}' encontrado "
                            f"('{match.group(0)}')."
                        ),
                        arquivo=arquivo,
                        linha=numero,
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# description obrigatória em variable e output (Req 12)
# ---------------------------------------------------------------------------


def scan_descriptions(path: Path, text: str) -> list[Finding]:
    """Exige `description` não vazia em blocos `variable` e `output`.

    Gera um achado `erro` / `description_ausente` quando o atributo está
    ausente, vazio ou só com espaços. Valores não literais (var, local etc.)
    contam como presentes.
    """
    findings: list[Finding] = []
    arquivo = str(path)
    for block in find_blocks(text, {"variable", "output"}):
        attr = block.attributes().get("description")
        if attr is not None:
            literal = attr.string_value()
            if literal is None or literal.strip():
                continue
        findings.append(
            Finding(
                severidade="erro",
                regra="description_ausente",
                mensagem=f'{block.type} "{block.name}" sem description.',
                arquivo=arquivo,
                linha=block.line,
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Portas sensíveis (Req 13)
# ---------------------------------------------------------------------------

SENSITIVE_PORTS: tuple[int, ...] = (22, 3389, 5432, 3306, 1433)
_OPEN_CIDR = "0.0.0.0/0"
_INT_LITERAL = re.compile(r"\d+")


def _literal_int(block: Block, nome: str) -> int | None:
    """Inteiro literal (com ou sem aspas) do atributo `nome`, ou None."""
    attr = block.attributes().get(nome)
    if attr is None:
        return None
    valor = attr.value.strip()
    if len(valor) >= 2 and valor[0] == valor[-1] == '"':
        valor = valor[1:-1].strip()
    return int(valor) if _INT_LITERAL.fullmatch(valor) else None


def _is_egress_block(block: Block) -> bool:
    if block.type == "egress":
        return True
    if block.type == "resource" and block.labels and block.labels[0].endswith(
        "_egress_rule"
    ):
        return True
    attr = block.attributes().get("type")
    return attr is not None and attr.string_value() == "egress"


def _open_cidr_offset(block: Block) -> int | None:
    """Índice em `direct_body` do primeiro `0.0.0.0/0` fora de comentário."""
    corpo = block.direct_body
    mascarado = block.direct_body_masked
    inicio = 0
    while (idx := corpo.find(_OPEN_CIDR, inicio)) != -1:
        # em string, a aspa de abertura sobrevive à máscara; em comentário não
        if idx > 0 and mascarado[idx - 1] == '"':
            return idx
        inicio = idx + 1
    return None


def scan_open_ports(path: Path, text: str) -> list[Finding]:
    """Alerta sobre `0.0.0.0/0` em regras que cobrem portas sensíveis.

    Ignora blocos de egress e valores não literais (ex.: `var.porta`).
    """
    findings: list[Finding] = []
    arquivo = str(path)
    for block in find_blocks(text, None, nested=True):
        if _is_egress_block(block):
            continue
        offset = _open_cidr_offset(block)
        if offset is None:
            continue

        protocolo_attr = block.attributes().get("protocol")
        protocolo = protocolo_attr.string_value() if protocolo_attr else None
        if protocolo is None and protocolo_attr is not None:
            protocolo = protocolo_attr.value.strip()
        protocolo = (protocolo or "").strip().lower()

        inicio = _literal_int(block, "from_port")
        fim = _literal_int(block, "to_port")
        unica = _literal_int(block, "port")
        if inicio is None and fim is None:
            inicio = fim = unica
        elif inicio is None:
            inicio = fim
        elif fim is None:
            fim = inicio

        if protocolo in ("-1", "all") or (inicio == 0 and fim == 65535):
            portas = list(SENSITIVE_PORTS)
        elif inicio is None or fim is None:
            continue
        else:
            portas = [p for p in SENSITIVE_PORTS if inicio <= p <= fim]

        linha = block.line_of(offset)
        for porta in portas:
            findings.append(
                Finding(
                    severidade="alerta",
                    regra="porta_sensivel_aberta",
                    mensagem=(
                        f"Porta sensível {porta} aberta para {_OPEN_CIDR}."
                    ),
                    arquivo=arquivo,
                    linha=linha,
                )
            )
    return findings


# ---------------------------------------------------------------------------
# Auditoria e relatório (Req 11.1, 11.7, 11.8, 15)
# ---------------------------------------------------------------------------

_IGNORED_DIRS = {".terraform", ".git"}


def _collect_tf_files(raiz: Path) -> list[Path]:
    arquivos = [
        p
        for p in raiz.rglob("*.tf")
        if p.is_file()
        and not _IGNORED_DIRS.intersection(p.relative_to(raiz).parts[:-1])
    ]
    return sorted(arquivos)


def _sort_key(f: Finding) -> tuple[bool, str, int, str]:
    return (f.arquivo is None, f.arquivo or "", f.linha or 0, f.regra)


def build_report(
    findings: list[Finding], tf_info: dict, avisos: list[str]
) -> dict:
    """Monta o relatório de auditoria a partir dos achados."""
    ordenados = sorted(findings, key=_sort_key)
    erros = sum(1 for f in ordenados if f.severidade == "erro")
    alertas = sum(1 for f in ordenados if f.severidade == "alerta")
    return {
        "aprovado": erros == 0,
        "totais": {"erro": erros, "alerta": alertas},
        "achados": [
            {
                "severidade": f.severidade,
                "regra": f.regra,
                "arquivo": f.arquivo,
                "linha": f.linha,
                "mensagem": f.mensagem,
            }
            for f in ordenados
        ],
        "verificacoes_terraform": {
            "executadas": bool(tf_info.get("executadas", False)),
            "motivo": tf_info.get("motivo"),
        },
        "avisos": list(avisos),
    }


def audit(
    diretorio: str,
    extras: list[str] | None = None,
    runner=tf_runner.run,
    which=shutil.which,
) -> dict:
    """Audita um diretório de projeto Terraform sem escrever nele."""
    raiz = Path(diretorio)
    if not raiz.exists() or not raiz.is_dir():
        raise AuditoriaError(
            f"Diretório de projeto inexistente ou não é um diretório: {diretorio}"
        )

    terms = compile_terms(extras)
    arquivos = _collect_tf_files(raiz)
    findings: list[Finding] = []
    avisos: list[str] = []

    if not arquivos:
        findings.append(
            Finding(
                severidade="alerta",
                regra="sem_arquivos_tf",
                mensagem=f"Nenhum arquivo .tf encontrado em {diretorio}.",
                arquivo=None,
                linha=None,
            )
        )

    for arquivo in arquivos:
        try:
            text = arquivo.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            avisos.append(f"Não foi possível ler {arquivo}: {exc}")
            continue
        findings.extend(scan_terms(arquivo, text, terms))
        findings.extend(scan_descriptions(arquivo, text))
        findings.extend(scan_open_ports(arquivo, text))

    tf_findings, tf_info = tf_runner.run_checks(raiz, runner, which)
    findings.extend(tf_findings)
    return build_report(findings, tf_info, avisos)
