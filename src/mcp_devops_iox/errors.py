"""Exceções próprias do servidor. O FastMCP as converte em resultado isError."""


class BlueprintError(ValueError):
    """Blueprint inexistente, descritor inválido ou erro de renderização."""


class ParametroError(ValueError):
    """Parâmetro ausente, com tipo errado ou desconhecido."""


class CaminhoInvalidoError(ValueError):
    """Caminho de blueprint inválido ou que escapa da raiz."""


class DestinoError(ValueError):
    """Diretório de destino vazio, inválido ou com conflitos."""


class AuditoriaError(ValueError):
    """Diretório de auditoria inválido ou inacessível."""
