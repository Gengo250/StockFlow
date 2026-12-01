# Validação em modo mock — 30/11/2026

Commit base `3eaf3cf`. Tudo executado com backend `demo` e **rede bloqueada
por construção** (`tooling/sitecustomize.py`): nenhum acesso a Supabase ou
PostgreSQL.

Reutiliza `docs/auditoria/<data>/`, que é a convenção já estabelecida no
repositório, em vez de criar `runs/results/`.

| Arquivo | Conteúdo |
|---|---|
| `final-report.md` | relatório completo |
| `acceptance-matrix.md` | matriz das 31 histórias |
| `bug-report.md` | DEF-01 corrigido e quatro observações em aberto |
| `logs/` | saída da suíte por arquivo e do entrypoint |
| `junit/` | JUnit XML por arquivo — **gerado, não versionado** (121 arquivos por rodada); números consolidados em `final-report.md` |
| `pdf/` | comprovantes gerados como evidência |
| `csv/` | exportação conferida |
| `screenshots/after/` | capturas em 1024×768 e 1440×900 — as duas resoluções que revelaram corte. A rodada cobriu 5 (1024, 1280, 1366, 1440, 1920); as demais saem sem achado e ficam fora do histórico |
| `performance/` | medidas e curva de catálogo |
| `tooling/` | roteiros reexecutáveis |

## Reexecutar

```bash
A=docs/auditoria/2026-11-30-mock-validation
export PYTHONPATH="$PWD/$A/tooling"     # trava de rede

QT_QPA_PLATFORM=offscreen uv run python $A/tooling/e2e_mock.py          # 24/24
QT_QPA_PLATFORM=offscreen uv run python $A/tooling/matrizes_mock.py     # 26/26
QT_QPA_PLATFORM=offscreen uv run python $A/tooling/visual_e_falhas.py   # 8/8
QT_QPA_PLATFORM=offscreen uv run python $A/tooling/desempenho_mock.py
```

A suíte roda um arquivo por processo; em processo único o Qt já travou acima
de 11 GB em sessões anteriores.
