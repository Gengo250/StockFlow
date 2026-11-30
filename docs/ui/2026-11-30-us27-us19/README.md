# US27 e US19 — evidência visual em 30/11/2026

Gerado por `capture.py` (offscreen, estilo Fusion, backend de demonstração).
A logomarca é uma figura geométrica criada pelo próprio script: usar a marca
de uma empresa real numa captura de demonstração atribuiria o documento a ela.

## US27 — cadastro da empresa

| Arquivo | O que mostra |
|---|---|
| `configuracoes-1024.png`, `configuracoes-1440.png` | cartão **Dados da empresa** em Configurações, nos dois tamanhos |
| `configuracoes-salvo-1024.png`, `configuracoes-salvo-1440.png` | depois de salvar, com a logomarca aplicada |
| `comprovante-antes.png` / `.pdf` | comprovante emitido com o cadastro **A** |
| `comprovante-reemissao.png` / `.pdf` | o **mesmo** comprovante reemitido depois de trocar o cadastro para **B** — continua com **A**, e com os mesmos valores comerciais |
| `comprovante-cadastro-novo.png` / `.pdf` | venda registrada **depois** da troca — sai com **B**, logomarca, endereço e telefone |

O par `comprovante-antes` / `comprovante-reemissao` é a prova da SCRUM-287:
editar o cadastro não reescreve documento já emitido.

## US19 — paginação

| Arquivo | O que mostra |
|---|---|
| `comprovante-longo.png` / `.pdf` | 40 itens com descrição longa |

Conferido no PDF final: **8 páginas, 40 códigos distintos, 0 duplicados e 0
perdidos**. Cada folha com itens repete o cabeçalho da tabela; as folhas
seguintes à primeira identificam a venda; totais, pagamento e aviso fiscal só
na última; numeração `n / total` no rodapé de todas.

## Reproduzir

```bash
QT_QPA_PLATFORM=offscreen uv run python docs/ui/2026-11-30-us27-us19/capture.py
```

## Limite

Inspeção nativa (fora do offscreen) pelo usuário continua pendente. Impressora
física não foi exercitada; o caminho de impressão usa a mesma paginação do PDF.
