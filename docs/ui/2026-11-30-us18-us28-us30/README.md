# US18, US28 e US30 — interface em 30/11/2026

Implementação local na branch `feat/us18-us28-us30-interface`, base `5db19af`.

## Fluxos entregues

- **Vendas:** pagamentos simples/divididos mantidos; ações Editar/Remover por pagamento; checkout distribuído em duas colunas com total/restante/troco. O formulário tem rolagem vertical e as ações finais ficam fora dela.
- **Foto principal:** campo opcional existente reaproveitado, com PNG/JPEG/WebP até 10 MB e 40 MP, normalização JPEG até 512×512/350000 caracteres; arquivo indisponível produz mensagem e preserva a foto anterior. Somente quem pode editar produto tem controles de imagem habilitados. Adicionar/substituir/remover usa a transação existente de salvar produto, sem serviço de armazenamento novo.
- **Consulta:** foto nos detalhes, miniatura nos cards e ao lado do nome na tabela de estoque. Ausência/dado inválido não impede a consulta. Atualizações de imagem invalidam o card do catálogo.
- **Compras → Devolver ao fornecedor:** fornecedor obrigatório, compra recebida opcional, produtos da compra quando vinculada, quantidade e motivo por item, confirmação antes da saída. Produtos/fornecedores inativos continuam disponíveis para corrigir recebimentos históricos. ADMIN/STOCK usam o serviço US30 existente; SELLER não pode operar.
- **Reenvio:** resultado incerto mantém o mesmo DTO/chave, inclusive após fechar/reabrir o diálogo; impede editar um pedido possivelmente já confirmado. Recusa definitiva libera correção. Reabrir um formulário sem pedido pendente recarrega fornecedores/compras. Respostas de sessão anterior são descartadas.
- **Regressões anteriores:** detalhes de movimentação agora abrem e retornam; autor chega ao filtro e seu estado ativo; máximo zero distinto de ausência (sentinela visual -1, nunca enviado como limite).

## Revisão

Revisão independente identificou dois problemas na primeira versão da US30: formulário bloqueado após recusa definitiva e opções desatualizadas ao reabrir. Ambos reproduzidos em testes que falharam antes das correções e passaram depois. Teste adicional simula commit com resposta perdida e verifica baixa única no reenvio. Foi também verificada a entrega tardia das opções após troca de sessão.

## Validação

- PostgreSQL 18.6 temporário local, schema e migrations: **427 passed em 43,07 s**. Inclui persistência de imagem, bloqueio de SELLER, isolamento de empresa, compras, estoque, devoluções e auditoria. Cluster encerrado depois da execução; nenhum acesso Supabase.
- Seleção final de US18/US28/US30, permissões/cadastro e sete reproduções antigas: **56 passed em 86,90 s**. US30 final ampliada: **6 passed**, incluindo resposta perdida após commit e resposta tardia de outra sessão. Suíte geral consolidada abaixo quando concluída.
- `capture.py` gera 12 capturas offscreen/Fusion em 1024×768 e 1440×900. Imagem de exemplo geométrica e dados demo fictícios. Capturas de catálogo, detalhes, estoque, pagamentos e devolução inspecionadas; inspeção nativa pelo usuário pendente.
- `git diff --check` sem erros; **329 arquivos Python** com sintaxe válida.

## Falha anterior à implementação

`tests/test_us19_comprovante_ui.py::test_pdf_paginates_long_items_without_losing_or_duplicating_codes` falha com `ITEM-027` aparecendo duas vezes no texto extraído do PDF. Reproduzida isoladamente no checkout modificado **e no arquivo do commit original `5db19af` extraído em /tmp**, com o mesmo ambiente. Comprovante não foi alterado nesta entrega; isso impede afirmar que a suíte geral esteja totalmente verde.

## Executar

```bash
STOCKFLOW_BACKEND=demo uv run stockflow
QT_QPA_PLATFORM=offscreen STOCKFLOW_BACKEND=demo uv run python -m pytest tests/test_us18_payments_ui.py tests/test_us28_product_images.py tests/test_us30_supplier_returns_ui.py docs/auditoria/2026-10-19/test_pending_remote_merge.py -q
QT_QPA_PLATFORM=offscreen STOCKFLOW_BACKEND=demo uv run python docs/ui/2026-11-30-us18-us28-us30/capture.py
```

Para integração, `STOCKFLOW_TEST_DSN` deve apontar exclusivamente a PostgreSQL local descartável e executar `tests/integration/`. O Supabase precisa já conter as migrations existentes (incluindo US18 e US30); não houve nova migration nem aplicação remota. Build e aceite visual nativo não realizados nesta entrega.

## Resultado consolidado final

Suíte `tests/` sem integração: **1958 passed, 1 failed, 1 skipped**, mais dois subtestes aprovados. Três grupos foram concluídos normalmente; o grupo restante foi reexecutado integralmente em 30 processos por arquivo após o processo Qt original consumir cerca de 4,6 GB e ficar lento. Não somar as 258 aprovações parciais da execução interrompida. A única falha de asserção é a paginação de PDF preexistente, reproduzida no baseline. O processo de perfis/permissões exigiu encerramento após emitir o resumo de 91 passed/1 skipped; os oito testes de workers travaram sob execução concorrente, mas passaram na repetição isolada (0,11s), assim como no baseline (0,10s). Os dois códigos -15 no runner registram esses encerramentos, não testes aprovados silenciosamente. Os últimos ajustes da revisão US30 e controles de imagem foram novamente cobertos na seleção final de 56 testes.

Não houve commit, push, nova migration, escrita remota ou build. Código disponível no checkout habitual, branch `feat/us18-us28-us30-interface`.
