# Execução — plano docs/superpowers/plans/2026-11-30-us18-us28-us30.md

Base: 5db19af. Branch própria no checkout atual (autorização para implementar; sem pedir nova confirmação para uma operação reversível). Baseline selecionada anterior: 248 passed + 2 subtests; auditoria antiga: 3 failed/4 passed. Manter evidências de RED/GREEN e resultados finais aqui.

US18: remoção por linha RED→GREEN; edição aceita/recusa/cancelamento; layout capturado.
US28: consulta/arquivo ausente RED→GREEN; round-trip demo; persistência e permissões PostgreSQL; controles de foto por permissão RED→GREEN.
US30: diálogo/integração RED→GREEN; revisão apontou recusa definitiva e opções antigas, ambos RED→GREEN; reenvio após commit confirmado com baixa única; callback antigo descartado.
Regressões: 3 falhas antigas corrigidas e reproduções verdes. Máximo -1 é exclusivamente sentinela visual; atualizado teste que esperava zero para ausência.
Ruling: comprovante com código duplicado também falha no baseline 5db19af — registrar como problema preexistente, sem ampliar esta entrega para reescrever paginação de PDF.
Integração final: 427 passed; cluster local encerrado. Validação geral ainda em execução.

Validação geral concluída: 1958 passed, 1 failed, 1 skipped, dois subtestes aprovados. Seleção final 56 passed; integração 427 passed. Ressalva única: falha de PDF confirmada no baseline.
