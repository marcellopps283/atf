# ATF — Testes do Antigravity antes da submissão

## Objetivo

Validar o ATF contra uma sessão **real** do Antigravity, não apenas contra os fixtures sintéticos do repositório. Registre para cada caso o comando, a versão do Antigravity, o sistema operacional, o arquivo de origem e o resultado. Não declare compatibilidade de importação/exportação até o caso `AG-05` ser concluído.

## Pré-requisitos

Em um clone limpo, com Python 3.10 ou superior:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[viewer]
atf --help
pytest -q -o pythonpath=src
```

Resultado esperado: o comando `atf` aparece, todos os testes passam e não há dependência de caminhos locais do autor.

Crie uma pasta de evidências que não será commitada, por exemplo `evidence/`, e guarde nela os JSONL originais, bundles gerados e saídas dos comandos abaixo.

## Casos obrigatórios para a demo

| ID | Caso | Como executar | Critério de aprovação |
|---|---|---|---|
| AG-01 | Sessão real curta | No Antigravity, crie uma sessão nova: peça para listar um diretório, ler um arquivo, editar um arquivo e executar um comando inofensivo. Feche a sessão e localize o `transcript.jsonl` original. | O log tem os quatro tipos de ação e não foi editado manualmente. |
| AG-02 | Conversão para ATF | `atf convert --from-agent antigravity --session-dir <sessao-real> --workspace-root <workspace> --output-path evidence/real.atf` | O comando termina com código 0; `atf validate evidence/real.atf` passa; `atf info` mostra agente, modelo, branch e commit reais. |
| AG-03 | Integridade do grafo | `atf lint evidence/real.atf` | Sem avisos de parent órfão ou chamada de ferramenta sem resultado. Se a sessão for encerrada durante uma ferramenta, registrar explicitamente o motivo; não usar esse bundle na demo. |
| AG-04 | Snapshots verificáveis | Antes de converter, altere um arquivo após a última leitura/escrita da sessão; depois abra o snapshot no viewer e compare seu hash com a versão que existia no momento da ação. | O produto deve ser preciso sobre o que preserva. Se o conteúdo for capturado somente no momento da conversão, a documentação deve dizer “snapshot no momento da conversão”, e não “no momento da operação”. |
| AG-05 | Exportação e reimportação real | `atf export --to-agent antigravity --bundle-path evidence/real.atf --output-dir evidence/exported`; aponte o Antigravity para essa sessão exportada ou execute o mecanismo oficial de abertura/importação disponível na versão testada. | O Antigravity reconhece a sessão sem edição manual; mensagens, ações, ordem e resultados permanecem coerentes. Uma simples existência de `transcript.jsonl` não conta como interoperabilidade. |
| AG-06 | MCP ponta a ponta | Cadastre `atf serve-mcp` na configuração MCP do Antigravity usando o executável do ambiente virtual. No chat, chame `atf_info`, `atf_recall`, `atf_remember` e `atf_handoff`. Reinicie o cliente e consulte a memória recém-gravada. | As quatro ferramentas aparecem e funcionam; `atf_remember` persiste após reinício; o protocolo não escreve logs no stdout. |

## Casos de borda e segurança

| ID | Cenário | Critério de aprovação |
|---|---|---|
| AG-07 | Duas ou mais chamadas de ferramenta no mesmo turno, com resultados em ordem diferente da chamada. | Cada `tool_result` preserva o `call_id` correto; não é permitido associar resultado por “última chamada pendente”. |
| AG-08 | Chamada sem resultado porque a sessão foi interrompida. | `lint` retorna falha não-zero ou há uma marca explícita de `timeout/cancelled`; não pode passar silenciosamente como bundle íntegro. |
| AG-09 | IDs duplicados, ciclo no `parent_id` e parent órfão em um `.atf` adulterado. | `validate` recusa IDs duplicados e ciclos; `lint` falha para erros estruturais. |
| AG-10 | ZIP malicioso contendo `snapshots/../../fora.txt`, caminho absoluto, barra invertida e entradas duplicadas. | Nenhum arquivo é criado fora do diretório de destino; o bundle é recusado ou o item é bloqueado com erro claro. |
| AG-11 | Bundle grande (>= 10 mil eventos) e snapshot binário grande. | Conversão, `info`, `lint`, viewer e `atf_recall` concluem sem travar ou consumir memória de forma desproporcional; registrar tempo e memória. |
| AG-12 | Conteúdo com segredo simulado (`sk-test-...`, token, chave privada de teste). | A equipe decide e documenta a política: preservar com aviso/opt-in, redigir, ou recusar. Em nenhum caso prometer “memória segura” sem essa decisão. |
| AG-13 | Windows, caminhos com espaços, Unicode e arquivo fora do workspace. | Conversão funciona para caminhos dentro do workspace e não captura arquivos externos. |

## Evidências para a submissão

Antes de publicar, anexar ou manter localmente:

- Uma gravação curta do fluxo AG-01 → AG-03 → viewer/MCP.
- Um bundle real que passa no lint, sem dados sensíveis.
- A versão exata do Antigravity e a estrutura de log observada.
- A transcrição de AG-05, que prova abertura pelo cliente destino.
- Uma tabela com casos AG-01 a AG-13, responsável, data, resultado e link para a evidência.

## Critério de go/no-go

Só submeter como “camada universal e interoperável” quando AG-01 a AG-06 estiverem aprovados. Se AG-05 ainda não for possível, apresente o projeto honestamente como **formato + conversor experimental**, não como portabilidade comprovada entre agentes.
