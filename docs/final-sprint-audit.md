# Auditoria final de sprint — StockFlow

Data da execução: 30/11/2026. Base: `main` em `8fba03e` (árvore limpa no início).
Ambiente: Python 3.12, PySide6 (Qt offscreen), PostgreSQL 16.9 compilado
localmente com `pgcrypto`.

Este documento registra o que foi **executado e medido** nesta rodada. Onde a
verificação não foi possível, o motivo está escrito; nenhum item foi marcado
como pronto por inferência.

---

## 1. Escopo entregue nesta rodada

| Item | Situação | Evidência |
|---|---|---|
| US27 — cadastro institucional da empresa | **Implementado** | §3 |
| US19 — paginação do comprovante em PDF | **Corrigido** | §4 |
| US18, US28, US29, US30 — validação | **Validados sem reimplementação** | §5 |
| Auditoria de regressão das sprints anteriores | **Sem regressão confirmada** | §6 |
| Reconciliação do Jira | **Bloqueada** — conector Atlassian não autenticado | §8 |

---

## 2. Aviso sobre a falha relatada da US19

O relatório anterior (`docs/ui/2026-11-30-us18-us28-us30/README.md`) registra
`tests/test_us19_comprovante_ui.py::test_pdf_paginates_long_items_without_losing_or_duplicating_codes`
falhando com `ITEM-027` duplicado.

**Essa falha não se reproduz neste ambiente.** Foi medido:

- o teste isolado passa (8 execuções consecutivas, 0 falhas);
- o arquivo inteiro passa (24 testes);
- a suíte geral completa, executada ANTES de qualquer alteração minha, deu
  **1964 passed, 1 skipped, 0 failed** (`scratchpad/full-suite-1.log`, 532 s).

A falha relatada depende das métricas da fonte do sistema: ela aparece quando
o acaso alinha uma linha da tabela exatamente sobre a dobra da página. A fonte
padrão aqui é `Sans Serif 9`, e nela nenhum item de 35 linhas curtas cai na
dobra.

**O defeito por trás dela é real e foi reproduzido de forma determinística.**
Com descrições de produto longas (~170 caracteres), a linha fica alta o
bastante para atravessar a quebra em qualquer fonte. Varredura de 615
comprovantes (5 configurações de fonte × 3 comprimentos de descrição × 41
contagens de itens, de 20 a 60) encontrou perda e duplicação de códigos em
todas as 5 fontes testadas, inclusive a padrão.

---

## 3. US27 — Cadastro da empresa e preservação histórica

Cartões Jira informados no pedido: SCRUM-275 (pai), SCRUM-284, SCRUM-285,
SCRUM-286, SCRUM-287. Antes desta rodada **não havia nenhuma referência a
US27 ou a esses identificadores** em `src/`, `tests/`, `database/` ou `docs/`.

### 3.1 Decisão central: versão referenciada, não coluna copiada

O emitente não é copiado para dentro de cada venda. Cada gravação do cadastro
cria uma **versão imutável** em `company_profile_versions`, e a venda guarda
o identificador da versão vigente no instante em que foi gravada.

O motivo é concreto: a logomarca sozinha passa de 300 KB em Base64. Copiá-la
por venda inflaria `sales` sem necessidade. A venda guarda um `uuid`.

### 3.2 Banco de dados

Fonte declarativa e migration criadas juntas, como exige o fluxo do projeto:

| Objeto | Declarativo | Migration |
|---|---|---|
| `company.address`, `company.phone`, `company.logo` | `code/tables/01_identity.sql` | `20261130120000_us27_company_profile.sql` |
| `company_profile_versions` (+ índice) | `code/tables/01_identity.sql` | idem |
| `sales.company_profile_version_id` + FK composta | `code/tables/06_clients_sales.sql` | idem |
| `fn_current_company_profile_version`, `fn_update_company_profile`, `fn_get_sale_company_profile` | `code/procedures/25_company_profile.sql` | idem |
| Gatilho de imutabilidade + gatilho de carimbo | `code/triggers/13_company_profile.sql` | idem |
| RLS, grants e policy | `code/policies/06_company_profile_security.sql` | idem |

`database/supabase/schemas/` foi re-espelhado (55 arquivos).

A migration é **não destrutiva**: só acrescenta colunas com `DEFAULT`, uma
tabela, funções, gatilhos e uma policy. Nenhuma linha existente é reescrita,
nenhum objeto é removido.

**A migration NÃO foi aplicada em nenhum ambiente remoto.** Comando para quem
for aplicar, a partir da raiz do repositório:

```bash
supabase migration list --workdir database
supabase db push --workdir database --dry-run
supabase db push --workdir database      # só depois de conferir o dry-run
```

### 3.3 Por que o carimbo é gatilho e não linha dentro da função de venda

Existem três caminhos de gravação de venda neste schema
(`fn_register_sale`, `fn_create_complete_sale` e
`fn_register_sale_with_discounts`). Carimbar dentro de um só deixaria os
outros dois emitindo documento sem emitente histórico. O gatilho
`BEFORE INSERT` em `sales` cobre os três e roda na **mesma transação** do
`INSERT` — por isso uma edição de cadastro concorrente fica inteiramente
antes ou inteiramente depois da venda, nunca metade em cada.

### 3.4 Defeito encontrado e corrigido durante a verificação

O primeiro desenho ordenava as versões por `created_on DESC, id DESC`. A
primeira edição de uma empresa legada grava **duas versões na mesma
transação** — a que preserva o cadastro antigo e a nova — e `now()` devolve o
mesmo instante para as duas. "A versão vigente" virava sorteio entre dois
uuids, e a venda seguinte podia nascer carimbada com o cadastro **antigo**.

Quem pegou isso foi `test_venda_nasce_carimbada_com_a_versao_vigente`, contra
PostgreSQL real. Corrigido com uma coluna `seq bigint GENERATED ALWAYS AS
IDENTITY` e ordenação por ela.

### 3.5 Migração de dados legados

Nenhum dado histórico é fabricado:

- venda anterior à migration fica com `company_profile_version_id` nulo;
- `fn_get_sale_company_profile` devolve `NULL` para ela;
- a aplicação cai no cadastro atual com `snapshot=False`, e o comprovante
  **imprime o aviso** `"Cadastro da empresa no momento da emissão não
  registrado. Os dados acima são os do cadastro atual."`;
- na **primeira** edição de uma empresa legada, `fn_update_company_profile`
  versiona o estado anterior ANTES de sobrescrever `company`. Sem isso, essa
  primeira edição apagaria para sempre o cadastro que as vendas antigas
  usaram. Coberto por
  `test_primeira_edicao_de_empresa_legada_preserva_o_cadastro_anterior`.

### 3.6 Aplicação

| Camada | Arquivo |
|---|---|
| Domínio | `domain/company_profile.py` (novo), `domain/sale_receipt.py` (`ReceiptCompany` ganhou `address`, `phone`, `logo`, `snapshot`) |
| Porta | `application/ports/company_profile_repository.py` |
| Serviço | `application/services/company_service.py` (`load_profile`, `save_profile`) |
| Comprovante | `application/services/receipt_service.py`, `receipt_renderer.py` |
| Adaptadores | `infrastructure/repositories/demo_company_repository.py`, `supabase_company_repository.py` |
| Interface | `presentation/pages/overview.py` (cartão "Dados da empresa"), `presentation/windows/main_window.py` |
| Imagem | `presentation/widgets/image_upload.py` (novo, extraído de `ProductImageCard`) |

O tratamento de imagem da US28 foi **extraído**, não duplicado:
`ProductImageCard.load_image` agora chama `normalizar_imagem`, a mesma função
que a logomarca usa. Limites, redução e conversão JPEG ficam num lugar só.

Nenhum serviço de armazenamento novo foi introduzido: a logomarca percorre o
mesmo caminho da foto de produto — JPEG normalizado em Base64, coluna de
texto.

### 3.7 Autorização

Apenas ADMIN lê ou altera, em três camadas:

1. domínio: `ensure_can_manage_companies` (reusada, não reescrita);
2. aplicação: `CompanyService.load_profile` / `save_profile`;
3. banco: `fn_update_company_profile` confere `fn_has_role(..., ADMIN)`, e a
   tabela de versões não tem `INSERT`/`UPDATE`/`DELETE` concedido a
   `authenticated` nem a `app_backend`.

O `company_id` **nunca** vem da tela: o adaptador nasce amarrado à empresa da
sessão, e `fn_has_role` confere a associação do usuário à empresa informada.
Coberto por `test_o_identificador_da_empresa_vem_do_adaptador_e_nao_da_tela`
e `test_admin_de_uma_empresa_nao_altera_outra`.

### 3.8 Orçamentos (SCRUM-284)

O pedido cita "comprovantes, orçamentos e relatórios". **Não existe fluxo de
orçamento no repositório**: não há entidade, serviço, tela, tabela ou RPC de
orçamento/proposta/cotação. Procurado em `src/`, `database/code/` e `docs/`.

Como não há requisito oficial legível (Jira não autenticado, ver §8), **não
implementei um módulo comercial novo**. O cabeçalho institucional está no
comprovante de venda e disponível por `CompanyService.load_profile` para
qualquer documento futuro. Esta é uma **lacuna de escopo declarada**, não uma
entrega silenciosamente reduzida — ela precisa da descrição oficial do cartão
antes de virar código.

### 3.9 Testes da US27

- `tests/test_us27_company_profile.py` — **34 passam**. Cobre: gravação
  válida e normalização, nome vazio, documento ausente, 4 documentos
  inválidos, 3 telefones inválidos, endereço longo, logomarca acima do teto,
  idempotência da validação, ADMIN-only para leitura e escrita (SELLER e
  STOCK), sessão ausente, isolamento de empresa, logomarca entra/troca/sai,
  logomarca no cabeçalho, **emissão com A → edição para B → reemissão com A**,
  documento novo com B, preservação dos valores comerciais, imutabilidade da
  versão, três edições encadeadas sem mistura de versões, documento legado
  com aviso, e os dois adaptadores (demo e Supabase por cliente falso).
- `tests/integration/test_company_profile.py` — **44 passam** (22 casos × 2
  modos: `schema` e `migrations`), contra PostgreSQL 16.9 real. Cobre o que
  só o banco prova: carimbo pelo gatilho, imutabilidade por `UPDATE`/`DELETE`,
  ausência de privilégio de escrita, recusa de não-ADMIN, isolamento entre
  empresas na leitura de versões, empresa legada, FK `RESTRICT` e
  normalização do documento em SQL.

---

## 4. US19 — Paginação do comprovante

### 4.1 Causa raiz

`QTextDocument.print_` paginava sozinho e, quando uma linha da tabela de itens
não cabia no que restava da folha, **partia a linha** e pintava os pedaços nas
duas páginas. O glifo cortado continua no fluxo de conteúdo do PDF, então o
extrator devolve o mesmo código de produto duas vezes — ou nenhuma, quando o
pedaço de cima fica sem o trecho que carrega o código.

Evidência direta: na página 1 do PDF antigo, a continuação da linha cortada
saía **letra por letra, uma por linha** (`P\r\nr\r\no\r\nd\r\nu\r\nt\r\no`).

### 4.2 Correção

A folha virou a unidade. `presentation/receipt_pagination.py` (novo) mede
quantos itens cabem, monta um documento **fechado por página** e pinta cada um
inteiro. Um item só pode estar em um documento, logo não há como duplicá-lo
nem perdê-lo.

- `receipt_renderer.render_receipt_page_html` recebe a **fatia** de itens;
  `render_receipt_html` continua existindo e chama a nova com tudo, então a
  visualização em tela e todos os testes antigos não mudaram.
- Cada folha com itens repete o cabeçalho da tabela.
- A folha de continuação traz emitente e identificador da venda, para que
  papel solto não fique anônimo.
- Totais, pagamento, reversão e aviso fiscal só na última folha.
- Numeração `n / total` no rodapé, substituindo a que o `print_` desenhava.
- Margem de 2 cm agora é do **dispositivo**, explícita, igual à que o `print_`
  aplicava por conta própria.
- `_imprimir` passou pelo mesmo caminho: papel e PDF saem da mesma paginação,
  e a resolução de layout de 96 DPI vale para os dois (a 1200 DPI do modo de
  alta resolução os espaçamentos em pixel encolhem até sumir — foi a correção
  de 03/11).

### 4.3 Verificação

- Varredura de 615 comprovantes: **zero perda, zero duplicação** depois da
  correção; antes dela, falhas em todas as 5 fontes testadas.
- 9 testes de regressão novos em `tests/test_us19_comprovante_ui.py`,
  cobrindo 1, 2, 8, 35 e 60 itens com descrição longa, repetição do cabeçalho,
  identificação da continuação, resumo só na última folha, numeração, venda
  cancelada, vários pagamentos com desconto e troco, e emitente ausente.
- **Esses 9 testes falham contra o código de `HEAD`** (8 falhas, incluindo a
  perda de `ITEM-003` e a página com texto desmontado) e passam com a
  correção. A asserção antiga não foi enfraquecida nem removida.
- Arquivo inteiro: **36 passam**.
- PDF de 40 itens gerado pela interface: 8 páginas, 40 códigos, 0 duplicados
  (`docs/ui/2026-11-30-us27-us19/comprovante-longo.pdf`).

---

## 5. Validação de US18, US28, US29 e US30

Nenhuma dessas foi reimplementada. Executadas como estão:

| História | Arquivos exercitados | Resultado |
|---|---|---|
| US18 — pagamentos da venda | `test_us18_payments_ui.py`, `unit/test_sale_payments.py`, `test_sales_checkout_regression.py` | passam |
| US28 — foto do produto | `test_us28_product_images.py`, `integration/test_product_images.py` | passam |
| US29 — fornecedor principal | `test_fornecedores_us08.py`, `test_product_details.py`, `test_fornecedores_database_contract.py` | passam |
| US30 — devolução ao fornecedor | `test_us30_supplier_returns_ui.py`, `integration/test_supplier_returns.py`, `unit/test_supplier_return_service.py` | passam |

Nenhum problema confirmado; nenhuma correção aplicada a essas histórias.

A única mudança que toca a US28 é a **extração** do tratamento de imagem para
`image_upload.py`, feita para que a logomarca da US27 reusasse o mesmo código
em vez de duplicá-lo. O comportamento é idêntico e
`test_us28_product_images.py` continua passando.

---

## 6. Regressão das sprints anteriores

| História | Onde vive | Cobertura executada |
|---|---|---|
| US01 cadastro/edição de produto | `product_service.py`, `product_form.py` | `test_us01_*.py` |
| US02 produto ativo | `validators/product.py` | `test_us02_validacao_produto_ativo.py` |
| US03/US04 busca, filtro e alerta | `pages/estoque.py`, `views/02_stock_alerts.sql` | `test_estoque_busca_filtro.py`, `test_estoque_alerta_baixo.py` |
| US05 sessão | `domain/entities/session.py` | `test_us05_sessao.py` |
| US07 clientes | `supabase_client_repository.py` | `test_clientes_us07.py` |
| US08/US29 fornecedores | `pages/suppliers.py` | `test_fornecedores_us08.py` |
| US09 histórico de preços | `procedures/12_price_history.sql` | `test_h09_historico_de_precos.py` |
| US10/US12 venda multi-item e baixa | `procedures/07_clients_sales.sql`, `triggers/06` | `test_us10_*`, `test_us12_*` |
| US11 ajuste manual | `procedures/04a_movements.sql` | `test_h11_ajuste_manual.py` |
| US14 perfis e permissões | `domain/permissions.py` | `test_h14_*.py`, `unit/test_permission_matrix.py` |
| US15 cancelamento | `fn_cancel_sale` | `integration/test_us15_cancellation_integration.py` |
| US16 indicadores | `domain/sales_indicators.py` | `test_us16_*.py` |
| US17 histórico de vendas | `fn_list_sales` | `test_us17_*.py`, `integration/test_sales_history.py` |
| US19 comprovante | ver §4 | `test_us19_comprovante_ui.py` |
| US20 devolução ao cliente | `fn_return_sale`, `08_return_partial.sql` | `test_us20_*.py` |
| US21 recebimento de compras | `purchase_service.py`, `pages/compras.py` | `test_purchases_ui.py`, `integration/test_purchase_receiving.py` |
| US22 descontos | `domain/sale_discount.py` | `test_us22_sales_discounts.py` |
| US23 caixa | `cash_register_service.py` | `test_register_cash_flow.py`, `integration/test_cash_register_ui_flow.py` |
| US24 auditoria imutável | `triggers/10_audit_log_immutable.sql` | `test_us24_audit_events.py` |
| US25 filtro de auditoria | `procedures/21_audit_events.sql` | `integration/test_us25_audit_query.py` |
| US26 exportação | `csv_exporter.py`, `pages/reports.py` | `test_reports_ui.py` |
| US27 cadastro da empresa | ver §3 | `test_us27_company_profile.py` |
| US31 sugestão de reposição | `domain/replenishment.py` | `test_dashboard_replenishment.py` |

Observação de nomenclatura: o repositório usa `H09`, `H11`, `H13`, `H14` para
algumas histórias e `US##` para outras. A tabela acima casa pelo
comportamento, não pelo prefixo do arquivo.

---

## 7. Execução dos testes

Baseline medido **antes** de qualquer alteração:

```
QT_QPA_PLATFORM=offscreen STOCKFLOW_BACKEND=demo uv run --with pytest \
  python -m pytest tests/ --ignore=tests/integration -q
→ 1964 passed, 1 skipped, 2 subtests passed em 532,70 s
```

Integração contra PostgreSQL 16.9 local (dois modos, `schema` e `migrations`):

```
STOCKFLOW_TEST_DSN='host=127.0.0.1 port=55441 dbname=postgres user=postgres' \
  uv run --with pytest --with 'psycopg[binary]' python -m pytest tests/integration -q
→ antes da US27: 427 passed
→ depois da US27: 471 passed
```

Resultado final da suíte geral, com tudo aplicado — **2010 passed, 1 skipped,
0 failed**, sobre os 2011 testes coletados. O `skip` é o de ADMIN, intencional
e anterior a esta rodada.

A execução foi feita **um arquivo por processo** (118 arquivos), e não em
processo único, pelo motivo de §7.2. Os números de cada arquivo estão em
`scratchpad/final-arquivos.log`; a soma não dupla contagem porque cada arquivo
aparece uma vez só.

### 7.1 Regressão que EU introduzi e corrigi

`build_sale_repository` ganhou o parâmetro `companies` (US27). Dois dublês em
`tests/test_janela_sobrevive_a_fonte_indisponivel.py` ainda tinham a aridade
antiga (`lambda session, products: fonte`) e passaram a estourar
`TypeError` na construção da janela — **5 testes vermelhos**.

Corrigido alinhando os dublês à assinatura real
(`lambda session, products, companies=None: fonte`), não afrouxando a chamada:
dublê com aridade velha esconderia justamente o que esses testes cobram, que é
a janela abrir com a fonte de vendas fora do ar. Arquivo agora: **6 passam**.

Foi a execução por arquivo que pegou isso — o processo único travava antes de
chegar lá.

### 7.2 O que NÃO foi possível executar


- **`scripts/verify_postgres.py` não termina**, nem com minhas alterações nem
  sem elas. Ele falha em `Qt checkout returned no error: Inicie o caixa antes
  de registrar a venda.` O script não abre o caixa que a US23 tornou
  obrigatório. **Confirmado como pré-existente**: a mesma falha acontece numa
  exportação limpa de `HEAD` (`git archive HEAD`), sem nenhuma alteração
  minha. É um defeito do script de verificação, não do schema — a suíte
  `tests/integration` cobre o mesmo terreno e passa inteira.
- **Supabase remoto**: nenhum acesso, nenhuma escrita, nenhuma migration
  aplicada. A migration da US27 está pronta e não aplicada.
- **Impressora física**: não exercitada. O caminho de impressão passa pela
  mesma paginação do PDF, que foi verificada.
- **Jira**: ver §8.

---

## 8. Jira — reconciliação bloqueada

**O conector Atlassian não está autenticado nesta sessão.** A chamada de
autenticação devolve: *"Ask the user to run /mcp and select 'claude.ai
Atlassian' to authenticate."*

Consequência honesta: **não li nenhum cartão, nenhuma descrição e nenhum
critério de aceite oficial**. Os identificadores citados neste documento são
os que vieram no próprio pedido. Não consigo:

- confirmar o estado atual dos cartões;
- identificar duplicatas no backlog comparando descrições;
- confirmar que a US27 implementada cobre o texto oficial do cartão —
  especialmente o item de **orçamentos** (§3.8).

### 8.1 Transições propostas, para aprovação

Nenhuma transição foi aplicada. A proposta abaixo depende de autenticação e
de conferência do texto oficial de cada cartão.

| Cartão | Transição proposta | Evidência |
|---|---|---|
| SCRUM-274, SCRUM-279 (US18) | Done | `test_us18_payments_ui.py`, `unit/test_sale_payments.py`, `test_sales_checkout_regression.py` passam |
| SCRUM-277, SCRUM-288…290 (US28) | Done | `test_us28_product_images.py`, `integration/test_product_images.py` passam |
| SCRUM-278 (US29) | Done | tarefas SCRUM-291…294 já em Done; `test_fornecedores_us08.py`, `test_product_details.py` passam |
| SCRUM-276, SCRUM-298 (US30) | Done | `test_us30_supplier_returns_ui.py`, `integration/test_supplier_returns.py`, `unit/test_supplier_return_service.py` passam |
| SCRUM-285 (modelo) | Done | `domain/company_profile.py`, `company_profile_versions`, migration `20261130120000` |
| SCRUM-286 (interface e validações) | Done | cartão em Configurações, 34 testes de unidade, 44 de integração |
| SCRUM-287 (preservação histórica) | Done | §3.3–3.5; capturas de §9.1 |
| SCRUM-284 (comprovantes, orçamentos, relatórios) | **Manter aberto** | comprovante feito; **orçamento não existe no produto** (§3.8) |
| SCRUM-275 (US27 pai) | **Manter aberto** até SCRUM-284 fechar | — |

---

## 9. Validação de interface

Script: `docs/ui/2026-11-30-us27-us19/capture.py`, offscreen, estilo Fusion,
dados de demonstração. A logomarca é uma figura geométrica gerada pelo próprio
script — usar a marca de uma empresa real numa captura de demonstração seria
atribuir o documento a ela.

| Arquivo | O que mostra |
|---|---|
| `configuracoes-1024.png`, `configuracoes-1440.png` | cartão "Dados da empresa" em Configurações, nos dois tamanhos |
| `configuracoes-salvo-1024.png`, `configuracoes-salvo-1440.png` | depois de salvar, com logomarca |
| `comprovante-antes.png` / `.pdf` | comprovante com o cadastro A |
| `comprovante-reemissao.png` / `.pdf` | **mesmo** comprovante reemitido depois da troca para B — continua com A |
| `comprovante-cadastro-novo.png` / `.pdf` | venda nova depois da troca — sai com B, logomarca, endereço e telefone |
| `comprovante-longo.png` / `.pdf` | 40 itens, 8 páginas, sem perda nem duplicação |

### 9.1 Conferência do caminho completo pela janela real

`MainWindow` em modo demonstração, conta ADMIN:

```
perfil carregado: StockFlow Comércio LTDA (demonstração) | 11222333000181
A -> StockFlow Comércio LTDA (demonstração) 11222333000181 snapshot: True
[edição do cadastro pelo botão da tela]
reemissao -> StockFlow Comércio LTDA (demonstração) snapshot: True
valores preservados: True True
venda nova -> Nova Razao Social LTDA / Rua Nova, 42  snapshot: True
seller ve o cartao: False
```

Inspeção nativa pelo usuário (fora do offscreen) continua pendente.

---

## 10. Pendências e riscos declarados

1. **Jira não autenticado** — reconciliação e conferência dos critérios
   oficiais não foram feitas (§8).
2. **Orçamentos (SCRUM-284)** — fluxo inexistente no produto; não implementado
   sem requisito oficial legível (§3.8).
3. **Migration da US27 não aplicada** em nenhum ambiente remoto, por decisão
   deliberada. O comando está em §3.2.
4. **`scripts/verify_postgres.py` quebrado desde a US23**, de forma
   pré-existente (§7.1). Vale uma correção própria: o script deve abrir o
   caixa antes do checkout.
5. **Linha de item mais alta que uma folha inteira** — o paginador coloca o
   item sozinho na página começando no topo, em vez de travar. Nome muito
   longo é cortado no fim do papel, mas código, quantidade e valores ficam no
   alto da linha e sobrevivem. Nenhum limite de tamanho de nome existe hoje
   no banco (`products.name` é `text` sem `CHECK` de comprimento); seria o
   lugar certo para fechar essa borda.
6. **Nenhum commit, branch, push ou PR** foi criado. A árvore de trabalho está
   com as alterações para revisão.
