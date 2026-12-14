# Implementation Plan: mcp-devops-iox

## Overview

A implementação é em Python (>=3.11), com `uv`, FastMCP (`mcp[cli]`), `jinja2` e `pyyaml`. Os módulos de núcleo (`catalog`, `generator`, `auditor`, `tf_runner`, `rules`, `prompts`) são puros e recebem diretórios raiz como argumento. O `server.py` só registra o resource, o prompt e as tools. Os testes usam `pytest` e Hypothesis (mínimo de 100 exemplos por propriedade) e nunca dependem do binário `terraform`.

Nenhuma tarefa executa `terraform apply`, `destroy`, `import` ou `plan`, nem chama APIs de nuvem.

## Tasks

- [x] 1. Estruturar o projeto e os modelos base
  - [x] 1.1 Criar o `pyproject.toml`, o pacote e os diretórios de dados
    - Declarar `hatchling` como backend, `requires-python = ">=3.11"`, dependências `mcp[cli]`, `jinja2` e `pyyaml`, e dependências de desenvolvimento `pytest` e `hypothesis`.
    - Declarar `[tool.hatch.build.targets.wheel] packages = ["src/mcp_devops_iox"]` para incluir `.j2`, `.yaml` e `.md` no wheel.
    - Declarar o entrypoint `mcp-devops-iox = "mcp_devops_iox.server:main"` e a configuração do `pytest` (`testpaths = ["tests"]`).
    - Criar `src/mcp_devops_iox/__init__.py`, os diretórios `blueprints/`, `rules/` e `prompts/`, o diretório `tests/` e um `.gitignore` para `.venv/`, `__pycache__/`, `dist/` e `.hypothesis/`.
    - Rodar `uv sync` para gerar o `uv.lock`.
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.7_
  - [x] 1.2 Implementar `errors.py` e `models.py`
    - Criar `BlueprintError`, `ParametroError`, `CaminhoInvalidoError`, `DestinoError` e `AuditoriaError`, todas derivadas de `ValueError`.
    - Criar os dataclasses `ParameterSpec`, `BlueprintSpec`, `Finding` e `RunResult`, conforme o design.
    - _Requirements: 6.3, 6.4, 7.2, 7.3, 7.4, 11.7, 18.3_

- [x] 2. Implementar o catálogo de blueprints
  - [x] 2.1 Implementar `catalog.py`
    - `load_spec(bp_dir)`: valida o YAML, `name`, `description`, `parameters` (nomes únicos, tipos em `string|number|bool|list|map`, `default` com o tipo declarado) e `conditional_files` (arquivo `.j2` existente e flag `bool` declarada).
    - `discover(root)`: percorre exatamente três níveis `<provider>/<categoria>/<nome_padrao>`, ignora diretórios sem `blueprint.yaml` e transforma descritores inválidos em avisos.
    - `list_blueprints(root, provider)`: retorna `{"blueprints": [...], "avisos": [...]}` ordenado por caminho, com filtro exato pelo primeiro segmento.
    - `resolve_blueprint_dir(root, caminho)`: valida o padrão `^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+){2}$`, rejeita segmentos `.` e `..` e confere `resolve().is_relative_to(root.resolve())`.
    - `detail_blueprint(root, caminho)`: retorna `name`, `description`, `parameters` e `conditional_files`.
    - _Requirements: 2.1, 2.3, 2.4, 2.5, 5.1, 5.2, 5.3, 5.4, 6.1, 6.2, 6.3, 6.4, 9.4, 9.5_
  - [ ]* 2.2 Escrever teste de propriedade para a descoberta de blueprints
    - **Property 1: A descoberta retorna exatamente os blueprints válidos, em ordem**
    - **Validates: Requirements 2.1, 2.3, 2.4, 5.1, 5.3**
  - [ ]* 2.3 Escrever teste de propriedade para o filtro por provider
    - **Property 2: O filtro por provider é exato**
    - **Validates: Requirements 5.2, 5.4**
  - [ ]* 2.4 Escrever teste de propriedade para descritores inválidos
    - **Property 3: Descritores inválidos são omitidos com aviso**
    - **Validates: Requirements 2.5**
  - [ ]* 2.5 Escrever teste de propriedade para o detalhamento
    - **Property 6: Detalhar é um round trip do descritor**
    - **Validates: Requirements 6.1, 6.2**

- [x] 3. Implementar o gerador de blueprints
  - [x] 3.1 Implementar a validação de parâmetros e de destino em `generator.py`
    - `resolve_params(spec, parametros)`: erro com a lista de nomes desconhecidos, de obrigatórios ausentes e de tipos incorretos (parâmetro, tipo esperado e tipo recebido). `bool` não vale como `number`. Opcionais ausentes recebem o `default`, ou `None` se não houver.
    - Rejeitar `diretorio_destino` vazio ou só com espaços.
    - Nenhum arquivo é escrito quando há qualquer erro.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 18.3_
  - [x] 3.2 Implementar a renderização e a escrita em `generator.py`
    - `select_templates`: todos os `*.tf.j2` do primeiro nível fora de `conditional_files`, mais os condicionais com flag `True`, em ordem alfabética.
    - `render_all`: `SandboxedEnvironment` com `StrictUndefined`, `trim_blocks`, `lstrip_blocks`, `keep_trailing_newline` e sem `autoescape`. `UndefinedError` vira `BlueprintError` com template e variável.
    - `generate`: renderiza tudo em memória, rejeita conflitos com arquivos existentes (`DestinoError` com a lista), cria o destino, escreve com modo `"x"`, remove o que criou se uma escrita falhar e retorna os caminhos absolutos em ordem alfabética.
    - Rejeitar nomes de saída com separador de caminho.
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 9.1, 9.2, 9.3, 18.4_
  - [ ]* 3.3 Escrever teste de propriedade para caminhos fora de `blueprints/`
    - **Property 7: Caminhos fora de `blueprints/` são rejeitados sem efeitos**
    - **Validates: Requirements 6.4, 7.6**
  - [ ]* 3.4 Escrever teste de propriedade para parâmetros inválidos
    - **Property 8: Parâmetros inválidos são rejeitados sem escrever arquivos**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4**
  - [ ]* 3.5 Escrever teste de propriedade para defaults
    - **Property 9: Omitir um parâmetro opcional equivale a passar o seu default**
    - **Validates: Requirements 7.5**
  - [ ]* 3.6 Escrever teste de propriedade para o conjunto de arquivos gerados
    - **Property 10: O conjunto de arquivos gerados segue os templates e as flags**
    - **Validates: Requirements 8.2, 8.5, 8.8, 9.1, 9.2, 9.3**
  - [ ]* 3.7 Escrever teste de propriedade para o determinismo
    - **Property 11: A geração é determinística**
    - **Validates: Requirements 8.3**
  - [ ]* 3.8 Escrever teste de propriedade para variáveis indefinidas
    - **Property 12: Variáveis indefinidas em templates abortam a geração**
    - **Validates: Requirements 8.1, 8.4**
  - [ ]* 3.9 Escrever teste de propriedade para conflitos de arquivos
    - **Property 13: Conflitos com arquivos existentes não alteram nada**
    - **Validates: Requirements 8.7**
  - [ ]* 3.10 Escrever teste de propriedade para flags condicionais inválidas
    - **Property 14: Flags condicionais inválidas rejeitam o blueprint**
    - **Validates: Requirements 9.4**
  - [ ]* 3.11 Escrever teste de propriedade para valores tratados como dados
    - **Property 15: Valores de parâmetros são tratados como dados**
    - **Validates: Requirements 18.4**
  - [ ]* 3.12 Escrever teste de propriedade para destino em branco
    - **Property 16: Destino em branco é rejeitado**
    - **Validates: Requirements 18.3**

- [x] 4. Checkpoint - catálogo e gerador
  - Rodar `uv run pytest` e garantir que os testes do catálogo e do gerador passam. Perguntar ao usuário se houver dúvidas.

- [x] 5. Implementar o auditor de entrega
  - [x] 5.1 Implementar `hcl_scan.py`
    - `mask(text)`: substitui por espaços o conteúdo de comentários (`#`, `//`, `/* */`), strings e heredocs, preservando quebras de linha e posições.
    - `find_blocks(text, tipos)`: devolve tipo, rótulos, linha inicial, corpo e profundidade, usando contagem de chaves sobre o texto mascarado. Permite extrair o corpo direto de um bloco, sem os sub-blocos.
    - _Requirements: 12.1, 12.2, 13.1_
  - [x] 5.2 Implementar a busca de termos bloqueados em `auditor.py`
    - `compile_terms(extras)`: termos base `git::` e `iox`, mais extras sem espaços nas pontas, sem vazios e sem duplicatas (ignorando caixa).
    - Termo que casa com `[A-Za-z0-9_]+` vira `(?<![A-Za-z0-9])<termo>(?![A-Za-z0-9])`. Qualquer outro vira substring literal. Usar `re.escape`, `re.IGNORECASE` e `re.ASCII`.
    - `scan_terms(path, text, terms)`: um achado de severidade `erro` por ocorrência, com arquivo, linha e termo. Varre também os comentários.
    - _Requirements: 11.2, 11.3, 11.4, 11.5, 11.6_
  - [x] 5.3 Implementar `scan_descriptions`
    - Para cada bloco `variable` e `output`, gerar achado `erro` quando `description` está ausente, vazia ou só com espaços, com arquivo, linha e nome.
    - _Requirements: 12.1, 12.2, 12.3_
  - [x] 5.4 Implementar `scan_open_ports`
    - Para cada bloco que não é de egress e cujo corpo direto contém `0.0.0.0/0`, ler `from_port`, `to_port` (inteiros literais), `port` e `protocol`.
    - Bloco de egress: tipo `egress`, tipo de recurso terminado em `_egress_rule` ou `type = "egress"`.
    - Para cada porta de `{22, 3389, 5432, 3306, 1433}` dentro do intervalo, gerar achado `alerta`. Protocolo `-1` ou `all`, ou intervalo `0` a `65535`, cobre todas.
    - Não usar nomes de provedores ou de recursos de cloud no código.
    - _Requirements: 13.1, 13.2, 13.3, 2.2_
  - [x] 5.5 Implementar `tf_runner.py`
    - `run(args, cwd, timeout=120)`: `subprocess.run` com lista de argumentos, `shell=False`, `capture_output`, `text`, `timeout` e ambiente com `TF_INPUT=0`, `TF_IN_AUTOMATION=1` e `CHECKPOINT_DISABLE=1`. Recusar qualquer subcomando fora de `fmt` e `validate`.
    - `run_checks(diretorio, runner, which)`: sem binário, devolver `executadas=false` com o motivo. Com binário, executar `terraform fmt -check -recursive -no-color` e `terraform validate -json -no-color`.
    - `fmt` com código diferente de zero gera `erro`. `TimeoutExpired` gera `erro` que cita o comando e os 120 segundos.
    - `classify_validate(stdout)`: `init` quando todos os diagnósticos de severidade `error` têm `summary` em `{"Missing required provider", "Module not installed"}` ou `detail` com `terraform init`. Caso contrário, incluindo JSON ilegível ou mistura, `erro`. `init` gera `alerta`, e `erro` gera achado `erro` com a saída.
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8, 18.1, 18.2_
  - [x] 5.6 Implementar `audit` e `build_report` em `auditor.py`
    - Validar que `diretorio` existe e é diretório (`AuditoriaError` com o caminho).
    - Coletar `*.tf` com `rglob`, ignorando `.terraform` e `.git`, ordenados. Ler como UTF-8 com `errors="replace"`.
    - Sem arquivos `.tf`, adicionar o achado `alerta` com a regra `sem_arquivos_tf`.
    - Combinar os achados de termos, descrições, portas e Terraform, ordenar por `(arquivo is None, arquivo, linha, regra)` e montar o relatório com `aprovado`, `totais`, `achados`, `verificacoes_terraform` e `avisos`.
    - Nunca escrever em `diretorio`.
    - _Requirements: 11.1, 11.7, 11.8, 15.1, 15.2, 15.3, 15.4, 15.5_
  - [ ]* 5.7 Escrever teste de propriedade para a varredura recursiva
    - **Property 17: A varredura é recursiva e considera somente `.tf`**
    - **Validates: Requirements 11.1**
  - [ ]* 5.8 Escrever teste de propriedade para a detecção de termos
    - **Property 18: Termos bloqueados são detectados na linha correta, sem diferenciar caixa**
    - **Validates: Requirements 11.2, 11.3, 11.4**
  - [ ]* 5.9 Escrever teste de propriedade para termos alfanuméricos
    - **Property 19: Termos alfanuméricos exigem fronteira não alfanumérica**
    - **Validates: Requirements 11.5**
  - [ ]* 5.10 Escrever teste de propriedade para termos literais
    - **Property 20: Termos literais são buscados como substring**
    - **Validates: Requirements 11.6**
  - [ ]* 5.11 Escrever teste de propriedade para `description` obrigatória
    - **Property 21: Blocos `variable` e `output` exigem `description` não vazia**
    - **Validates: Requirements 12.1, 12.2, 12.3**
  - [ ]* 5.12 Escrever teste de propriedade para portas sensíveis
    - **Property 22: Alertas de porta sensível correspondem exatamente à interseção do intervalo**
    - **Validates: Requirements 13.1, 13.2, 13.3**
  - [ ]* 5.13 Escrever teste de propriedade para a consistência do relatório
    - **Property 23: O relatório é consistente**
    - **Validates: Requirements 15.1, 15.2, 15.3**
  - [ ]* 5.14 Escrever teste de propriedade para a ordenação dos achados
    - **Property 24: Os achados estão ordenados**
    - **Validates: Requirements 15.4**
  - [ ]* 5.15 Escrever teste de propriedade para a imutabilidade do projeto
    - **Property 25: A auditoria não modifica o projeto**
    - **Validates: Requirements 15.5**

- [x] 6. Checkpoint - auditor
  - Rodar `uv run pytest` e garantir que os testes do auditor passam. Perguntar ao usuário se houver dúvidas.

- [x] 7. Implementar regras, prompt e resource
  - [x] 7.1 Implementar `rules.py` e criar `rules/governanca-entrega.md`
    - `read_rules(root)`: `*.md` em ordem alfabética, cada um precedido por `<!-- arquivo: NOME.md -->`. Sem arquivos, retornar "Nenhuma regra de governança disponível.".
    - `governanca-entrega.md`: entrega autocontida (sem `git::` nem termos internos), `description` obrigatória em `variable` e `output`, restrição de `0.0.0.0/0` em portas 22, 3389, 5432, 3306 e 1433, tags obrigatórias de recursos e critérios de aprovação da auditoria. O arquivo não pode conter o termo `iox`.
    - _Requirements: 3.2, 3.3, 3.4, 16.1, 16.2, 16.3, 16.4, 16.5_
  - [x] 7.2 Implementar `prompts.py` e criar `prompts/grill_me_arquitetura.md`
    - `render_prompt(orgao, sistema)` com `string.Template.safe_substitute`.
    - O texto instrui: uma pergunta por vez; ordem Landing Zone/Rede, Conectividade On-Premise, Camada de Dados, Compute/EKS e Governança/Tags; consultar `listar_blueprints` e sugerir o padrão da equipe em cada pergunta; consultar `governanca://regras`; VPN leva a BGP versus rotas estáticas e CIDRs on-premise; EKS com ALB externo leva a `TargetGroupBinding`; resumo final consolidado; `gerar_blueprint` só após confirmação explícita; `auditar_entrega` depois da geração; o Agente não aplica nada.
    - _Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10_
  - [ ]* 7.3 Escrever teste de propriedade para o resource de governança
    - **Property 4: O resource de governança concatena todas as regras em ordem**
    - **Validates: Requirements 3.2, 3.3**
  - [ ]* 7.4 Escrever teste de propriedade para o prompt
    - **Property 5: O prompt inclui órgão e sistema**
    - **Validates: Requirements 4.2**

- [x] 8. Criar o blueprint de exemplo `aws/landing-zone/padrao`
  - [x] 8.1 Criar o `blueprint.yaml`
    - Parâmetros: `nome_projeto` (string, obrigatório, sem default), `regiao`, `cidr_vpc`, `zonas` (list), `tags_obrigatorias` (map), `com_vpn` (bool, default `false`), `ip_publico_on_premise` e `cidrs_on_premise`. Todos com `description`.
    - `conditional_files: {vpn.tf.j2: com_vpn}`.
    - _Requirements: 17.1, 17.2, 17.3, 17.4, 17.7_
  - [x] 8.2 Criar `main.tf.j2`, `variables.tf.j2` e `outputs.tf.j2`
    - Declarar os recursos diretamente (VPC, subnets, route tables, NAT), sem `module`, sem `git::` e sem o termo `iox`. Toda `variable` e `output` com `description`. Aplicar as tags obrigatórias.
    - Saída formatada conforme `terraform fmt`. Quando o binário existir, conferir com `terraform fmt -check` (somente leitura).
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 17.1, 17.5_
  - [x] 8.3 Criar `vpn.tf.j2`
    - Declarar diretamente o gateway de VPN, o customer gateway e a conexão, com as rotas para `cidrs_on_premise`. Sem `0.0.0.0/0` em portas sensíveis, sem `module` e sem `iox`.
    - _Requirements: 9.1, 10.1, 10.2, 10.3, 17.1, 17.6_

- [x] 9. Implementar o servidor MCP
  - [x] 9.1 Implementar `server.py`
    - `mcp = FastMCP("mcp-devops-iox")` no nível do módulo.
    - Registrar o resource `governanca://regras`, o prompt `grill_me_arquitetura(orgao, sistema)` e as tools `listar_blueprints`, `detalhar_blueprint`, `gerar_blueprint` e `auditar_entrega`, como adaptadores finos que injetam `BLUEPRINTS_DIR` e `RULES_DIR` do pacote.
    - `main()` chama `mcp.run(transport="stdio")`. Nada é escrito em `stdout`, e os logs vão para `stderr`.
    - _Requirements: 1.1, 1.6, 1.7, 3.1, 4.1, 18.1_
  - [x] 9.2 Escrever o teste de fumaça do servidor via `stdio`
    - Subir `mcp-devops-iox` com o cliente `stdio` do SDK, fazer o handshake, listar tools, prompts e resources e chamar `listar_blueprints`.
    - _Requirements: 1.1, 1.6, 3.1, 4.1_

- [x] 10. Escrever os testes unitários de exemplo
  - [x] 10.1 Testar a listagem e o detalhamento com o blueprint real
    - Listagem sem filtro, com `provider="aws"` e com provider inexistente. Detalhamento de `aws/landing-zone/padrao` e de um caminho inexistente.
    - _Requirements: 5.1, 5.2, 5.4, 6.1, 6.2, 6.3, 19.2, 19.3_
  - [x] 10.2 Testar a geração
    - `com_vpn=False` produz `main.tf`, `variables.tf` e `outputs.tf`, sem `vpn.tf`. `com_vpn=True` produz também `vpn.tf`.
    - Erro por `nome_projeto` ausente, com destino sem arquivos. Destino inexistente é criado. Conflito com arquivo existente não altera nada.
    - _Requirements: 7.2, 8.6, 8.7, 17.5, 17.6, 19.4, 19.5_
  - [x] 10.3 Testar a auditoria
    - Projeto limpo aprovado. Violações de `git::`, `iox`, `iox_vpc`, `vpc_iox` (achados) e `ioxide` (sem achado). `description` ausente em `variable` e `output`. `0.0.0.0/0` na porta 22.
    - Diretório inexistente e diretório sem `.tf`.
    - _Requirements: 11.2, 11.5, 11.7, 11.8, 12.1, 12.2, 13.1, 19.6_
  - [x] 10.4 Testar `tf_runner` com duplos de processo
    - Argumentos exatos (`fmt -check -recursive -no-color` e `validate -json -no-color`), `shell=False` e lista de argumentos. `fmt` com falha. `validate` com erro de sintaxe (`erro`), só com falta de `init` (`alerta`) e misto (`erro`). Ausência do binário e timeout. Garantir que só `fmt` e `validate` são chamados.
    - Rodar a suíte com `which` devolvendo `None` para confirmar que ela não depende do binário.
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8, 18.2, 19.7_
  - [x] 10.5 Testar o conteúdo estático do pacote
    - Os templates do blueprint real não contêm `git::` nem `iox`. O código em `src/**/*.py` não contém nomes de provedores nem de clientes. O prompt contém as instruções-chave e os cinco tópicos na ordem. A governança contém os termos esperados.
    - Quando `uv build` estiver disponível, construir o wheel e confirmar a presença dos `.j2`, `.yaml` e `.md`.
    - _Requirements: 1.4, 2.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 10.1, 10.3, 16.1, 16.2, 16.3, 16.4, 16.5, 17.1, 17.2, 17.3, 17.4, 17.7_
  - [x] 10.6 Testar a integração entre geração e auditoria
    - Gerar o blueprint de exemplo com os defaults (e `com_vpn=True`) e auditar com `which` devolvendo `None`. O relatório deve vir com `aprovado = true`.
    - _Requirements: 10.4_

- [x] 11. Escrever o `README.md`
  - Documentar o propósito, a estrutura de `blueprints/`, `rules/` e `prompts/`, e como adicionar um novo blueprint.
  - Documentar `uv run pytest` e `uv run mcp dev src/mcp_devops_iox/server.py`.
  - Incluir o snippet de `~/.kiro/settings/mcp.json` com `uv run --directory /home/graa/iox/repos/mcp-devops-iox mcp-devops-iox`.
  - Documentar que o servidor não executa `terraform apply` e que o Engenheiro aplica o código gerado.
  - Documentar as limitações da auditoria (portas por variável, egress ignorado, `::/0` não avaliado).
  - Adicionar ao conjunto de testes uma verificação de que o README contém os comandos e um JSON de `mcp.json` válido.
  - _Requirements: 20.1, 20.2, 20.3, 20.4, 20.5_

- [x] 12. Checkpoint final
  - Rodar `uv run pytest` com a suíte completa. Perguntar ao usuário se houver dúvidas.

## Notes

- Tarefas marcadas com `*` são opcionais e podem ser puladas para um MVP mais rápido. Os testes de exemplo das tarefas 9.2, 10 e 11 não são opcionais, porque o Req 19 exige a suíte unitária.
- Cada tarefa referencia requisitos específicos para rastreabilidade, e cada teste de propriedade referencia uma propriedade do design.
- Nos testes de propriedade que usam diretórios, criar `tempfile.TemporaryDirectory()` dentro do corpo do teste para ter um diretório novo por exemplo.
- Aplicar o código gerado (`terraform apply`) é sempre responsabilidade do Engenheiro.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1", "5.1", "5.2", "5.5", "7.1", "7.2", "8.1", "8.2", "8.3"] },
    { "id": 3, "tasks": ["2.2", "2.3", "2.4", "2.5", "3.1", "5.3", "5.4", "5.9", "5.10", "7.3", "7.4"] },
    { "id": 4, "tasks": ["3.2", "5.6", "5.11", "5.12"] },
    { "id": 5, "tasks": ["3.3", "3.4", "3.5", "3.6", "3.7", "3.8", "3.9", "3.10", "3.11", "3.12", "5.7", "5.8", "5.13", "5.14", "5.15", "9.1"] },
    { "id": 6, "tasks": ["4", "6", "9.2", "10.1", "10.2", "10.3", "10.4", "10.5", "10.6"] },
    { "id": 7, "tasks": ["11"] },
    { "id": 8, "tasks": ["12"] }
  ]
}
```
