# Matriz de aceite — validação em modo mock

Commit: `3eaf3cf` · Data: 30/11/2026 · Ambiente: Python 3.12.13, PySide6, Qt
offscreen, backend `demo` com rede bloqueada por `sitecustomize`.

**Nenhum critério está marcado como PASS sem evidência executada nesta
rodada.** Resultados possíveis: PASS, FAIL, BLOQUEADO, NÃO IMPLEMENTADO, NÃO
APLICÁVEL, NÃO VERIFICÁVEL EM MOCK.

Legenda das evidências:

- `suite` — `logs/suite-final.log` e `junit/*.xml` (118 arquivos, um processo cada)
- `e2e` — `tooling/e2e_mock.py` (24 etapas, saldos conferidos em duas fontes)
- `matriz` — `tooling/matrizes_mock.py` (26 casos de US18/US27/US19)
- `visual` — `tooling/visual_e_falhas.py` (65 capturas em 5 resoluções)
- `ui` — `tooling/ui_mock.py` (27 verificações dirigindo widgets)
- `perf` — `performance/medidas.json`

---

## Sprint 5 — histórias em destaque

| Sprint | História | Jira | Critério de aceite | Evidência | Resultado | Observações |
|---|---|---|---|---|---|---|
| 5 | **US18** Pagamentos da venda | SCRUM-274, 279–283 | Pix único de 100,00 aceito | `matriz` | PASS | troco 0,00 |
| 5 | US18 | — | Dinheiro exato sem troco | `matriz` | PASS | troco 0,00 |
| 5 | US18 | — | Dinheiro recebendo 150,00 gera troco 50,00 | `matriz` | PASS | `Decimal('50.00')` exato |
| 5 | US18 | — | Dividido Pix 40 + Cartão 60 | `matriz` | PASS | soma confere com o total |
| 5 | US18 | — | Dividido com troco: Pix 40 + Dinheiro 60 recebendo 80 → troco 20,00 | `matriz` | PASS | `Decimal('20.00')` exato |
| 5 | US18 | — | Pagamento insuficiente recusado | `matriz` | PASS | estoque intacto após a recusa |
| 5 | US18 | — | Excesso em não-dinheiro recusado | `matriz` | PASS | mensagem específica do domínio |
| 5 | US18 | — | Pagamento zerado recusado | `matriz` | PASS | — |
| 5 | US18 | — | Pagamento negativo recusado | `matriz` | PASS | — |
| 5 | US18 | — | Desconto recalcula total e pagamento | `matriz` | PASS | bruto 200 → desconto 20 → líquido 180 |
| 5 | US18 | — | Editar, remover e cancelar edição de pagamento | `suite` (`test_us18_payments_ui.py`) | PASS | 5 testes |
| 5 | US18 | — | Pagamentos no detalhe da venda e no comprovante | `matriz`, `suite` | PASS | PDF com dois métodos e troco |
| 5 | US18 | — | Totais por forma no caixa | `suite` (`test_register_cash_flow.py`) | PASS | — |
| 5 | **US19** Comprovante e PDF | SCRUM-224 | 1, 2, 10, 35, 40 e 60 itens sem perda nem duplicação | `matriz` | PASS | 1→1, 2→1, 10→2, 35→5, 40→5, 60→7 páginas |
| 5 | US19 | — | Descrições longas paginam sem duplicar | `matriz` | PASS | 40 itens em 21 páginas |
| 5 | US19 | — | Valores altos com centavos legíveis | `matriz` | PASS | R$ 999.999,99 |
| 5 | US19 | — | Vários pagamentos, troco e desconto no documento | `matriz` | PASS | — |
| 5 | US19 | — | Venda cancelada e devolvida marcadas sem validade | `matriz` | PASS | títulos distintos |
| 5 | US19 | — | Numeração e cabeçalho de tabela repetidos | `matriz` | PASS | conferido folha a folha |
| 5 | US19 | — | Cadastro institucional ausente não quebra o documento | `matriz` | PASS | sai sem cabeçalho de emitente |
| 5 | US19 | — | Logomarca no documento | `matriz` | PASS | — |
| 5 | US19 | — | Impressão física | — | NÃO VERIFICÁVEL EM MOCK | mesma paginação do PDF; impressora não exercida |
| 5 | **US27** Cadastro da empresa | SCRUM-275, 285 | Nome, CPF/CNPJ, endereço, telefone e logomarca persistem | `ui`, `e2e` | PASS | — |
| 5 | US27 | SCRUM-286 | Campos obrigatórios vazios recusados | `ui`, `suite` | PASS | mensagem na própria tela |
| 5 | US27 | SCRUM-286 | Documento inválido recusado | `ui`, `suite` | PASS | 4 documentos inválidos cobertos |
| 5 | US27 | SCRUM-286 | Telefone e endereço validados | `suite` | PASS | — |
| 5 | US27 | SCRUM-286 | Logomarca entra, troca e sai | `suite`, `ui` | PASS | — |
| 5 | US27 | SCRUM-286 | Somente ADMIN altera | `ui`, `suite` | PASS | SELLER e STOCK recusados; cartão oculto |
| 5 | US27 | SCRUM-286 | Salvar, cancelar, estado de carregamento e erro | `ui` | PASS | cancelar restaura o carregado |
| 5 | US27 | SCRUM-287 | Comprovante A preserva o perfil A após a troca | `e2e`, `matriz` | PASS | — |
| 5 | US27 | SCRUM-287 | Venda nova sai com o perfil B | `e2e`, `matriz` | PASS | — |
| 5 | US27 | SCRUM-287 | Reemissão preserva valores comerciais | `e2e` | PASS | itens, total e pagamentos idênticos |
| 5 | US27 | SCRUM-287 | **Fronteira do histórico** | `matriz` | PASS | **a gravação da venda**, não a primeira emissão — ver §Observações |
| 5 | US27 | SCRUM-287 | Trocar o cadastro não mexe em estoque nem em valores | `matriz` | PASS | — |
| 5 | US27 | SCRUM-284 | Integração com comprovantes | `matriz` | PASS | — |
| 5 | US27 | SCRUM-284 | Integração com relatórios | `ui` | PASS | relatórios abrem e exportam |
| 5 | US27 | SCRUM-284 | **Integração com orçamentos** | — | **NÃO IMPLEMENTADO** | não existe fluxo de orçamento no produto |
| 5 | **US28** Imagens de produto | SCRUM-277, 288–290 | Produto sem imagem | `e2e`, `suite` | PASS | — |
| 5 | US28 | — | PNG, JPEG e WebP aceitos | `suite` (`test_us28_product_images.py`) | PASS | filtro de arquivo cobre os três |
| 5 | US28 | — | Prévia e normalização | `ui`, `suite` | PASS | JPEG 512×512, Base64 ≤ 350 000 |
| 5 | US28 | — | Substituir e remover | `ui` | PASS | pelo botão |
| 5 | US28 | — | Arquivo ausente ou ilegível preserva a anterior | `visual` (injeção) | PASS | — |
| 5 | US28 | — | Imagem grande demais recusada | `suite` | PASS | 10 MB / 40 MP / 350 000 caracteres |
| 5 | US28 | — | Exibição em catálogo, detalhes, formulário e estoque | `suite`, `ui` | PASS | — |
| 5 | US28 | — | Permissão de edição de imagem | `suite` | PASS | — |
| 5 | US28 | — | Persistência além da sessão | — | NÃO APLICÁVEL | repositório demo é em memória por desenho |
| 5 | **US29** Fornecedor principal | SCRUM-278, 291–294 | Associação opcional | `e2e` | PASS | campo presente e vazio por padrão |
| 5 | US29 | — | Só fornecedor ativo em nova associação | `suite` (`test_fornecedores_us08.py`) | PASS | — |
| 5 | US29 | — | Exibição no detalhe do produto | `suite` (`test_product_details.py`) | PASS | — |
| 5 | US29 | — | Trocar e remover a associação | `suite` | PASS | — |
| 5 | US29 | — | Vínculo histórico após desativar o fornecedor | `suite` | PASS | — |
| 5 | US29 | — | Autorização | `suite` | PASS | — |
| 5 | **US30** Devolução ao fornecedor | SCRUM-276, 295–299 | Fornecedor obrigatório, compra opcional | `ui`, `suite` | PASS | — |
| 5 | US30 | — | Múltiplos itens, quantidade e motivo | `suite` (`test_us30_supplier_returns_ui.py`) | PASS | — |
| 5 | US30 | — | Baixa de estoque e histórico de movimentação | `e2e` | PASS | 85 → 75 conferido em duas fontes |
| 5 | US30 | — | Autorização | `suite` | PASS | SELLER não opera |
| 5 | US30 | — | Reenvio não baixa o estoque duas vezes | `visual` (injeção) | PASS | 18 → 17 e inalterado no reenvio |
| 5 | US30 | — | Recusa definitiva libera correção | `suite` | PASS | — |
| 5 | US30 | — | Resposta tardia de sessão anterior descartada | `suite` | PASS | — |

---

## Sprints 0 a 4 — regressão

| Sprint | História | Critério verificado | Evidência | Resultado |
|---|---|---|---|---|
| 0–1 | US01 Cadastro e edição de produto | Ciclo completo e permissão | `suite`, `ui`, `e2e` | PASS |
| 1 | US02 Produto ativo | Inativo não é vendido | `suite` | PASS |
| 1 | US03/US04 Busca, filtro e alerta | Busca reduz e restaura; alertas por faixa | `suite`, `ui` | PASS |
| 1 | US05 Sessão | Início, limpeza e troca de papel | `suite` | PASS |
| 2 | US06 Lembrar e-mail | Preferência de dispositivo | `suite` (`test_login.py`) | PASS |
| 2 | US07 Clientes | Cadastro, busca, documento e desativação | `suite`, `e2e` | PASS |
| 2 | US08/US29 Fornecedores | Cadastro, busca e status | `suite`, `e2e` | PASS |
| 2 | US09 Histórico de preços | Registro cronológico e filtros | `suite` | PASS |
| 3 | US10/US12 Venda multi-item | Carrinho, total e baixa de estoque | `e2e`, `ui` | PASS |
| 3 | US11 Ajuste manual | Saldo contado, motivo e autor | `suite`, `e2e` | PASS |
| 3 | US13 Imutabilidade de movimentação | Confirmada não se reescreve | `suite` | PASS |
| 3 | US14 Perfis e permissões | Matriz papel × área | `suite` (`test_h14_*`), `ui` | PASS |
| 4 | US15 Cancelamento | Saldo restituído por entrada compensatória | `suite` | PASS |
| 4 | US16 Indicadores | Faturamento, ticket e ranking | `suite`, `ui` | PASS |
| 4 | US17 Histórico de vendas | Paginação, filtros e detalhe | `suite`, `ui` | PASS |
| 4 | US20 Devolução de cliente | Parcial, por item, com preço original | `e2e` | PASS |
| 4 | US21 Recebimento de compras | Rascunho não mexe no saldo; recebimento sim | `e2e`, `ui` | PASS |
| 4 | US22 Descontos | Percentual, fixo e limite por papel | `suite`, `matriz` | PASS |
| 4 | US23 Caixa | Abertura, venda vinculada e fechamento | `e2e`, `ui` | PASS |
| 4 | US24 Auditoria imutável | Registro não editável | `suite` | PASS |
| 4 | US25 Filtro de auditoria | Consulta por autor, tipo e período | `suite` | PASS |
| 4 | US26 Exportação | CSV com acentuação e conteúdo conferido | `e2e`, `ui` | PASS |
| 4 | US31 Sugestões de reposição | Lista por criticidade | `suite`, `ui`, `perf` | PASS — defeito de desempenho corrigido nesta rodada |

---

## Critérios fora do software

| Item | Resultado | Motivo |
|---|---|---|
| Aplicação de migrations no Supabase | NÃO VERIFICÁVEL EM MOCK | proibido por esta sessão e pela regra do projeto |
| Comportamento transacional do PostgreSQL | NÃO VERIFICÁVEL EM MOCK | a injeção de falhas valida aplicação e mocks, não o banco |
| RLS e papéis do banco | NÃO VERIFICÁVEL EM MOCK | coberto por `tests/integration`, fora desta sessão |
| Impressão em impressora física | NÃO VERIFICÁVEL EM MOCK | sem dispositivo; o caminho usa a mesma paginação do PDF |
| Inspeção visual nativa | NÃO VERIFICÁVEL EM MOCK | sem sessão gráfica; tudo em Qt offscreen |
| Build e distribuição | NÃO APLICÁVEL | fora do escopo desta sessão |
