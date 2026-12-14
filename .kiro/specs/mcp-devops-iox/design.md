# Design Document

## Overview

O `mcp-devops-iox` é um pacote Python que expõe, via FastMCP e transporte `stdio`, um resource (`governanca://regras`), um prompt (`grill_me_arquitetura`) e quatro tools (`listar_blueprints`, `detalhar_blueprint`, `gerar_blueprint`, `auditar_entrega`). Todo conhecimento de arquitetura fica em arquivos de dados dentro do pacote (`blueprints/`, `rules/`, `prompts/`). O código Python só implementa mecanismos: descobrir blueprints, validar parâmetros, renderizar templates, varrer arquivos `.tf`.

### Decisões principais

| Decisão | Escolha | Motivo |
|---|---|---|
| Núcleo versus camada MCP | Módulos puros (`catalog`, `generator`, `auditor`, `rules`) recebem diretórios raiz como argumento. `server.py` só registra funções no FastMCP e injeta os diretórios do pacote. | Permite testar com árvores temporárias geradas, sem depender dos blueprints reais. |
| Localização dos dados | `blueprints/`, `rules/` e `prompts/` ficam dentro de `src/mcp_devops_iox/`. | O `hatchling` inclui os arquivos do pacote no wheel, e `Path(__file__)` funciona instalado ou em modo editável. |
| Prompt como arquivo | O texto de `grill_me_arquitetura` fica em `prompts/grill_me_arquitetura.md`, com `string.Template.safe_substitute`. | O texto evolui sem alterar código, e não é misturado ao resource de governança. A substituição é de passada única, então `orgao` e `sistema` nunca são reinterpretados. |
| Erros | Exceções `ValueError` próprias (`BlueprintError`, `ParametroError`, `CaminhoInvalidoError`, `DestinoError`, `AuditoriaError`). O FastMCP as converte em resultado `isError` com a mensagem. | Mensagens claras para o Agente, sem formato de erro paralelo. |
| Geração em duas fases | Valida, renderiza tudo em memória, checa conflitos e só então escreve. Em falha de escrita, remove os arquivos já criados. | Garante "nenhum arquivo escrito" em todos os erros (Req 7, 8). |
| Jinja2 | `SandboxedEnvironment` com `StrictUndefined`, `trim_blocks`, `lstrip_blocks`, `keep_trailing_newline` e sem `autoescape`. Sem funções de tempo ou aleatoriedade no contexto. | `StrictUndefined` é exigido (Req 8.1). A sandbox é defesa em profundidade, e o contexto determinístico garante a saída idêntica (Req 8.3). |
| Scanner HCL próprio | Mascaramento de comentários, strings e heredocs seguido de contagem de chaves, em stdlib. | A lista de dependências é fixa (`mcp[cli]`, `jinja2`, `pyyaml`). Um parser HCL completo exigiria uma dependência nova. |
| Saída do `validate` | `terraform validate -json -no-color`, com classificação dos diagnósticos. | O JSON permite separar falta de `init` (alerta) de erro de sintaxe (erro), conforme Req 14.4 e 14.5. |
| Ingress apenas na auditoria de portas | Blocos de egress são ignorados na verificação de `0.0.0.0/0`. | Egress aberto é padrão na maioria dos projetos e geraria alertas em todo Security Group. Isso refina o Req 13, que fala em "regra de rede" sem distinguir direção. |

### Fatos verificados

Com Terraform 1.17.3 neste ambiente, `terraform validate -json` sem `init` em uma configuração com `required_providers` retorna `valid: false` e um diagnóstico de severidade `error` com `summary` igual a `Missing required provider` e `detail` contendo `terraform init`. Um bloco não fechado retorna `summary` igual a `Unclosed configuration block`. A classificação do Req 14.5 se apoia nesse formato.

### Limitações aceitas

- A busca de termos alfanuméricos usa `(?<![A-Za-z0-9])<termo>(?![A-Za-z0-9])` e não `\b`, porque `\b` trata `_` como parte da palavra. Assim `iox` corresponde a `iox_vpc`, `vpc_iox`, `iox-prod` e `"iox"`, e não corresponde a `ioxide` nem a `audiox1`. Um termo que aparece colado a letras ou dígitos (como `ioxide`) continua sem achado, o que pode deixar passar nomes concatenados sem separador.
- A auditoria de portas só avalia valores numéricos literais. Valores como `from_port = var.porta` não são resolvidos e não geram achado.
- O CIDR IPv6 `::/0` não é avaliado, pois o Req 13 cita apenas `0.0.0.0/0`.
- O scanner HCL não interpreta aspas aninhadas dentro de `${ ... }` em strings.

## Architecture

```mermaid
flowchart LR
    Kiro[Kiro / Agente] -- stdio JSON-RPC --> Server[server.py<br/>FastMCP]
    Server --> Rules[rules.py]
    Server --> Prompts[prompts.py]
    Server --> Catalog[catalog.py]
    Server --> Generator[generator.py]
    Server --> Auditor[auditor.py]
    Generator --> Catalog
    Rules --> RulesDir[(rules/*.md)]
    Prompts --> PromptsDir[(prompts/*.md)]
    Catalog --> BpDir[(blueprints/provider/categoria/padrao/<br/>blueprint.yaml + *.tf.j2)]
    Generator --> Dest[(Diretorio_Destino<br/>*.tf)]
    Auditor --> Proj[(Diretorio_Projeto<br/>*.tf)]
    Auditor -. subprocess sem shell .-> TF[terraform fmt / validate]
```

### Estrutura do repositório

```text
mcp-devops-iox/
├── pyproject.toml
├── README.md
├── src/mcp_devops_iox/
│   ├── __init__.py
│   ├── server.py            # FastMCP, registro de resource, prompt e tools, main()
│   ├── errors.py
│   ├── models.py            # dataclasses
│   ├── catalog.py           # descoberta, listagem, detalhamento, resolução de caminho
│   ├── generator.py         # validação de parâmetros, renderização, escrita
│   ├── auditor.py           # varredura de .tf, achados, relatório
│   ├── hcl_scan.py          # mascaramento e extração de blocos
│   ├── tf_runner.py         # execução de terraform fmt / validate
│   ├── rules.py             # leitura e concatenação de rules/*.md
│   ├── prompts.py           # carrega prompts/*.md
│   ├── prompts/grill_me_arquitetura.md
│   ├── rules/governanca-entrega.md
│   └── blueprints/aws/landing-zone/padrao/
│       ├── blueprint.yaml
│       ├── main.tf.j2
│       ├── variables.tf.j2
│       ├── outputs.tf.j2
│       └── vpn.tf.j2
└── tests/
```

### Packaging (Req 1)

- `requires-python = ">=3.11"`.
- Dependências: `mcp[cli]` (faixa `>=1.2,<2`, versão exata fixada em `uv.lock`; confirmar na implementação), `jinja2` e `pyyaml`. Dependências de desenvolvimento: `pytest` e `hypothesis`.
- `[build-system]` com `hatchling`. `[tool.hatch.build.targets.wheel] packages = ["src/mcp_devops_iox"]` inclui os arquivos `.j2`, `.yaml` e `.md` do pacote, e um teste de fumaça inspeciona o wheel para confirmar.
- `[project.scripts] mcp-devops-iox = "mcp_devops_iox.server:main"`.
- `main()` chama `mcp.run(transport="stdio")`. O processo nunca escreve em `stdout`, que é o canal do protocolo. Logs vão para `stderr`.
- Snippet para `~/.kiro/settings/mcp.json`:

```json
{
  "mcpServers": {
    "mcp-devops-iox": {
      "command": "uv",
      "args": ["run", "--directory", "/home/graa/iox/repos/mcp-devops-iox", "mcp-devops-iox"]
    }
  }
}
```

## Components and Interfaces

### `server.py`

```python
mcp = FastMCP("mcp-devops-iox")

@mcp.resource("governanca://regras")
def governanca_regras() -> str: ...

@mcp.prompt()
def grill_me_arquitetura(orgao: str, sistema: str) -> str: ...

@mcp.tool()
def listar_blueprints(provider: str | None = None) -> dict: ...
@mcp.tool()
def detalhar_blueprint(caminho_blueprint: str) -> dict: ...
@mcp.tool()
def gerar_blueprint(caminho_blueprint: str, diretorio_destino: str, parametros: dict) -> list[str]: ...
@mcp.tool()
def auditar_entrega(diretorio_projeto: str, termos_extras_bloqueados: list[str] | None = None) -> dict: ...

def main() -> None:
    mcp.run(transport="stdio")
```

O objeto de módulo chama-se `mcp`, o que permite `uv run mcp dev src/mcp_devops_iox/server.py`. Cada função é um adaptador fino que chama o módulo de núcleo com `BLUEPRINTS_DIR` ou `RULES_DIR` do pacote.

### `catalog.py`

```python
def discover(root: Path) -> tuple[dict[str, BlueprintSpec], list[str]]
    # Devolve {caminho: spec} e a lista de avisos de descritores inválidos.
def list_blueprints(root: Path, provider: str | None = None) -> dict
    # {"blueprints": [{"caminho", "description"}], "avisos": [...]}, ordenado por caminho.
def detail_blueprint(root: Path, caminho: str) -> dict
def resolve_blueprint_dir(root: Path, caminho: str) -> Path
    # Rejeita caminhos fora de root.
def load_spec(bp_dir: Path) -> BlueprintSpec
    # Levanta BlueprintError se o descritor for inválido.
```

Descoberta: percorre `root/<provider>/<categoria>/<nome_padrao>/`, com exatamente três níveis, e considera blueprint o diretório que contém `blueprint.yaml`. Diretórios sem o arquivo são ignorados em silêncio (Req 2.4). Um descritor inválido gera um aviso e o blueprint sai da listagem (Req 2.5).

Resolução de caminho: o `caminho_blueprint` deve casar com `^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+){2}$` e nenhum segmento pode ser `.` ou `..`. Depois, `(root / caminho).resolve()` deve satisfazer `is_relative_to(root.resolve())`, o que também barra links simbólicos que escapam. Qualquer falha levanta `CaminhoInvalidoError` (Req 6.4, 7.6). Um caminho válido sem diretório levanta `BlueprintError` que cita o caminho (Req 6.3).

Validação do descritor em `load_spec`:

- YAML válido, com `name` (string não vazia), `description` (string) e `parameters` (lista, possivelmente vazia).
- Cada parâmetro tem `name` único, `type` em `{string, number, bool, list, map}`, `required` opcional (padrão `false`), `default` opcional (se presente, deve ter o tipo declarado) e `description` opcional (padrão `""`).
- Cada chave de `conditional_files` (opcional) deve nomear um arquivo `.j2` existente no diretório (Req 9.5) e cada valor deve nomear um parâmetro de tipo `bool` (Req 9.4).

Na listagem, qualquer violação vira aviso. Em `gerar_blueprint` e `detalhar_blueprint`, vira erro que identifica a flag ou o arquivo.

### `generator.py`

```python
def generate(root: Path, caminho: str, destino: str, parametros: dict) -> list[str]
def resolve_params(spec: BlueprintSpec, parametros: dict) -> dict
def select_templates(spec: BlueprintSpec, bp_dir: Path, ctx: dict) -> list[str]
def render_all(bp_dir: Path, nomes: list[str], ctx: dict) -> dict[str, str]
```

Fluxo de `generate`:

1. Rejeita `destino` vazio ou só com espaços (Req 18.3).
2. Resolve o diretório do blueprint e carrega o descritor.
3. `resolve_params`: apenas erros de entrada, sem efeitos.
   - Nomes fora do descritor produzem erro com a lista dos desconhecidos.
   - Parâmetros ausentes sem `default` e com `required: true` produzem erro com a lista dos ausentes.
   - O tipo é verificado: `bool` não é aceito como `number`, e `number` aceita `int` e `float`.
   - Parâmetros opcionais ausentes recebem o `default`. Sem `default`, recebem `None`, para que `StrictUndefined` não dispare por omissão legítima.
4. `select_templates`: todos os `*.tf.j2` do primeiro nível do diretório que não estão em `conditional_files`, mais os condicionais com a flag `True`. A ordem é alfabética.
5. `render_all`: renderiza tudo em memória. `UndefinedError` vira `BlueprintError` com o nome do template e a variável.
6. Verifica conflitos: se algum arquivo de saída já existe em `destino`, levanta `DestinoError` com a lista e não escreve nada (Req 8.7).
7. Cria `destino` (`mkdir(parents=True)`) e escreve cada arquivo com modo `"x"`. Se uma escrita falhar, remove os arquivos criados nesta chamada e propaga o erro.
8. Retorna os caminhos absolutos dos arquivos criados, em ordem alfabética.

Nomes de saída vêm de `Path(nome).name` sem o sufixo `.j2`, e um nome com separador de caminho é rejeitado, para que nada seja escrito fora de `destino` (Req 8.8).

### `auditor.py`

```python
def audit(diretorio: str, extras: list[str] | None, runner=tf_runner.run, which=shutil.which) -> dict
def compile_terms(extras: list[str] | None) -> list[CompiledTerm]
def scan_terms(path: Path, text: str, terms: list[CompiledTerm]) -> list[Finding]
def scan_descriptions(path: Path, text: str) -> list[Finding]
def scan_open_ports(path: Path, text: str) -> list[Finding]
def build_report(findings: list[Finding], tf_info: dict, avisos: list[str]) -> dict
```

- **Coleta**: `rglob("*.tf")` ordenado, ignorando os diretórios `.terraform` e `.git`. Arquivos são lidos como UTF-8 com `errors="replace"`.
- **Termos** (Req 11): os termos base são `git::` e `iox`, mais os extras, sem espaços nas pontas, sem vazios e sem duplicatas (ignorando caixa). Um termo que casa com `[A-Za-z0-9_]+` vira `(?<![A-Za-z0-9])<termo>(?![A-Za-z0-9])`. Qualquer outro vira substring literal. Ambos usam `re.escape`, `re.IGNORECASE` e `re.ASCII`. O achado traz arquivo, linha, o termo configurado e o trecho encontrado. Comentários também são varridos, pois podem vazar informação.
- **Descrições** (Req 12): `hcl_scan.find_blocks(text, {"variable","output"})` devolve nome, linha e corpo. O corpo é examinado no nível 1 de chaves. Um bloco sem `description`, ou com `description` vazia ou só com espaços, gera um achado de severidade `erro`.
- **Portas** (Req 13): para cada bloco cujo corpo direto, sem contar sub-blocos, contém `0.0.0.0/0` e que não é de egress, o auditor lê `from_port` e `to_port` (inteiros literais), `port` e `protocol`. Um bloco de egress é aquele cujo tipo é `egress`, cujo tipo de recurso termina em `_egress_rule`, ou que tem `type = "egress"`. Se `protocol` é `-1` ou `all`, ou se o intervalo é `0` a `65535`, todas as Portas_Sensiveis estão cobertas. Para cada porta de `{22, 3389, 5432, 3306, 1433}` dentro de `[from_port, to_port]`, gera um achado de severidade `alerta` na linha do CIDR. Os nomes de atributo são genéricos, sem nome de provedor ou de recurso.
- **Terraform** (Req 14): ver `tf_runner.py`.
- **Relatório** (Req 15): achados ordenados por `(file is None, file, line, regra)`. O auditor nunca escreve em `Diretorio_Projeto`.

### `tf_runner.py`

```python
def run(args: list[str], cwd: Path, timeout: int = 120) -> RunResult
def run_checks(diretorio: Path, runner, which) -> tuple[list[Finding], dict]
def classify_validate(stdout: str) -> str   # "ok" | "init" | "erro"
```

- `which("terraform")` é `None`: devolve `{"executadas": false, "motivo": "binário terraform não encontrado no PATH"}` e nenhum achado (Req 14.6).
- Executa `["terraform", "fmt", "-check", "-recursive", "-no-color"]` e `["terraform", "validate", "-json", "-no-color"]`, com `subprocess.run(args, cwd=..., capture_output=True, text=True, timeout=timeout, shell=False)`. O ambiente leva `TF_INPUT=0`, `TF_IN_AUTOMATION=1` e `CHECKPOINT_DISABLE=1`. Nenhum outro subcomando é permitido, e `run` recusa argumentos fora dessa lista (Req 14.8, 18.2).
- `fmt` com código diferente de zero gera um achado `erro` com a saída (stdout e stderr) (Req 14.3).
- `validate` com código diferente de zero é classificado por `classify_validate` sobre o JSON de diagnósticos. Se todos os diagnósticos de severidade `error` têm `summary` em `{"Missing required provider", "Module not installed"}` ou `detail` contendo `terraform init`, o resultado é `init` e gera um achado `alerta` ("projeto não inicializado"). Qualquer outro caso, incluindo JSON ilegível ou mistura de falta de `init` com erro de sintaxe, gera um achado `erro` com a saída (Req 14.4, 14.5).
- `TimeoutExpired` gera um achado `erro` que cita o comando e os 120 segundos (Req 14.7).

### `rules.py` e `prompts.py`

- `read_rules(root)`: lista `*.md` ordenados por nome. Cada um vira `\n\n<!-- arquivo: NOME.md -->\n\n` seguido do conteúdo. Sem arquivos, devolve `"Nenhuma regra de governança disponível."` (Req 3).
- `render_prompt(orgao, sistema)`: carrega `grill_me_arquitetura.md` e aplica `Template.safe_substitute(orgao=..., sistema=...)`.

### Conteúdo do prompt `grill_me_arquitetura.md`

Seções, em ordem: contexto (órgão e sistema); regras de conduta (uma pergunta por vez, sempre com a recomendação da equipe, sem gerar código antes do fim); consulta obrigatória a `governanca://regras` e `listar_blueprints` no início e a cada tópico; árvore de decisão (Landing Zone/Rede, Conectividade On-Premise, Camada de Dados, Compute/EKS, Governança/Tags); regras de dependência (VPN leva a BGP versus rotas estáticas e CIDRs on-premise; EKS com ALB externo leva a `TargetGroupBinding`); resumo final consolidado; confirmação explícita antes de `gerar_blueprint`; e `auditar_entrega` depois da geração. O prompt também diz que o Agente não aplica nada: entrega os comandos para o Engenheiro.

## Data Models

```python
@dataclass(frozen=True)
class ParameterSpec:
    name: str
    type: Literal["string", "number", "bool", "list", "map"]
    required: bool = False
    default: Any = None
    has_default: bool = False
    description: str = ""

@dataclass(frozen=True)
class BlueprintSpec:
    caminho: str
    name: str
    description: str
    parameters: tuple[ParameterSpec, ...]
    conditional_files: dict[str, str]   # {"vpn.tf.j2": "com_vpn"}

@dataclass(frozen=True)
class Finding:
    severidade: Literal["erro", "alerta"]
    regra: str          # "termo_bloqueado" | "description_ausente" | "porta_sensivel_aberta" | "terraform_fmt" | "terraform_validate" | "terraform_init" | "terraform_timeout" | "sem_arquivos_tf"
    mensagem: str
    arquivo: str | None
    linha: int | None
```

### `blueprint.yaml`

```yaml
name: landing-zone-padrao
description: Rede base de uma landing zone (VPC, subnets, NAT), com VPN opcional.
parameters:
  - name: nome_projeto
    type: string
    required: true
    description: Prefixo usado nos nomes dos recursos.
  - name: cidr_vpc
    type: string
    required: false
    default: "10.0.0.0/16"
    description: CIDR da VPC.
  - name: com_vpn
    type: bool
    required: false
    default: false
    description: Gera vpn.tf com Virtual Private Gateway e VPN Site-to-Site.
conditional_files:
  vpn.tf.j2: com_vpn
```

O exemplo real também declara `regiao`, `zonas` (lista), `tags_obrigatorias` (mapa) e, para a VPN, `ip_publico_on_premise` e `cidrs_on_premise`. O parâmetro obrigatório sem default é `nome_projeto`. Os templates declaram os recursos diretamente (VPC, subnets, route tables, NAT, VPN), sem `module`, sem `git::` e sem o termo `iox`. Todas as variáveis e outputs têm `description`.

### Formatos de retorno das tools

```json
// listar_blueprints
{"blueprints": [{"caminho": "aws/landing-zone/padrao", "description": "..."}], "avisos": []}

// detalhar_blueprint
{"caminho": "...", "name": "...", "description": "...",
 "parameters": [{"name": "com_vpn", "type": "bool", "required": false, "default": false, "description": "..."}],
 "conditional_files": {"vpn.tf.j2": "com_vpn"}}

// gerar_blueprint
["/abs/destino/main.tf", "/abs/destino/outputs.tf", "/abs/destino/variables.tf"]

// auditar_entrega
{"aprovado": false,
 "totais": {"erro": 2, "alerta": 1},
 "achados": [{"severidade": "erro", "regra": "termo_bloqueado", "arquivo": "...", "linha": 12, "mensagem": "..."}],
 "verificacoes_terraform": {"executadas": true, "motivo": null},
 "avisos": []}
```

`aprovado` é verdadeiro se e somente se `totais.erro` é zero. A ausência de arquivos `.tf` gera um achado `alerta` com a regra `sem_arquivos_tf` (Req 11.8).

## Error Handling

| Situação | Origem | Resultado |
|---|---|---|
| Descritor ilegível ou incompleto | `catalog` | Aviso na listagem. Erro em `detalhar` e `gerar`. |
| Caminho com `..`, absoluto, com mais ou menos de 3 segmentos ou que escapa por link simbólico | `catalog` | `CaminhoInvalidoError`, nada escrito. |
| Blueprint inexistente | `catalog` | `BlueprintError` com o caminho. |
| Parâmetro ausente, com tipo errado ou desconhecido | `generator` | `ParametroError` com os nomes, nada escrito. |
| Variável indefinida em template | `generator` | `BlueprintError` com template e variável, nada escrito. |
| `diretorio_destino` vazio ou em branco | `generator` | `DestinoError`. |
| Arquivo de saída já existente | `generator` | `DestinoError` com a lista, nada escrito nem alterado. |
| Falha de I/O durante a escrita | `generator` | Remove os arquivos criados nesta chamada e propaga o erro. |
| `diretorio_projeto` inexistente ou não é diretório | `auditor` | `AuditoriaError` com o caminho. |
| Sem arquivos `.tf` | `auditor` | Relatório com alerta `sem_arquivos_tf`. |
| `terraform` ausente | `tf_runner` | `verificacoes_terraform.executadas = false` com o motivo. |
| Timeout de 120 s | `tf_runner` | Achado `erro` com o comando. |
| `validate` falha só por falta de `init` | `tf_runner` | Achado `alerta`, auditoria não reprovada por isso. |

Nenhuma exceção expõe traceback ao cliente: as mensagens das exceções próprias são as que chegam ao Agente. Exceções inesperadas deixam o FastMCP devolver erro genérico, e o detalhe vai para `stderr`.

## Testing Strategy

- **Runner**: `pytest`, via `uv run pytest`.
- **Biblioteca de propriedades**: Hypothesis, com `@settings(max_examples=100)` no mínimo. Os testes que usam diretórios criam um `tempfile.TemporaryDirectory()` dentro do corpo do teste, para ter um diretório novo a cada exemplo (evitando o problema de fixtures de escopo de função com Hypothesis).
- **Tag de rastreio**: cada teste de propriedade tem um comentário `# Feature: mcp-devops-iox, Property N: <título>`.
- **Independência do Terraform**: os testes injetam duplos de `runner` e `which`. Nenhum teste depende do binário real, embora ele esteja instalado neste ambiente (Req 19.7). Um teste roda a auditoria com `which` devolvendo `None`.
- **Estratégias geradoras**: árvores de blueprints (provider/categoria/padrão, com descritores válidos, sem descritor, YAML quebrado e campos ausentes), listas de parâmetros com tipos e defaults, valores com tipo errado, templates com `{{ var }}` e com variável indefinida, arquivos `.tf` com blocos `variable`/`output` com e sem `description`, e blocos de regra de rede com intervalos de portas.

### Testes de exemplo, fumaça e borda (sem propriedade)

| Critérios | Teste |
|---|---|
| 1.1, 1.6 | Sobe o processo `mcp-devops-iox` e faz o handshake MCP pelo cliente `stdio` do SDK. |
| 1.4 | Constrói o wheel e confirma a presença dos `.j2`, `.yaml` e `.md`. |
| 2.2 | Varre `src/**/*.py` à procura de nomes de provedores e de clientes. |
| 3.1, 4.1 | Confirma o registro do resource e do prompt, com a assinatura de `grill_me_arquitetura`. |
| 3.4 | Diretório de regras vazio devolve a mensagem de ausência. |
| 4.3 a 4.10 | O texto do prompt contém as instruções-chave e os cinco tópicos na ordem. |
| 6.3 | `detalhar_blueprint` com caminho inexistente. |
| 8.6, 9.5 | Cria o destino inexistente. Descritor que aponta para `.j2` ausente é rejeitado. |
| 10.1 a 10.4 | Templates reais sem `git::` e sem `iox`. Gerar com os defaults e auditar devolve `aprovado = true`. |
| 11.7, 11.8 | Diretório inexistente e diretório sem `.tf`. |
| 14.1 a 14.8, 18.2 | Duplos de processo: argumentos exatos, `shell=False`, fmt com falha, validate com erro de sintaxe, falta de `init`, mistura de ambos, ausência do binário, timeout. |
| 16.x, 17.x | Arquivo de governança, arquivos e descritor do blueprint de exemplo, e geração com `com_vpn` falso (3 arquivos) e verdadeiro (4 arquivos). |
| 19.7 | A suíte passa com `PATH` sem `terraform`. |
| 20.x | O README contém `uv run pytest`, `uv run mcp dev` e um JSON de `mcp.json` válido. |

## Correctness Properties

*Uma propriedade é uma característica que deve valer para todas as execuções válidas do sistema. Ela liga a especificação legível ao teste automatizado.*

### Property 1: A descoberta retorna exatamente os blueprints válidos, em ordem

*For any* árvore de diretórios sob a raiz de blueprints, a listagem sem filtro SHALL conter exatamente os caminhos `<provider>/<categoria>/<nome_padrao>` cujo diretório tem um `blueprint.yaml` válido, cada um com a sua `description`, em ordem alfabética de caminho, sem depender de código específico de provedor.

**Validates: Requirements 2.1, 2.3, 2.4, 5.1, 5.3**

### Property 2: O filtro por provider é exato

*For any* árvore de blueprints e qualquer `provider`, a listagem filtrada SHALL conter exatamente os blueprints da listagem completa cujo primeiro segmento é `provider`, e SHALL ser vazia quando nenhum corresponde.

**Validates: Requirements 5.2, 5.4**

### Property 3: Descritores inválidos são omitidos com aviso

*For any* árvore que contém descritores com YAML inválido ou sem `name`, `description` ou `parameters`, a listagem SHALL omitir esses blueprints, SHALL incluir um aviso para cada um e SHALL manter os blueprints válidos.

**Validates: Requirements 2.5**

### Property 4: O resource de governança concatena todas as regras em ordem

*For any* conjunto de arquivos `.md` em `rules/`, o texto do resource SHALL conter o conteúdo de cada arquivo, precedido por um separador com o nome do arquivo, na ordem alfabética dos nomes.

**Validates: Requirements 3.2, 3.3**

### Property 5: O prompt inclui órgão e sistema

*For any* strings `orgao` e `sistema`, o texto do prompt `grill_me_arquitetura` SHALL conter ambos literalmente, sem reinterpretá-los como template.

**Validates: Requirements 4.2**

### Property 6: Detalhar é um round trip do descritor

*For any* descritor válido, `detalhar_blueprint` SHALL devolver `name`, `description`, e, para cada parâmetro, nome, tipo, obrigatoriedade, default e descrição iguais aos declarados, além do mapeamento `conditional_files` igual ao declarado.

**Validates: Requirements 6.1, 6.2**

### Property 7: Caminhos fora de `blueprints/` são rejeitados sem efeitos

*For any* `caminho_blueprint` que contém segmentos `..`, é absoluto, tem número de segmentos diferente de três ou resolve para fora da raiz (incluindo por link simbólico), `detalhar_blueprint` e `gerar_blueprint` SHALL levantar erro de caminho inválido, e `gerar_blueprint` SHALL deixar o destino sem arquivos novos.

**Validates: Requirements 6.4, 7.6**

### Property 8: Parâmetros inválidos são rejeitados sem escrever arquivos

*For any* blueprint válido e qualquer `parametros` que omite um parâmetro obrigatório sem default, contém um nome não declarado ou contém um valor de tipo diferente do declarado, `gerar_blueprint` SHALL levantar erro que identifica os nomes ou tipos envolvidos, e SHALL deixar o destino sem nenhum arquivo.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4**

### Property 9: Omitir um parâmetro opcional equivale a passar o seu default

*For any* blueprint válido e qualquer subconjunto de parâmetros opcionais omitidos, os arquivos gerados SHALL ser idênticos aos gerados quando esses parâmetros são passados explicitamente com os seus defaults.

**Validates: Requirements 7.5**

### Property 10: O conjunto de arquivos gerados segue os templates e as flags

*For any* blueprint com templates incondicionais e condicionais, e quaisquer valores das flags, o conjunto de arquivos criados SHALL ser igual aos nomes dos templates incondicionais mais os dos condicionais com flag `True`, sem o sufixo `.j2`, todos dentro de `diretorio_destino`, e a lista retornada SHALL ser igual a esse conjunto.

**Validates: Requirements 8.2, 8.5, 8.8, 9.1, 9.2, 9.3**

### Property 11: A geração é determinística

*For any* blueprint válido e `parametros` válidos, duas chamadas de `gerar_blueprint` em destinos distintos SHALL produzir arquivos com o mesmo conjunto de nomes e conteúdo idêntico byte a byte.

**Validates: Requirements 8.3**

### Property 12: Variáveis indefinidas em templates abortam a geração

*For any* template que referencia uma variável fora do contexto de renderização, `gerar_blueprint` SHALL levantar erro que identifica o template e a variável, e SHALL deixar o destino sem nenhum arquivo.

**Validates: Requirements 8.1, 8.4**

### Property 13: Conflitos com arquivos existentes não alteram nada

*For any* conjunto não vazio de arquivos de saída que já existem em `diretorio_destino`, `gerar_blueprint` SHALL levantar erro que lista exatamente esses conflitos, SHALL manter o conteúdo dos arquivos existentes e SHALL não criar nenhum outro arquivo.

**Validates: Requirements 8.7**

### Property 14: Flags condicionais inválidas rejeitam o blueprint

*For any* descritor cujo `conditional_files` mapeia para um nome que não é um parâmetro `bool` declarado, `gerar_blueprint` SHALL levantar erro que identifica a flag e SHALL não escrever arquivos.

**Validates: Requirements 9.4**

### Property 15: Valores de parâmetros são tratados como dados

*For any* valor de parâmetro `string` que contém sintaxe Jinja (como `{{ x }}` ou `{% if %}`), o arquivo gerado SHALL conter o valor literalmente, sem avaliá-lo.

**Validates: Requirements 18.4**

### Property 16: Destino em branco é rejeitado

*For any* `diretorio_destino` composto somente por espaços em branco, incluindo a string vazia, `gerar_blueprint` SHALL levantar erro de parâmetro inválido e SHALL não escrever arquivos.

**Validates: Requirements 18.3**

### Property 17: A varredura é recursiva e considera somente `.tf`

*For any* árvore de arquivos com profundidades variadas, a auditoria SHALL analisar exatamente os arquivos de extensão `.tf`, em qualquer profundidade, e SHALL ignorar os demais.

**Validates: Requirements 11.1**

### Property 18: Termos bloqueados são detectados na linha correta, sem diferenciar caixa

*For any* conteúdo `.tf`, qualquer Termo_Bloqueado (base ou extra) inserido em uma linha conhecida, com qualquer combinação de maiúsculas e minúsculas, e em contexto que satisfaz a regra de busca do tipo do termo, a auditoria SHALL registrar um achado de severidade erro com o arquivo, a linha e o termo.

**Validates: Requirements 11.2, 11.3, 11.4**

### Property 19: Termos alfanuméricos exigem fronteira não alfanumérica

*For any* Termo_Alfanumerico `T` e qualquer texto, a auditoria SHALL registrar achado para `T` se e somente se `T` aparece sem letra ou dígito ASCII imediatamente antes e depois (o início ou o fim da linha e o caractere `_` contam como fronteira válida).

**Validates: Requirements 11.5**

### Property 20: Termos literais são buscados como substring

*For any* Termo_Literal `L` e qualquer texto que contém `L` cercado por quaisquer caracteres, a auditoria SHALL registrar um achado para `L`.

**Validates: Requirements 11.6**

### Property 21: Blocos `variable` e `output` exigem `description` não vazia

*For any* arquivo `.tf` com blocos `variable` e `output`, a auditoria SHALL registrar um achado de severidade erro para um bloco se e somente se o bloco não tem `description` ou ela é vazia ou só com espaços, identificando arquivo, linha e nome.

**Validates: Requirements 12.1, 12.2, 12.3**

### Property 22: Alertas de porta sensível correspondem exatamente à interseção do intervalo

*For any* bloco de regra de ingress com CIDR `0.0.0.0/0` e intervalo de portas `[from_port, to_port]` (ou protocolo `-1`), o conjunto de portas dos alertas SHALL ser igual a `{22, 3389, 5432, 3306, 1433}` interseccionado com o intervalo, sendo o conjunto completo quando o protocolo é `-1` ou o intervalo é `0` a `65535`, e vazio quando a interseção é vazia.

**Validates: Requirements 13.1, 13.2, 13.3**

### Property 23: O relatório é consistente

*For any* lista de achados, o relatório SHALL ter `totais` por severidade somando o número de achados, e `aprovado` verdadeiro se e somente se não há achados de severidade erro.

**Validates: Requirements 15.1, 15.2, 15.3**

### Property 24: Os achados estão ordenados

*For any* conjunto de achados, a lista do relatório SHALL estar ordenada por arquivo e depois por número de linha.

**Validates: Requirements 15.4**

### Property 25: A auditoria não modifica o projeto

*For any* diretório de projeto, o conjunto de arquivos e o conteúdo (hash) de cada um SHALL ser idêntico antes e depois de `auditar_entrega`.

**Validates: Requirements 15.5**
