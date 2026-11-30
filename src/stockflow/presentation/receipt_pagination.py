"""Paginação do comprovante para papel e PDF (US19/SCRUM-224).

`QTextDocument.print_` resolve a paginação sozinho, e é justamente aí que
ele erra: quando uma linha da tabela de itens não cabe no que restou da
folha, ele a PARTE e pinta os pedaços nas duas páginas. O glifo cortado
continua no fluxo de conteúdo do PDF, então o extrator devolve o mesmo
código de produto duas vezes — ou nenhuma, quando o pedaço de cima fica sem
o trecho que carrega o código. Era essa a falha de `ITEM-027` aparecendo
duplicado.

Aqui a folha vira a unidade: mede-se quantos itens cabem, monta-se um
documento FECHADO por página e cada documento é pintado inteiro. Um item só
pode estar em um documento, logo não há como duplicá-lo nem perdê-lo.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QTextDocument

from stockflow.application.services.receipt_renderer import render_receipt_page_html

#: Fração da altura útil reservada ao número da página, no rodapé. O
#: `print_` do Qt também numerava as folhas; perder a numeração ao trocar a
#: paginação deixaria um comprovante de várias páginas sem ordem legível.
_RODAPE = 0.035


def _altura(html: str, largura: float) -> float:
    documento = QTextDocument()
    documento.setHtml(html)
    documento.setTextWidth(largura)
    return documento.size().height()


def paginar(receipt, largura: float, altura: float) -> list[str]:
    """HTML de cada folha, na ordem, para uma área útil de `largura`x`altura`.

    Guloso de propósito: enche a folha enquanto o documento medido couber e
    fecha quando o próximo item passaria do fim do papel. A última folha é a
    única que carrega totais, pagamento e o aviso de documento sem valor
    fiscal.
    """
    itens = list(receipt.items)
    paginas: list[str] = []
    inicio = 0
    cabecalho = True

    while inicio < len(itens):
        restantes = len(itens) - inicio

        # Tentativa barata e quase sempre a vencedora: tudo o que falta cabe
        # junto com o resumo, e o comprovante termina nesta folha.
        tudo = render_receipt_page_html(
            receipt, itens[inicio:], cabecalho=cabecalho, resumo=True,
            indice_inicial=inicio,
        )
        if _altura(tudo, largura) <= altura:
            paginas.append(tudo)
            return paginas

        quantidade = _quantos_cabem(
            receipt, itens, inicio, restantes, largura, altura, cabecalho
        )
        paginas.append(render_receipt_page_html(
            receipt, itens[inicio:inicio + quantidade], cabecalho=cabecalho,
            resumo=False, indice_inicial=inicio,
        ))
        inicio += quantidade
        cabecalho = False

    # Sobrou o fechamento: os itens ocuparam as folhas anteriores inteiras.
    paginas.append(render_receipt_page_html(
        receipt, (), cabecalho=cabecalho, resumo=True, indice_inicial=inicio,
    ))
    return paginas


def _quantos_cabem(receipt, itens, inicio, restantes, largura, altura, cabecalho) -> int:
    """Maior fatia de itens que cabe na folha, sem o resumo. Nunca zero.

    Busca binária porque medir custa uma montagem de documento, e um
    comprovante com centenas de itens mediria uma vez por item no caminho
    linear.
    """
    menor, maior, melhor = 1, restantes - 1, 0
    while menor <= maior:
        meio = (menor + maior) // 2
        html = render_receipt_page_html(
            receipt, itens[inicio:inicio + meio], cabecalho=cabecalho,
            resumo=False, indice_inicial=inicio,
        )
        if _altura(html, largura) <= altura:
            melhor, menor = meio, meio + 1
        else:
            maior = meio - 1
    # Item mais alto que a folha inteira: vai sozinho, começando no topo, em
    # vez de travar o laço. O nome longo é cortado no fim do papel, mas
    # código, quantidade e valores ficam no alto da linha e sobrevivem.
    return melhor or 1


def desenhar(receipt, device) -> int:
    """Pinta o comprovante paginado em `device` e devolve o nº de folhas.

    `device` é qualquer `QPagedPaintDevice` — `QPdfWriter` ao salvar,
    `QPrinter` ao imprimir —, então papel e PDF saem da MESMA paginação. Duas
    rotinas separadas divergiriam na primeira correção feita só de um lado.
    """
    largura = float(device.width())
    altura_total = float(device.height())
    rodape = altura_total * _RODAPE
    paginas = paginar(receipt, largura, altura_total - rodape)

    painter = QPainter()
    if not painter.begin(device):
        raise OSError("não foi possível pintar o comprovante no destino")
    try:
        for indice, html in enumerate(paginas):
            if indice:
                device.newPage()
            documento = QTextDocument()
            documento.setHtml(html)
            documento.setTextWidth(largura)
            documento.drawContents(
                painter, QRectF(0, 0, largura, altura_total - rodape)
            )
            painter.drawText(
                QRectF(0, altura_total - rodape, largura, rodape),
                Qt.AlignHCenter | Qt.AlignVCenter,
                f"{indice + 1} / {len(paginas)}",
            )
    finally:
        painter.end()
    return len(paginas)
