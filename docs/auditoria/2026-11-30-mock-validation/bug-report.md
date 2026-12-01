# Defeitos desta rodada — validação em modo mock

Commit base: `3eaf3cf`.

---

## DEF-01 — Reabrir o Dashboard congela por 36 segundos com catálogo grande

**História:** US31 (sugestões de reposição) · **Severidade:** alta ·
**Situação: CORRIGIDO nesta rodada**

### Reprodução

1. Abrir o aplicativo em modo mock como ADMIN.
2. Levar o catálogo a 1000 produtos (`docs/auditoria/2026-11-30-mock-validation/tooling/desempenho_mock.py`).
3. Abrir o Dashboard.
4. Sair para outra tela.
5. **Voltar ao Dashboard.**

### Comportamento observado

A janela congela. Medido na janela real, com 572 sugestões de reposição:

| Abertura | Antes da correção |
|---|---|
| 1ª (tabela ainda vazia ao aparecer) | 0,028 s |
| 2ª | **36,42 s** |
| 3ª | **36,61 s** |

Isso também explicava a navegação pelas 10 telas principais custar **30,15 s**
por volta: o Dashboard estava no caminho.

### Comportamento esperado

Reabrir qualquer tela deve custar o mesmo que abri-la pela primeira vez.

### Causa raiz

O cabeçalho da tabela de reposição usa `QHeaderView.ResizeToContents`. Com
esse modo ligado, o Qt refaz a medição das colunas **sobre todas as linhas a
cada `setItem`** — custo quadrático.

Confirmado por `cProfile` na janela real, não por suposição:

```
54458 function calls in 36.843 seconds
   4004   36.749    0.009   36.749    0.009 {method 'setItem' of 'PySide6.QtWidgets.QTableWidget' objects}
```

36,749 s dos 36,843 s dentro de `setItem`, em 4004 chamadas de 9 ms.

A primeira abertura escapava porque a tabela ainda estava vazia quando a
página aparecia; o preenchimento acontecia antes de o layout exigir medição.

### Por que a página isolada não reproduz

Uma `DashboardPage` construída fora da janela — mesmo com `show()` — renderiza
1000 linhas em 0,19 s. O custo só aparece dentro da cadeia de layout da
`MainWindow`, quando o cabeçalho precisa medir de verdade. **O teste de
regressão por isso exercita a janela real**, e não a página isolada; a
primeira versão dele passava em verde sobre o código defeituoso.

### Correção

`src/stockflow/presentation/pages/dashboard.py` — `_render_suggestions`
desliga a medição por conteúdo durante o preenchimento e a restaura ao final,
em `finally`. A medição não é abandonada, apenas adiada e feita uma vez.

### Verificação

| Medida | Antes | Depois |
|---|---|---|
| Reabrir o Dashboard (1000 produtos) | 36,61 s | **0,065 s** |
| Navegar pelas 10 telas principais | 30,15 s | **0,25 s** |

Teste de regressão: `tests/test_dashboard_reposicao_em_catalogo_grande.py`

- `test_reabrir_o_dashboard_com_catalogo_grande_nao_congela` — **falhou antes**
  (`36.6s < 5.0s` → AssertionError) e passa depois;
- `test_todas_as_linhas_chegam_a_tabela_com_o_conteudo_certo` — impede ganhar
  tempo deixando de desenhar linha;
- `test_colunas_continuam_dimensionadas_depois_do_preenchimento` — impede
  ganhar tempo abandonando a medição.

Regressão relacionada reexecutada: `tests/test_dashboard_replenishment.py`.

---

## OBS-01 — Quatro testes dependem de uma preferência do dispositivo

**História:** US06/US31 · **Severidade:** média · **Situação: EM ABERTO**

`SettingsPage.save()` grava `start_page` em `QSettings`
(`~/.config/StockFlow/StockFlow.conf`), e a `MainWindow` abre a página
indicada ali. Com `start_page=estoque` em vez de `dashboard`, quatro testes de
`tests/test_consulta_de_alerta.py` falham: `_list_state` fica em `loading` e
`MainWindow.last_load_error` nem chega a existir.

Um usuário que simplesmente escolha "Estoque" como tela inicial dentro do
aplicativo derruba esses quatro testes. Não é defeito do produto — é
acoplamento do teste ao ambiente.

**Correção sugerida:** injetar um `QSettings` próprio nos testes. O construtor
`SettingsPage(session, settings=...)` já aceita isso.

**Não corrigido nesta rodada** por estar fora do escopo pedido e por exigir
decisão sobre quais testes passam a construir a janela com preferências
isoladas.

---

## OBS-02 — Controles além da borda em resoluções menores

**Severidade:** baixa · **Situação: EM ABERTO**

Medido por geometria em cinco resoluções (`tooling/visual_e_falhas.py`):

| Resolução | Tela | Controles além da borda |
|---|---|---|
| 1024×768 | Movimentações | "Registrar e confirmar" (+54px), "Limpar filtros" (+58px) |
| 1024×768 | Relatórios | "Todos os vendedores" (+131px) |
| 1024×768 | Estoque | 2 botões de linha da tabela (+241px, +266px) |
| 1280×720 | Movimentações | botões de linha (+193px, +224px) |
| 1366×768 | Movimentações | botões de linha (+107px, +138px) |
| 1440×900 | Movimentações | botões de linha (+33px, +64px) |
| 1920×1080 | — | nenhum |

Os controles de formulário ficam dentro de um `QScrollArea` com rolagem
horizontal `AsNeeded`, então **continuam alcançáveis** — exigem rolar. Os
botões dentro de tabelas roláveis são comportamento normal.

**Não corrigido nesta rodada:** é ajuste de layout, não defeito funcional, e
corrigir exigiria redesenhar telas que funcionam — o que o roteiro desta
sessão pede explicitamente para não fazer sem necessidade.

---

## OBS-03 — Coluna "Usuário / Login" corta nomes em 1024×768

**Severidade:** baixa · **Situação: EM ABERTO**

Em 1024×768 a tabela de Usuários exibe "Ana", "Car", "Juli", "Rob" com o
e-mail clipado. Em 1440×900 e acima fica correto. Mesma natureza do OBS-02.

---

## OBS-04 — Widgets acumulam ao navegar repetidamente

**Severidade:** a investigar · **Situação: EM ABERTO**

Medido: 10 voltas pelas 10 telas principais levaram os widgets Qt vivos de
**3068 para 4638** (+157 por volta) e o RSS de 187,6 MB para 218,5 MB.
Abrir e fechar o comprovante 10 vezes somou mais 110 widgets.

Não se traduziu em falha funcional nesta sessão, e parte pode ser
`deleteLater()` ainda pendente. Fica registrado como sinal a investigar, não
como vazamento comprovado — afirmar vazamento exigiria medir após drenar a
fila de eventos adiados.
