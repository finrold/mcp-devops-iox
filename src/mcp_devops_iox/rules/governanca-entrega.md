# Governança de entrega

Estas regras valem para todo código Terraform gerado ou revisado com este servidor. A auditoria (`auditar_entrega`) verifica o que for possível de forma automática. O restante é responsabilidade do Engenheiro.

## 1. Entrega autocontida

A entrega deve funcionar sozinha, fora do ambiente da equipe que a produziu.

- É proibido usar módulos com origem `git::` (por exemplo `source = "git::https://..."`). Use módulos locais incluídos na entrega ou módulos publicados em registro público.
- É proibido deixar na entrega termos internos da empresa: nomes de repositórios, de contas, de times ou de ferramentas que o destinatário não tem. Isso vale para código, comentários, tags, descrições e nomes de recursos.
- Toda dependência deve estar dentro do diretório entregue ou ser declarada em `required_providers` com versão.

## 2. `description` obrigatória

- Todo bloco `variable` deve ter `description`, não vazia.
- Todo bloco `output` deve ter `description`, não vazia.
- A descrição diz o que o valor representa e, quando houver, a unidade ou o formato esperado.

## 3. Restrição de `0.0.0.0/0` em portas sensíveis

Regras de entrada (ingress) com origem `0.0.0.0/0` são proibidas nas portas:

| Porta | Serviço |
|---|---|
| 22 | SSH |
| 3389 | RDP |
| 5432 | PostgreSQL |
| 3306 | MySQL |
| 1433 | SQL Server |

- A restrição vale também para intervalos de portas que incluam uma dessas portas.
- Use CIDRs específicos, Security Groups de origem, VPN ou AWS Systems Manager Session Manager.
- Regras de saída (egress) não entram nesta verificação.

## 4. Tags obrigatórias

Todo recurso que aceita tags deve recebê-las, diretamente ou por `default_tags` do provider:

| Tag | Conteúdo |
|---|---|
| `Projeto` | Nome do projeto ou sistema |
| `Ambiente` | Ambiente, como `dev`, `hml` ou `prod` |
| `Responsavel` | Pessoa ou equipe responsável pelo recurso |
| `CentroCusto` | Centro de custo para rateio |
| `ManagedBy` | Ferramenta que gerencia o recurso, por exemplo `terraform` |

## 5. Critérios de aprovação da auditoria

Uma entrega só é aprovada quando todos os critérios abaixo são atendidos:

1. A auditoria não retorna achados de severidade `erro`.
2. Cada achado de severidade `alerta` tem justificativa registrada por escrito na entrega.
3. `terraform fmt -check` passa sem diferenças.
4. `terraform validate` passa sem erros.
5. O servidor não aplica nada. Ele não executa `terraform apply`, `plan`, `destroy` nem chamadas à AWS. O Engenheiro recebe os comandos e os executa por conta própria, depois de conferir a conta e o perfil.
