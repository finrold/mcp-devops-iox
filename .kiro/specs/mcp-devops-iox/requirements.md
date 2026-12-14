# Requirements Document

## Introduction

O `mcp-devops-iox` é um servidor MCP interno, escrito em Python, que apoia engenheiros DevOps em três atividades: conduzir entrevistas de arquitetura (`grill-me`), gerar código Terraform determinístico e autocontido (standalone) a partir de blueprints, e auditar entregas Terraform para múltiplos clientes e provedores de nuvem.

O servidor roda 100% local, via transporte `stdio`, e é gerenciado com `uv`. O código Python é agnóstico a provedor, cliente e recurso de cloud. Todo conhecimento de arquitetura vem de dados: blueprints (`blueprint.yaml` mais templates `*.tf.j2`) e regras de governança (`*.md`). O servidor nunca executa `terraform apply`, nunca acessa a nuvem e nunca grava fora do diretório de destino informado pelo engenheiro.

O escopo inicial inclui o pacote completo, a regra `governanca-entrega.md`, um blueprint de exemplo `aws/landing-zone/padrao` (com arquivo condicional `vpn.tf.j2` ativado por `com_vpn`), testes unitários com `pytest` e um `README.md` com instruções de teste e de configuração no Kiro.

Premissas adotadas (ajustáveis na revisão):

- A busca de termos bloqueados na auditoria ignora diferença entre maiúsculas e minúsculas. Termos alfanuméricos (como `iox`) são buscados apenas quando não têm letra ou dígito ASCII imediatamente antes ou depois, de modo que `iox_vpc` e `vpc_iox` são detectados, e termos com outros caracteres (como `git::`) são buscados como substring.
- `gerar_blueprint` não sobrescreve arquivos existentes no diretório de destino.
- Os tipos de parâmetro suportados em `blueprint.yaml` são `string`, `number`, `bool`, `list` e `map`.
- A auditoria executa `terraform fmt -check -recursive` e `terraform validate` sem executar `terraform init`. Quando `validate` falhar somente por falta de inicialização, a falha é relatada como alerta e não reprova a auditoria. Erros de sintaxe continuam como erro.

## Glossary

- **Servidor_MCP**: O processo Python `mcp-devops-iox`, construído com FastMCP, que expõe resource, prompt e tools via transporte `stdio`.
- **Blueprint**: Diretório em `blueprints/<provider>/<categoria>/<nome_padrao>/` que contém um `blueprint.yaml` e arquivos `*.tf.j2`.
- **Caminho_Blueprint**: Identificador relativo de um Blueprint no formato `<provider>/<categoria>/<nome_padrao>`, por exemplo `aws/landing-zone/padrao`.
- **Descritor_Blueprint**: O arquivo `blueprint.yaml`, que define `name`, `description`, `parameters` e `conditional_files`.
- **Parametro**: Entrada declarada em `parameters` do Descritor_Blueprint, com nome, tipo, obrigatoriedade, valor default e descrição.
- **Arquivo_Condicional**: Template `.j2` listado em `conditional_files`, mapeado para um Parametro do tipo `bool` que ativa sua geração.
- **Flag_Condicional**: O Parametro `bool` associado a um Arquivo_Condicional.
- **Template**: Arquivo `*.tf.j2` renderizado com Jinja2 em modo `StrictUndefined`.
- **Regras_Governanca**: Conjunto de arquivos `.md` no diretório `rules/`.
- **Diretorio_Destino**: Diretório informado pelo engenheiro onde `gerar_blueprint` escreve os arquivos `.tf`.
- **Diretorio_Projeto**: Diretório informado pelo engenheiro que `auditar_entrega` varre recursivamente.
- **Relatorio_Auditoria**: Estrutura retornada por `auditar_entrega`, com achados (severidade, arquivo, linha, regra violada, mensagem) e o resultado das verificações do Terraform.
- **Termo_Bloqueado**: Texto que não pode aparecer em arquivos `.tf` entregues: `git::`, `iox` e os termos extras informados na chamada.
- **Termo_Alfanumerico**: Termo_Bloqueado composto somente por letras, dígitos e underscore (`[A-Za-z0-9_]+`), como `iox`.
- **Termo_Literal**: Termo_Bloqueado que contém ao menos um caractere fora do conjunto de um Termo_Alfanumerico, como `git::`.
- **Porta_Sensivel**: Uma das portas 22, 3389, 5432, 3306 e 1433.
- **Engenheiro**: Pessoa que usa o Kiro conectado ao Servidor_MCP.
- **Agente**: O agente do Kiro que consome o prompt e as tools do Servidor_MCP.
- **Arvore_Decisao**: Sequência de tópicos da entrevista: Landing Zone/Rede, Conectividade On-Premise, Camada de Dados, Compute/EKS e Governança/Tags.

## Requirements

### Requirement 1: Empacotamento e execução local

**User Story:** Como Engenheiro, quero instalar e executar o servidor localmente com `uv`, para usá-lo no Kiro sem depender de infraestrutura externa.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL expor suas capacidades somente pelo transporte `stdio`.
2. THE Servidor_MCP SHALL ser definido em um `pyproject.toml` que declara as dependências `mcp[cli]`, `jinja2` e `pyyaml`.
3. THE Servidor_MCP SHALL usar `hatchling` como backend de build.
4. THE Servidor_MCP SHALL incluir no wheel os arquivos `.j2`, `.yaml` e `.md` presentes em `blueprints/` e `rules/`.
5. THE Servidor_MCP SHALL declarar o entrypoint de console `mcp-devops-iox` no `pyproject.toml`.
6. WHEN o comando `mcp-devops-iox` é executado, THE Servidor_MCP SHALL iniciar o servidor FastMCP no transporte `stdio`.
7. THE Servidor_MCP SHALL operar sem abrir conexões de rede nem exigir credenciais de provedor de nuvem.

### Requirement 2: Descoberta data-driven de Blueprints

**User Story:** Como mantenedor da equipe, quero que novos padrões sejam adicionados apenas como arquivos de dados, para evoluir o catálogo sem alterar código Python.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL descobrir Blueprints exclusivamente a partir da estrutura de diretórios `blueprints/<provider>/<categoria>/<nome_padrao>/` que contenha um Descritor_Blueprint.
2. THE Servidor_MCP SHALL conter código Python sem nomes de provedores, clientes ou recursos de cloud codificados.
3. WHEN um novo diretório de Blueprint válido é adicionado a `blueprints/`, THE Servidor_MCP SHALL incluí-lo nas listagens sem alteração de código Python.
4. IF um diretório sob `blueprints/` não contém um Descritor_Blueprint, THEN THE Servidor_MCP SHALL ignorá-lo na listagem.
5. IF um Descritor_Blueprint não é um YAML válido ou não define `name`, `description` e `parameters`, THEN THE Servidor_MCP SHALL omitir o Blueprint da listagem e registrar o motivo em um aviso no retorno.

### Requirement 3: Resource de governança

**User Story:** Como Engenheiro, quero consultar as regras de governança como um resource MCP, para que o Agente conheça os critérios de entrega antes de gerar código.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL expor o resource `governanca://regras`.
2. WHEN o resource `governanca://regras` é lido, THE Servidor_MCP SHALL retornar a concatenação do conteúdo de todos os arquivos `.md` de `rules/` em ordem alfabética de nome de arquivo.
3. WHEN o resource `governanca://regras` é lido, THE Servidor_MCP SHALL preceder o conteúdo de cada arquivo com um separador que identifica o nome do arquivo de origem.
4. IF o diretório `rules/` não contém arquivos `.md`, THEN THE Servidor_MCP SHALL retornar uma mensagem informando que não há regras de governança disponíveis.

### Requirement 4: Prompt de entrevista `grill_me_arquitetura`

**User Story:** Como Engenheiro, quero que o Agente me entreviste de forma rigorosa antes de gerar código, para que cada decisão de arquitetura seja explícita e confirmada.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL expor o prompt `grill_me_arquitetura` com os parâmetros `orgao` e `sistema`, ambos do tipo string.
2. WHEN o prompt `grill_me_arquitetura` é solicitado, THE Servidor_MCP SHALL incluir no texto retornado os valores de `orgao` e `sistema`.
3. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a fazer uma única pergunta por vez.
4. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a percorrer a Arvore_Decisao na ordem Landing Zone/Rede, Conectividade On-Premise, Camada de Dados, Compute/EKS e Governança/Tags.
5. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a consultar a tool `listar_blueprints` e a sugerir o padrão recomendado da equipe em cada pergunta.
6. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a resolver dependências entre respostas, incluindo perguntar BGP versus rotas estáticas e os CIDRs on-premise quando a resposta escolher VPN.
7. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a perguntar sobre `TargetGroupBinding` quando a resposta escolher EKS com ALB externo.
8. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a apresentar um resumo final consolidado das decisões antes de gerar qualquer código.
9. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a chamar `gerar_blueprint` somente depois de receber confirmação explícita do Engenheiro sobre o resumo final.
10. THE Servidor_MCP SHALL instruir, pelo prompt `grill_me_arquitetura`, o Agente a consultar o resource `governanca://regras` durante a entrevista.

### Requirement 5: Tool `listar_blueprints`

**User Story:** Como Engenheiro, quero listar os padrões disponíveis, para escolher o blueprint adequado à arquitetura.

#### Acceptance Criteria

1. WHEN `listar_blueprints` é chamada sem `provider`, THE Servidor_MCP SHALL retornar o Caminho_Blueprint e a `description` de todos os Blueprints válidos.
2. WHEN `listar_blueprints` é chamada com `provider`, THE Servidor_MCP SHALL retornar somente os Blueprints cujo primeiro segmento do Caminho_Blueprint é igual a `provider`.
3. THE Servidor_MCP SHALL retornar a lista de `listar_blueprints` em ordem alfabética de Caminho_Blueprint.
4. IF nenhum Blueprint corresponde ao filtro `provider`, THEN THE Servidor_MCP SHALL retornar uma lista vazia.

### Requirement 6: Tool `detalhar_blueprint`

**User Story:** Como Engenheiro, quero ver os parâmetros de um blueprint, para saber o que informar antes de gerar o código.

#### Acceptance Criteria

1. WHEN `detalhar_blueprint` é chamada com um Caminho_Blueprint válido, THE Servidor_MCP SHALL retornar `name`, `description`, e para cada Parametro o nome, tipo, obrigatoriedade, default e descrição.
2. WHEN `detalhar_blueprint` é chamada com um Caminho_Blueprint válido que define `conditional_files`, THE Servidor_MCP SHALL retornar o mapeamento de cada Arquivo_Condicional para sua Flag_Condicional.
3. IF o Caminho_Blueprint não corresponde a um Blueprint existente, THEN THE Servidor_MCP SHALL retornar um erro que identifica o Caminho_Blueprint informado.
4. IF o Caminho_Blueprint resolve para um local fora do diretório `blueprints/`, THEN THE Servidor_MCP SHALL rejeitar a chamada com um erro de caminho inválido.

### Requirement 7: Validação de parâmetros em `gerar_blueprint`

**User Story:** Como Engenheiro, quero que a geração falhe cedo e com mensagem clara quando os parâmetros estiverem incorretos, para não produzir código incompleto.

#### Acceptance Criteria

1. WHEN `gerar_blueprint` é chamada, THE Servidor_MCP SHALL validar os parâmetros recebidos contra o Descritor_Blueprint antes de escrever qualquer arquivo.
2. IF um Parametro obrigatório sem default está ausente em `parametros`, THEN THE Servidor_MCP SHALL retornar um erro que lista os nomes dos Parametros ausentes e não escrever nenhum arquivo.
3. IF o valor de um Parametro não corresponde ao tipo declarado, THEN THE Servidor_MCP SHALL retornar um erro que identifica o Parametro, o tipo esperado e o tipo recebido, e não escrever nenhum arquivo.
4. IF `parametros` contém um nome que não está declarado no Descritor_Blueprint, THEN THE Servidor_MCP SHALL retornar um erro que lista os nomes desconhecidos e não escrever nenhum arquivo.
5. WHEN um Parametro não obrigatório está ausente em `parametros`, THE Servidor_MCP SHALL aplicar o valor `default` declarado no Descritor_Blueprint.
6. IF o Caminho_Blueprint resolve para um local fora do diretório `blueprints/`, THEN THE Servidor_MCP SHALL rejeitar a chamada com um erro de caminho inválido e não escrever nenhum arquivo.

### Requirement 8: Renderização e escrita em `gerar_blueprint`

**User Story:** Como Engenheiro, quero gerar arquivos Terraform puros e determinísticos no meu diretório de projeto, para revisar e aplicar o código por conta própria.

#### Acceptance Criteria

1. WHEN `gerar_blueprint` é chamada com parâmetros válidos, THE Servidor_MCP SHALL renderizar cada Template selecionado com Jinja2 em modo `StrictUndefined`.
2. WHEN um Template é renderizado, THE Servidor_MCP SHALL escrever o resultado em `Diretorio_Destino` com o nome do Template sem o sufixo `.j2`.
3. WHEN `gerar_blueprint` é chamada duas vezes com o mesmo Caminho_Blueprint e os mesmos parametros em diretórios de destino distintos, THE Servidor_MCP SHALL produzir arquivos com conteúdo idêntico byte a byte.
4. IF um Template referencia uma variável que não existe no contexto de renderização, THEN THE Servidor_MCP SHALL retornar um erro que identifica o Template e a variável, e não escrever nenhum arquivo.
5. WHEN `gerar_blueprint` conclui com sucesso, THE Servidor_MCP SHALL retornar a lista dos caminhos dos arquivos criados.
6. IF `Diretorio_Destino` não existe, THEN THE Servidor_MCP SHALL criá-lo antes de escrever os arquivos.
7. IF qualquer arquivo a ser criado já existe em `Diretorio_Destino`, THEN THE Servidor_MCP SHALL retornar um erro que lista os arquivos em conflito e não escrever nenhum arquivo.
8. THE Servidor_MCP SHALL escrever arquivos somente dentro de `Diretorio_Destino`.

### Requirement 9: Arquivos condicionais

**User Story:** Como Engenheiro, quero que recursos opcionais, como VPN, só sejam gerados quando eu os escolher, para manter o código mínimo.

#### Acceptance Criteria

1. WHEN o valor da Flag_Condicional de um Arquivo_Condicional é `True`, THE Servidor_MCP SHALL renderizar e escrever esse Arquivo_Condicional.
2. WHEN o valor da Flag_Condicional de um Arquivo_Condicional é `False`, THE Servidor_MCP SHALL omitir esse Arquivo_Condicional do resultado.
3. THE Servidor_MCP SHALL renderizar e escrever todo Template que não está listado em `conditional_files`.
4. IF uma Flag_Condicional em `conditional_files` não corresponde a um Parametro do tipo `bool` declarado no Descritor_Blueprint, THEN THE Servidor_MCP SHALL tratar o Blueprint como inválido e rejeitar sua geração com um erro que identifica a flag.
5. IF um Arquivo_Condicional listado em `conditional_files` não existe no diretório do Blueprint, THEN THE Servidor_MCP SHALL tratar o Blueprint como inválido e rejeitar sua geração com um erro que identifica o arquivo.

### Requirement 10: Código gerado autocontido

**User Story:** Como Engenheiro, quero que o Terraform gerado seja entregável ao cliente sem dependências internas, para que a entrega seja autocontida.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL fornecer Templates que não contêm referências a módulos com origem `git::`.
2. THE Servidor_MCP SHALL fornecer Templates cujo código gerado declara os recursos diretamente, sem `module` apontando para repositórios privados.
3. THE Servidor_MCP SHALL fornecer Templates sem o termo `iox` no conteúdo gerado.
4. WHEN `gerar_blueprint` conclui com os parâmetros default do Blueprint de exemplo, THE Servidor_MCP SHALL produzir arquivos que passam em `auditar_entrega` sem achados de severidade erro.

### Requirement 11: Auditoria de termos bloqueados

**User Story:** Como Engenheiro, quero detectar referências internas no código antes de entregá-lo ao cliente, para evitar vazamento de informação interna.

#### Acceptance Criteria

1. WHEN `auditar_entrega` é chamada, THE Servidor_MCP SHALL varrer recursivamente todos os arquivos `.tf` em `Diretorio_Projeto`.
2. WHEN um arquivo `.tf` contém um Termo_Bloqueado, THE Servidor_MCP SHALL registrar um achado de severidade erro com o arquivo, o número da linha e o termo encontrado.
3. THE Servidor_MCP SHALL comparar os Termos_Bloqueados sem diferenciar maiúsculas e minúsculas.
4. WHERE `termos_extras_bloqueados` é informado, THE Servidor_MCP SHALL tratar cada termo informado como Termo_Bloqueado adicional na mesma chamada.
5. WHEN um Termo_Bloqueado é um Termo_Alfanumerico, THE Servidor_MCP SHALL buscá-lo somente quando não há letra ou dígito ASCII imediatamente antes nem depois da ocorrência (`(?<![A-Za-z0-9])<termo>(?![A-Za-z0-9])`), de modo que `iox` corresponda a `iox`, `iox-prod`, `iox_vpc` e `vpc_iox`, e não corresponda a `ioxide` nem a `audiox1`.
6. WHEN um Termo_Bloqueado é um Termo_Literal, THE Servidor_MCP SHALL buscá-lo como substring, de modo que `git::` corresponda a qualquer ocorrência de `git::` independentemente dos caracteres adjacentes.
7. IF `Diretorio_Projeto` não existe ou não é um diretório, THEN THE Servidor_MCP SHALL retornar um erro que identifica o caminho informado.
8. IF `Diretorio_Projeto` não contém arquivos `.tf`, THEN THE Servidor_MCP SHALL retornar um Relatorio_Auditoria com um alerta informando que nenhum arquivo `.tf` foi encontrado.

### Requirement 12: Auditoria de descrições

**User Story:** Como Engenheiro, quero que toda variável e output tenha descrição, para que o código entregue seja documentado.

#### Acceptance Criteria

1. WHEN um bloco `variable` em um arquivo `.tf` não contém o atributo `description`, THE Servidor_MCP SHALL registrar um achado de severidade erro com o arquivo, o número da linha e o nome da variável.
2. WHEN um bloco `output` em um arquivo `.tf` não contém o atributo `description`, THE Servidor_MCP SHALL registrar um achado de severidade erro com o arquivo, o número da linha e o nome do output.
3. WHEN um bloco `variable` ou `output` contém o atributo `description` com valor vazio, THE Servidor_MCP SHALL registrar um achado de severidade erro para esse bloco.

### Requirement 13: Auditoria de exposição em portas sensíveis

**User Story:** Como Engenheiro, quero ser alertado sobre exposição de portas sensíveis à internet, para corrigir regras de rede inseguras antes da entrega.

#### Acceptance Criteria

1. WHEN uma regra de rede em um arquivo `.tf` permite o CIDR `0.0.0.0/0` e o intervalo de portas da regra inclui uma Porta_Sensivel, THE Servidor_MCP SHALL registrar um achado de severidade alerta com o arquivo, o número da linha e a porta envolvida.
2. WHEN uma regra de rede permite o CIDR `0.0.0.0/0` e nenhuma Porta_Sensivel está contida no intervalo da regra, THE Servidor_MCP SHALL omitir achado de exposição para essa regra.
3. WHEN uma regra de rede permite o CIDR `0.0.0.0/0` com intervalo de portas de `0` a `65535` ou protocolo `-1`, THE Servidor_MCP SHALL registrar um achado de severidade alerta para cada Porta_Sensivel coberta.

### Requirement 14: Verificações do Terraform na auditoria

**User Story:** Como Engenheiro, quero que a auditoria execute as verificações nativas do Terraform quando disponíveis, para garantir formatação e validade da sintaxe.

#### Acceptance Criteria

1. WHILE o binário `terraform` está disponível no `PATH`, THE Servidor_MCP SHALL executar `terraform fmt -check -recursive` em `Diretorio_Projeto` durante `auditar_entrega`.
2. WHILE o binário `terraform` está disponível no `PATH`, THE Servidor_MCP SHALL executar `terraform validate` em `Diretorio_Projeto` durante `auditar_entrega`.
3. WHEN `terraform fmt -check -recursive` retorna código de saída diferente de zero, THE Servidor_MCP SHALL registrar um achado de severidade erro com a saída do comando.
4. WHEN `terraform validate` retorna código de saída diferente de zero por erro de sintaxe ou de configuração, THE Servidor_MCP SHALL registrar um achado de severidade erro com a saída do comando.
5. WHEN `terraform validate` retorna código de saída diferente de zero e todos os erros reportados decorrem somente da falta de `terraform init` (providers ou módulos não instalados), THE Servidor_MCP SHALL registrar um achado de severidade alerta que informa que o projeto não foi inicializado, sem tratá-lo como achado de severidade erro.
6. IF o binário `terraform` não está disponível no `PATH`, THEN THE Servidor_MCP SHALL registrar no Relatorio_Auditoria que as verificações do Terraform foram ignoradas e o motivo.
7. IF a execução de um comando do Terraform excede 120 segundos, THEN THE Servidor_MCP SHALL interromper o comando e registrar um achado que indica o tempo excedido.
8. THE Servidor_MCP SHALL executar somente `terraform fmt -check -recursive` e `terraform validate`, sem executar `apply`, `destroy`, `import`, `init` ou `plan`.

### Requirement 15: Relatório de auditoria

**User Story:** Como Engenheiro, quero um relatório estruturado, para decidir se a entrega está pronta.

#### Acceptance Criteria

1. WHEN `auditar_entrega` conclui, THE Servidor_MCP SHALL retornar um Relatorio_Auditoria que contém a lista de achados, o total de achados por severidade e um indicador de aprovação.
2. WHEN o Relatorio_Auditoria não contém achados de severidade erro, THE Servidor_MCP SHALL definir o indicador de aprovação como verdadeiro.
3. WHEN o Relatorio_Auditoria contém ao menos um achado de severidade erro, THE Servidor_MCP SHALL definir o indicador de aprovação como falso.
4. THE Servidor_MCP SHALL ordenar os achados por arquivo e número de linha.
5. THE Servidor_MCP SHALL executar `auditar_entrega` sem modificar nenhum arquivo em `Diretorio_Projeto`.

### Requirement 16: Governança de entrega

**User Story:** Como mantenedor da equipe, quero as regras de entrega documentadas em arquivo, para que o Agente e os engenheiros sigam o mesmo critério.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL incluir o arquivo `rules/governanca-entrega.md`.
2. THE Servidor_MCP SHALL incluir em `governanca-entrega.md` a descrição da regra de entrega autocontida, com proibição de módulos `git::` e de termos internos.
3. THE Servidor_MCP SHALL incluir em `governanca-entrega.md` a descrição da exigência de `description` em todos os blocos `variable` e `output`.
4. THE Servidor_MCP SHALL incluir em `governanca-entrega.md` a descrição da restrição de `0.0.0.0/0` em Portas_Sensiveis.
5. THE Servidor_MCP SHALL incluir em `governanca-entrega.md` a descrição das tags obrigatórias de recursos e os critérios de aprovação da auditoria.

### Requirement 17: Blueprint de exemplo `aws/landing-zone/padrao`

**User Story:** Como Engenheiro, quero um blueprint completo de exemplo, para validar o fluxo de ponta a ponta e servir de modelo para novos padrões.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL incluir o Blueprint `aws/landing-zone/padrao` com os arquivos `blueprint.yaml`, `main.tf.j2`, `variables.tf.j2`, `outputs.tf.j2` e `vpn.tf.j2`.
2. THE Descritor_Blueprint de `aws/landing-zone/padrao` SHALL declarar o Parametro `com_vpn` do tipo `bool` com default `false`.
3. THE Descritor_Blueprint de `aws/landing-zone/padrao` SHALL mapear `vpn.tf.j2` para `com_vpn` em `conditional_files`.
4. THE Descritor_Blueprint de `aws/landing-zone/padrao` SHALL declarar ao menos um Parametro obrigatório sem default.
5. WHEN `gerar_blueprint` é chamada para `aws/landing-zone/padrao` com `com_vpn` igual a `False`, THE Servidor_MCP SHALL produzir `main.tf`, `variables.tf` e `outputs.tf` e não produzir `vpn.tf`.
6. WHEN `gerar_blueprint` é chamada para `aws/landing-zone/padrao` com `com_vpn` igual a `True`, THE Servidor_MCP SHALL produzir `main.tf`, `variables.tf`, `outputs.tf` e `vpn.tf`.
7. THE Descritor_Blueprint de `aws/landing-zone/padrao` SHALL declarar a descrição de cada Parametro.

### Requirement 18: Segurança operacional

**User Story:** Como Engenheiro, quero garantias de que o servidor não altera nada além do pedido, para usá-lo com segurança em repositórios de clientes.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL ser somente leitura em relação à nuvem, sem executar chamadas de API de provedores nem comandos Terraform que alterem estado.
2. THE Servidor_MCP SHALL executar comandos externos sem interpretação por shell e com argumentos passados como lista.
3. IF `Diretorio_Destino` está vazio ou é uma string em branco, THEN THE Servidor_MCP SHALL rejeitar a chamada de `gerar_blueprint` com um erro de parâmetro inválido.
4. THE Servidor_MCP SHALL tratar o conteúdo de arquivos `.tf` auditados e de valores de parâmetros como dados, sem executá-los nem interpretá-los como instruções.

### Requirement 19: Testes automatizados

**User Story:** Como mantenedor, quero uma suíte de testes unitários, para evoluir blueprints e código com segurança.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL incluir testes `pytest` executáveis com `uv run pytest`.
2. THE Servidor_MCP SHALL incluir uma suíte de testes que cobre a listagem de Blueprints, com e sem filtro de `provider`.
3. THE Servidor_MCP SHALL incluir uma suíte de testes que cobre o detalhamento de um Blueprint existente e de um inexistente.
4. THE Servidor_MCP SHALL incluir uma suíte de testes que cobre a geração com `com_vpn` igual a `False` e igual a `True`.
5. THE Servidor_MCP SHALL incluir uma suíte de testes que cobre o erro por Parametro obrigatório ausente, verificando que nenhum arquivo é escrito.
6. THE Servidor_MCP SHALL incluir uma suíte de testes que cobre a auditoria de um projeto limpo e de um projeto com violações de termo bloqueado (incluindo os casos em que `iox_vpc` e `vpc_iox` são achados e `ioxide` não é achado), `description` ausente e `0.0.0.0/0` em Porta_Sensivel.
7. THE Servidor_MCP SHALL incluir uma suíte de testes que executa sem o binário `terraform` instalado.

### Requirement 20: Documentação

**User Story:** Como Engenheiro, quero instruções claras no README, para instalar, testar e conectar o servidor ao Kiro.

#### Acceptance Criteria

1. THE Servidor_MCP SHALL incluir um `README.md` que descreve o propósito, a estrutura de `blueprints/` e `rules/`, e como adicionar um novo Blueprint.
2. THE Servidor_MCP SHALL incluir um `README.md` que documenta o comando `uv run pytest`.
3. THE Servidor_MCP SHALL incluir um `README.md` que documenta o comando `uv run mcp dev` para inspeção interativa do servidor.
4. THE Servidor_MCP SHALL incluir um `README.md` com um snippet de `~/.kiro/settings/mcp.json` que aponta para o diretório local do projeto via `uv`.
5. THE Servidor_MCP SHALL incluir um `README.md` que documenta que o servidor não executa `terraform apply` e que a aplicação do código gerado é feita pelo Engenheiro.
