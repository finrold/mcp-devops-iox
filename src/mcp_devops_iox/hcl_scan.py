"""Scanner minimo de HCL (apenas stdlib) para a auditoria de arquivos ``.tf``.

Nao e um parser completo. Ele mascara comentarios, strings e heredocs e usa
contagem de chaves sobre o texto mascarado para localizar blocos.

API publica
-----------
``mask(text) -> str``
    Texto de mesmo comprimento, com comentarios, conteudo de strings e heredocs
    trocados por espacos. Quebras de linha e posicoes sao preservadas.

``find_blocks(text, tipos=None, nested=False) -> list[Block]``
    Lista blocos em ordem de aparicao no arquivo. Sem ``nested``, apenas os de
    nivel superior. Com ``nested=True``, tambem os aninhados (``ingress``,
    ``dynamic``, ``lifecycle`` etc.). ``tipos`` (conjunto de str) filtra pelo
    tipo do bloco; ``None`` aceita qualquer tipo. O filtro nao altera a
    hierarquia: ``parent`` continua apontando para o bloco real que contem.

``Block``
    ``type``, ``labels``, ``name`` (ultimo rotulo ou None), ``line`` (1-based,
    linha do cabecalho), ``start`` (offset do cabecalho), ``body_start`` /
    ``body_end`` (offsets em ``text``: logo apos ``{`` e posicao do ``}``),
    ``body`` (texto original entre as chaves), ``body_line`` (linha de
    ``body_start``), ``depth`` (0 = nivel superior) e ``parent``.

    ``block.direct_body``: ``body`` com os sub-blocos (cabecalho ate ``}``)
    trocados por espacos, preservando quebras de linha. Tem o mesmo tamanho e
    os mesmos offsets de ``body``, entao um indice ``i`` de ``direct_body``
    corresponde a ``text[block.body_start + i]`` e a linha
    ``block.line_of(i)``. Comentarios e strings NAO sao mascarados nele
    (use-o para procurar literais como ``0.0.0.0/0``); comentarios devem ser
    ignorados por quem busca, ver ``direct_body_masked``.

    ``block.direct_body_masked``: igual, mas a partir do texto mascarado.

    ``block.attributes()``: atributos ``nome = valor`` no nivel 1 do bloco
    (fora de sub-blocos), como ``dict[str, Attribute]``.

``Attribute``
    ``name``, ``value`` (texto original, sem espacos nas pontas), ``line``
    (1-based, absoluta no arquivo), ``start`` / ``end`` (offsets absolutos) e
    ``string_value()``: conteudo de uma string literal ``"..."`` ou de um
    heredoc, ou ``None`` se o valor nao for literal (ex.: ``var.x``).

Limitacoes: aspas aninhadas dentro de ``${ ... }`` nao sao interpretadas;
cabecalhos de bloco devem comecar no inicio da linha (apos espacos); blocos
sem ``}`` correspondente sao ignorados.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field

__all__ = ["mask", "find_blocks", "Block", "Attribute"]

_HEREDOC_RE = re.compile(r"<<(-?)([A-Za-z_][A-Za-z0-9_]*)[ \t]*(?=\r?\n)")
_HEADER_RE = re.compile(
    r'^[ \t]*([A-Za-z_][A-Za-z0-9_-]*)'
    r'((?:[ \t]+(?:"[^"\n]*"|[A-Za-z_][A-Za-z0-9_-]*))*)'
    r"[ \t]*\{",
    re.MULTILINE,
)
_LABEL_RE = re.compile(r'"([^"\n]*)"|([A-Za-z_][A-Za-z0-9_-]*)')
_ATTR_RE = re.compile(r"[ \t]*([A-Za-z_][A-Za-z0-9_-]*)[ \t]*=(?![=>~])")


def _scan(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Retorna (texto mascarado, spans de heredoc (inicio do ``<<``, fim))."""
    out = list(text)
    spans: list[tuple[int, int]] = []
    n = len(text)

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] not in "\r\n":
                out[k] = " "

    i = 0
    while i < n:
        c = text[i]
        if c == "#" or text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j == -1 else j
            blank(i, j)
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            blank(i, j)
            i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] not in '"\n':
                j += 2 if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n" else 1
            blank(i + 1, min(j, n))
            i = j + 1 if j < n and text[j] == '"' else j
        elif c == "<" and (m := _HEREDOC_RE.match(text, i)):
            marker = m.group(2)
            pos = m.end() + 1 if text[m.end()] == "\n" else m.end() + 2
            end = n
            line_start = pos
            while line_start <= n:
                nl = text.find("\n", line_start)
                line_end = n if nl == -1 else nl
                if text[line_start:line_end].strip() == marker:
                    end = line_end
                    break
                if nl == -1:
                    break
                line_start = nl + 1
            blank(m.end(), end)
            spans.append((i, end))
            i = end
        else:
            i += 1
    return "".join(out), spans


def mask(text: str) -> str:
    """Substitui por espacos comentarios, conteudo de strings e heredocs.

    Mantem as aspas das strings, o marcador de abertura do heredoc
    (``<<EOT``), as quebras de linha e o comprimento total do texto.
    """
    return _scan(text)[0]


@dataclass
class Attribute:
    """Atributo ``nome = valor`` de nivel 1 de um bloco."""

    name: str
    value: str
    line: int
    start: int
    end: int

    def string_value(self) -> str | None:
        """Conteudo literal de ``"..."`` ou heredoc; ``None`` se nao literal."""
        v = self.value
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"' and '"' not in v[1:-1].replace('\\"', ""):
            return v[1:-1]
        m = _HEREDOC_RE.match(v)
        if m:
            body = v[m.end() + 1 :]
            lines = body.split("\n")
            return "\n".join(lines[:-1]) if len(lines) > 1 else ""
        return None


@dataclass(eq=False)
class Block:
    """Bloco HCL. Ver docstring do modulo para o significado dos campos."""

    type: str
    labels: tuple[str, ...]
    line: int
    start: int
    body_start: int
    body_end: int
    body: str
    body_line: int
    depth: int
    parent: "Block | None" = None
    _text: str = field(default="", repr=False)
    _masked: str = field(default="", repr=False)
    _spans: list = field(default_factory=list, repr=False)
    _end: int = field(default=0, repr=False)  # offset apos o ``}``
    _children: list = field(default_factory=list, repr=False)

    @property
    def name(self) -> str | None:
        return self.labels[-1] if self.labels else None

    @property
    def end(self) -> int:
        """Offset logo apos o ``}`` de fechamento."""
        return self._end

    def line_of(self, rel_offset: int) -> int:
        """Linha (1-based) do indice ``rel_offset`` de ``body``/``direct_body``."""
        return self.body_line + self.body.count("\n", 0, rel_offset)

    def _blank_children(self, source: str) -> str:
        base = self.body_start
        chars = list(source[base : self.body_end])
        for ch in self._children:
            for k in range(ch.start - base, ch._end - base):
                if chars[k] not in "\r\n":
                    chars[k] = " "
        return "".join(chars)

    @property
    def direct_body(self) -> str:
        """``body`` original sem sub-blocos (mesmo tamanho e offsets)."""
        return self._blank_children(self._text)

    @property
    def direct_body_masked(self) -> str:
        """Como ``direct_body``, mas sobre o texto mascarado."""
        return self._blank_children(self._masked)

    def attributes(self) -> dict[str, Attribute]:
        """Atributos de nivel 1 (fora de sub-blocos e de ``{}``/``[]``/``()``)."""
        masked = self.direct_body_masked
        base = self.body_start
        attrs: dict[str, Attribute] = {}
        n = len(masked)
        pos = 0
        while pos < n:
            nl = masked.find("\n", pos)
            line_end = n if nl == -1 else nl
            m = _ATTR_RE.match(masked, pos, line_end)
            if not m:
                pos = line_end + 1
                continue
            # estende o valor ate o fim da instrucao (balanceando delimitadores)
            depth = 0
            j = m.end()
            hd_end = 0
            while j < n:
                ch = masked[j]
                if ch in "{[(":
                    depth += 1
                elif ch in "}])":
                    depth -= 1
                elif ch == "\n" and depth <= 0:
                    hd = next(
                        (s for s in self._spans if s[0] < base + j < s[1] and s[0] >= base),
                        None,
                    )
                    if hd is None:
                        break
                    j = hd_end = hd[1] - base
                    continue
                j += 1
            # comentarios no fim do valor ficam de fora (usa o texto mascarado)
            j_end = max(len(masked[:j].rstrip()), hd_end)
            raw = self._text[base + m.end() : base + max(j_end, m.end())]
            lead = len(raw) - len(raw.lstrip())
            value = raw.strip()
            a_start = base + m.end() + lead
            attrs.setdefault(
                m.group(1),
                Attribute(
                    m.group(1),
                    value,
                    self._text.count("\n", 0, base + m.start(1)) + 1,
                    base + m.start(1),
                    a_start + len(value),
                ),
            )
            pos = j + 1
        return attrs


def _match_brace(masked: str, open_idx: int) -> int:
    depth = 0
    for k in range(open_idx, len(masked)):
        ch = masked[k]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return k
    return -1


def find_blocks(
    text: str,
    tipos: set[str] | frozenset[str] | None = None,
    nested: bool = False,
) -> list[Block]:
    """Localiza blocos HCL em ``text``, em ordem de aparicao.

    Args:
        text: conteudo original do arquivo.
        tipos: se informado, devolve so blocos desses tipos (ex.:
            ``{"variable", "output"}``). ``None`` aceita qualquer tipo.
        nested: ``False`` devolve so blocos de nivel superior; ``True`` inclui
            os aninhados (``ingress``, ``egress``, ``dynamic``...).
    """
    masked, spans = _scan(text)
    blocks: list[Block] = []
    pos = 0
    stack: list[Block] = []
    while True:
        m = _HEADER_RE.search(masked, pos)
        if not m:
            break
        open_idx = m.end() - 1
        close = _match_brace(masked, open_idx)
        start = m.start(1)
        if close == -1:
            pos = m.end()
            continue
        while stack and stack[-1]._end <= start:
            stack.pop()
        # rotulos vem do texto original (strings estao mascaradas)
        labels = tuple(
            lm.group(1) if lm.group(1) is not None else lm.group(2)
            for lm in _LABEL_RE.finditer(text, m.end(1), open_idx)
        )
        parent = stack[-1] if stack else None
        b = Block(
            type=m.group(1),
            labels=labels,
            line=text.count("\n", 0, start) + 1,
            start=start,
            body_start=open_idx + 1,
            body_end=close,
            body=text[open_idx + 1 : close],
            body_line=text.count("\n", 0, open_idx + 1) + 1,
            depth=len(stack),
            parent=parent,
            _text=text,
            _masked=masked,
            _spans=spans,
            _end=close + 1,
        )
        if parent is not None:
            parent._children.append(b)
        stack.append(b)
        blocks.append(b)
        pos = open_idx + 1  # continua dentro do corpo para achar aninhados
    return [
        b
        for b in blocks
        if (nested or b.depth == 0) and (tipos is None or b.type in tipos)
    ]
