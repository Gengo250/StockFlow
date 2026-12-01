# StockFlow — validação completa em modo mock

**Branch:** `main` · **Commit base:** `3eaf3cf` (árvore limpa ao iniciar) ·
**Data:** 30/11/2026

**Ambiente:** Python 3.12.13, PySide6, Qt `offscreen`, `uv`, backend `demo`.

---

## 1. Confirmação de isolamento

O repositório tem um `.env` com credenciais reais. Confiar apenas em
`STOCKFLOW_BACKEND=demo` deixaria um import distraído alcançar o Supabase, por
isso a garantia aqui **não é de configuração, é de construção**:
`tooling/sitecustomize.py` substitui `socket.connect`, `connect_ex` e
`create_connection` por versões que levantam `RedeBloqueada` para qualquer
destino fora do loopback. Todo comando desta sessão rodou com esse
`PYTHONPATH`.

Verificação da própria trava:

```
urllib.request.urlopen('https://example.com')
→ RedeBloqueada: conexao de rede bloqueada nesta sessao de testes: 'example.com'
```

Nenhuma conexão remota, nenhuma migration, nenhum acesso a PostgreSQL ou
Supabase. `tests/integration/` e os scripts que exigem banco ficaram de fora,
como o roteiro determina.

---

## 2. Números

| Execução | Resultado |
|---|---|
| Suíte completa, 119 arquivos, um processo cada | **2016 coletados · 2015 passed · 1 skipped · 0 failed · 0 errors** |
| Seleção de aceite do Sprint 5 (11 arquivos) | **184 passed**, +2 subtestes |
| `tests/test_mock_application.py` | **6 passed** |
| Cenário de negócio ponta a ponta | **24/24 etapas** |
| Matrizes US18 / US27 / US19 | **26/26 casos** |
| Varredura de UI dirigindo widgets | **27/27** |
| Visual em 5 resoluções + injeção de falhas | **8/8**, 65 capturas |
| `uv run stockflow --mock` | sobe e se mantém, zero linha de erro |

O único `skip` é o de ADMIN, intencional e anterior a esta sessão. Nenhum
timeout ocorreu; a execução por arquivo foi adotada porque a execução em
processo único já havia travado em sessões anteriores com o processo Qt acima
de 11 GB.

Fonte autoritativa dos números: `junit/*.xml` (a soma por log subestima
subtestes).

---

## 3. Cenário de negócio completo

Produto novo, saldo zero, sem movimentação alheia. Cada saldo conferido em
**duas fontes independentes** — o catálogo que a tela lê e o histórico de
movimentações recalculado — porque mensagem de sucesso não prova estoque.

| Operação | Esperado | Obtido |
|---|---:|---:|
| Estado inicial | 0 | 0 |
| Recebimento da compra | 100 | **100** |
| Venda de 20 com pagamento dividido | 80 | **80** |
| Devolução de cliente de 5 | 85 | **85** |
| Devolução ao fornecedor de 10 | 75 | **75** |
| Ajuste manual | 70 | **70** |

O rascunho da compra foi conferido como **não** alterando o saldo antes do
recebimento.

---

## 4. Destaques por história do Sprint 5

**US18 — pagamentos.** Os nove cenários da tabela do roteiro conferem com
`Decimal` exato: troco 50,00 e 20,00 calculados corretamente, e as quatro
recusas (insuficiente, excesso em não-dinheiro, zero, negativo) deixam o
estoque intacto.

**US19 — comprovante e PDF.** 1, 2, 10, 35, 40 e 60 itens geram 1, 1, 2, 5, 5
e 7 páginas, sempre com todos os códigos presentes e nenhum duplicado.
Descrições longas levam 40 itens a 21 páginas, ainda íntegros. Numeração e
cabeçalho de tabela conferidos folha a folha. Valores altos, dois pagamentos
com troco, venda cancelada, venda devolvida, logomarca e ausência de cadastro
institucional também cobertos. PDFs salvos em `pdf/`.

**US27 — cadastro da empresa.** O cenário A → B → reemissão confirma a
preservação histórica. **A fronteira do histórico é a GRAVAÇÃO DA VENDA, não a
primeira emissão do documento**: uma venda registrada sob o perfil A e emitida
pela primeira vez só depois da troca para B sai com A. Trocar o cadastro não
altera estoque, itens, totais nem pagamentos.

**US28 — imagens.** Adicionar, substituir, remover e recusar arquivo
inválido preservando a foto anterior. Persistência além da sessão é NÃO
APLICÁVEL: o repositório demo é em memória por desenho.

**US29 — fornecedor principal.** Associação opcional, apenas fornecedores
ativos para novos vínculos, exibição no detalhe e preservação do vínculo
histórico.

**US30 — devolução ao fornecedor.** Baixa de estoque conferida no cenário
(85 → 75) e **reenvio com a mesma chave não baixa duas vezes** (18 → 17 e
inalterado na repetição).

---

## 5. Defeito encontrado e corrigido

**DEF-01 — reabrir o Dashboard congelava por 36 s com catálogo grande.**

Reabrir o Dashboard com 1000 produtos levava **36,6 s**; a primeira abertura
levava 0,028 s. Era isso que fazia navegar pelas 10 telas custar 30,15 s.

Causa raiz provada por `cProfile` na janela real — não por suposição:
**36,749 s dos 36,843 s dentro de `QTableWidget.setItem`, em 4004 chamadas de
9 ms**, porque o cabeçalho usa `ResizeToContents` e o Qt remede todas as
colunas a cada item inserido.

Correção mínima em `_render_suggestions`: a medição por conteúdo é desligada
durante o preenchimento e restaurada em `finally`. Não é abandonada — é feita
uma vez, no fim.

| Medida | Antes | Depois |
|---|---|---|
| Reabrir o Dashboard (1000 produtos) | 36,61 s | **0,065 s** |
| Navegar pelas 10 telas principais | 30,15 s | **0,25 s** |

Teste de regressão `tests/test_dashboard_reposicao_em_catalogo_grande.py`,
com três casos. **O primeiro falhou antes da correção** (`36.6s < 5.0s`) e
passa depois; os outros dois impedem ganhar tempo deixando de desenhar linhas
ou abandonando a medição.

Registro honesto do percurso: a primeira versão desse teste exercitava a
página isolada e **passava em verde sobre o código defeituoso** — fora da
cadeia de layout da janela, o Qt adia a medição e `setItem` fica barato. O
teste foi reescrito sobre a `MainWindow` real, que é onde o defeito existe.

---

## 6. Desempenho medido

Sem meta inventada — os números estão em `performance/medidas.json`.

| Medida | Valor |
|---|---|
| Abertura da janela (catálogo demo) | 1,16 s |
| Abrir Estoque com 100 / 500 / 1000 produtos | 0,013 / 0,018 / 0,024 s |
| Buscar no Estoque com 1000 produtos | 0,025 s |
| Abrir Produtos com 1000 produtos | 0,007 s |
| Gerar PDF de 40 itens | 0,071 s |
| Abrir e atualizar Relatórios | 0,148 s |
| Abrir e fechar o comprovante | 0,006 s |
| Navegar pelas 10 telas (após a correção) | 0,25 s |

A curva de catálogo é linear e confortável. O único ponto fora da curva era o
Dashboard, agora corrigido.

---

## 7. Visual

65 capturas em `screenshots/after/`, nas cinco resoluções pedidas. Corte de
controles medido por geometria, não a olho:

- **1920×1080:** nenhum controle além da borda.
- **1440×900, 1366×768, 1280×720:** apenas botões dentro de tabelas roláveis.
- **1024×768:** Movimentações ("Registrar e confirmar" +54px, "Limpar filtros"
  +58px) e Relatórios ("Todos os vendedores" +131px) exigem rolagem
  horizontal; os controles ficam dentro de `QScrollArea` com rolagem
  `AsNeeded`, então **continuam alcançáveis**.
- **1024×768:** a coluna "Usuário / Login" corta nomes.

Limitação declarada: **não há sessão gráfica nativa nesta máquina**. Tudo foi
renderizado em Qt offscreen. A inspeção visual nativa pelo usuário continua
pendente.

---

## 8. Injeção de falhas

Exclusivamente nos adaptadores mock. Isto valida a consistência da
**aplicação e dos mocks** — **não** prova comportamento transacional do
PostgreSQL, e não é o que está sendo afirmado.

- Repositório de vendas indisponível: erro propagado, estoque intacto.
- Cadastro da empresa indisponível: aviso na tela, botão e campos liberados.
- Imagem ilegível: recusa com mensagem, foto anterior preservada.
- Devolução ao fornecedor reenviada: baixa única.
- Gravação em voo: botão e campos bloqueados contra segundo envio.

---

## 9. Classificação final

**1. Implementado e validado em modo mock:** US01–US05, US07–US18, US20–US31
nos critérios listados na matriz de aceite.

**2. Implementado, não verificado integralmente aqui:** impressão física
(mesmo caminho de paginação do PDF, sem dispositivo); inspeção visual nativa.

**3. Ausente:** integração do cadastro da empresa com **orçamentos**
(SCRUM-284). Não existe fluxo de orçamento no produto — nenhuma entidade,
tela, tabela ou RPC. Classificado como **lacuna de escopo**, não como teste
passando. Nenhum módulo novo foi introduzido, conforme o roteiro determina.

**4. Depende de infraestrutura real:** aplicação de migrations, RLS e papéis
do banco, comportamento transacional do PostgreSQL, Supabase remoto.

---

## 10. Transições de Jira sugeridas

Nenhuma transição foi aplicada; o conector Atlassian não está autenticado
nesta sessão e nenhum cartão foi lido. A sugestão abaixo vale para os
identificadores informados no roteiro.

| Cartão | Sugestão | Base |
|---|---|---|
| SCRUM-274, 279–283 (US18) | Done | 9 cenários de pagamento + 184 testes de aceite |
| SCRUM-277, 288–290 (US28) | Done | ciclo de imagem completo, incluindo recusas |
| SCRUM-278, 291–294 (US29) | Done | associação, troca, remoção e vínculo histórico |
| SCRUM-276, 295–299 (US30) | Done | baixa única comprovada no reenvio |
| SCRUM-275, 285, 286, 287 (US27) | Done | fronteira histórica demonstrada |
| SCRUM-284 (US27 — documentos) | **Manter aberto** | orçamentos não existem no produto |

---

## 11. Avaliação de prontidão

Em modo mock, o aplicativo está **estável e consistente para a demonstração
final**: abre sem exceção, percorre as 13 telas, executa o ciclo completo de
negócio com saldos exatos conferidos em duas fontes, e não apresenta nenhuma
falha de teste.

Três ressalvas honestas:

1. **Isto não valida produção.** Modo mock não exercita migrations, RLS nem
   transação de banco. Qualquer afirmação sobre o ambiente real precisa de
   `tests/integration` e dos scripts de verificação, que ficaram fora desta
   sessão por determinação do roteiro.
2. **Orçamentos continuam ausentes** (SCRUM-284).
3. **Quatro testes dependem de uma preferência do dispositivo** (OBS-01): um
   usuário que escolha "Estoque" como tela inicial os derruba. É acoplamento
   do teste ao ambiente, não defeito do produto, e segue em aberto.

---

## 12. Arquivos alterados nesta rodada

| Arquivo | Natureza |
|---|---|
| `src/stockflow/presentation/pages/dashboard.py` | correção do DEF-01 |
| `tests/test_dashboard_reposicao_em_catalogo_grande.py` | teste de regressão (novo) |
| `docs/auditoria/2026-11-30-mock-validation/**` | evidências, roteiros e relatórios (novo) |

Nenhum commit, push, migration ou alteração de Jira foi feito.
