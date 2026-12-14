# mcp-devops-iox

Servidor MCP (stdio) que ajuda o Engenheiro a desenhar e entregar código Terraform. Ele oferece blueprints parametrizados, regras de governança, um roteiro de entrevista de arquitetura e uma auditoria de entrega.

## Propósito

- Expor um catálogo de blueprints Terraform (templates Jinja2) que o Agente consulta e renderiza.
- Publicar as regras de governança da entrega como resource.
- Conduzir a entrevista de arquitetura por meio de um prompt.
- Auditar o código gerado antes da entrega (termos bloqueados, `description`, portas abertas, `terraform fmt` e `validate`).

## Capacidades

| Tipo | Nome | Função |
| --- | --- | --- |
| Resource | `governanca://regras` | Concatena os arquivos `rules/*.md` em ordem alfabética. |
| Prompt | `grill_me_arquitetura(orgao, sistema)` | Entrevista uma pergunta por vez, em cinco tópicos, e só gera código após confirmação. |
| Tool | `listar_blueprints` | Lista os blueprints, com filtro opcional por provider. |
| Tool | `detalhar_blueprint` | Retorna descrição, parâmetros e arquivos condicionais de um blueprint. |
| Tool | `gerar_blueprint` | Valida os parâmetros e escreve os arquivos `.tf` no diretório de destino. |
| Tool | `auditar_entrega` | Audita um diretório e devolve um relatório com achados por severidade. |

## Estrutura do projeto

```text
src/mcp_devops_iox/
├── blueprints/<provider>/<categoria>/<nome_padrao>/
│   ├── blueprint.yaml      # name, description, parameters, conditional_files
│   └── *.tf.j2             # templates Jinja2
├── rules/                  # regras de governança em Markdown
└── prompts/                # textos dos prompts em Markdown
```

Exemplo incluído: `blueprints/aws/landing-zone/padrao/`.

O `blueprint.yaml` tem os campos:

- `name` e `description`: identificação do blueprint.
- `parameters`: lista de parâmetros, cada um com `name`, `type` (`string`, `number`, `bool`, `list` ou `map`), `description`, `required` e `default` (do tipo declarado).
- `conditional_files`: mapa de template para flag booleana, por exemplo `vpn.tf.j2: com_vpn`. O template só é renderizado quando a flag (um parâmetro `bool`) é verdadeira.

Todo `*.tf.j2` do primeiro nível que não esteja em `conditional_files` é renderizado sempre. O arquivo gerado perde o sufixo `.j2`.

## Como adicionar um novo blueprint

1. Crie `src/mcp_devops_iox/blueprints/<provider>/<categoria>/<nome_padrao>/`. São exatamente três níveis.
2. Escreva o `blueprint.yaml` com `name`, `description`, `parameters` e, se preciso, `conditional_files`.
3. Escreva os templates `*.tf.j2`. Variáveis indefinidas abortam a geração, então declare cada parâmetro usado.
4. Declare os recursos diretamente, sem `module` e sem fontes `git::`. Toda `variable` e `output` precisa de `description`.
5. Rode `uv run pytest`. Descritores inválidos aparecem como avisos em `listar_blueprints`.

## Comandos

Testes (não precisam do binário `terraform`):

```bash
uv run pytest
```

Inspeção interativa do servidor:

```bash
uv run mcp dev src/mcp_devops_iox/server.py
```

## Configuração no Kiro

Adicione ao `~/.kiro/settings/mcp.json`:

```json
{
  "mcpServers": {
    "mcp-devops-iox": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/home/graa/iox/repos/mcp-devops-iox",
        "mcp-devops-iox"
      ]
    }
  }
}
```

## Aviso: o servidor não aplica nada

O servidor não executa `terraform apply`, `destroy`, `import` nem `plan`, e não chama APIs de nuvem. Ele só escreve arquivos locais e roda `terraform fmt` e `terraform validate` na auditoria. A aplicação do código gerado é sempre feita pelo Engenheiro.

Antes de aplicar, confirme a conta e use um perfil explícito:

```bash
aws sts get-caller-identity --profile <perfil>
```

O shell pode ter um `AWS_PROFILE` de outra conta definido.

## Limitações da auditoria

- Portas definidas por variável não são avaliadas. Só inteiros literais em `from_port`, `to_port` e `port` entram na checagem.
- Blocos de egress são ignorados.
- O CIDR `::/0` (IPv6) não é avaliado, apenas `0.0.0.0/0`.
- Termos bloqueados compostos só por letras e dígitos exigem que o caractere vizinho não seja letra nem dígito. Assim `ioxide` não gera achado, mas `nome_iox` gera.
- Diretórios `.terraform` e `.git` são ignorados na varredura.
- `terraform validate` sem `terraform init` prévio vira alerta, não erro. Sem o binário `terraform`, as verificações são puladas e o relatório informa o motivo.
