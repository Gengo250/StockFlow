"""Layout do comprovante de venda em HTML (US19/SCRUM-224).

Função pura, na mesma camada e pelo mesmo motivo que `csv_exporter.py`:
serializar documento é caso de uso, não desenho de tela. Quem pinta é o
`QTextDocument`, que aceita um subconjunto de HTML 4 — por isso tabela com
`cellpadding` e estilo em atributo, e nada de CSS moderno.
"""

from decimal import Decimal
from html import escape

from stockflow.domain.enums.sale_status import SaleStatus
from stockflow.domain.sale_receipt import SaleReceipt

TITULO_VALIDO = "COMPROVANTE DE VENDA"
# Disjuntos do título válido de propósito. Se um fosse prefixo do outro,
# "diferenciar comprovante cancelado de válido" (SCRUM-229) viraria uma
# afirmação que passa no teste e falha na leitura de quem recebe o papel.
TITULO_CANCELADO = "VENDA CANCELADA · COMPROVANTE SEM VALIDADE"
TITULO_DEVOLVIDO = "VENDA DEVOLVIDA · COMPROVANTE SEM VALIDADE"

AVISO_SEM_VALOR_FISCAL = (
    "Documento de conferência emitido pelo StockFlow. Não tem valor fiscal."
)

#: Abre a folha que não traz o cabeçalho do emitente.
CONTINUACAO = "Continuação do comprovante da venda"

#: Documento anterior ao versionamento do cadastro (US27).
AVISO_EMITENTE_ATUAL = (
    "Cadastro da empresa no momento da emissão não registrado. Os dados "
    "acima são os do cadastro atual."
)

TITULO_DE_REVERSAO = {
    SaleStatus.CANCELADA: TITULO_CANCELADO,
    SaleStatus.DEVOLVIDA: TITULO_DEVOLVIDO,
}

_TEXTO = "#0F172A"
_SUAVE = "#64748B"
_ALERTA = "#B91C1C"


def formatar_moeda(valor: Decimal) -> str:
    """`Decimal("1234.5")` -> `"R$ 1.234,50"`."""
    texto = f"{Decimal(valor):,.2f}".replace(",", "_").replace(".", ",")
    return "R$ " + texto.replace("_", ".")


def formatar_documento(documento: str) -> str:
    """Mascara CPF/CNPJ completo; devolve cru o que não tiver o tamanho."""
    digitos = "".join(c for c in (documento or "") if c.isdigit())
    if len(digitos) == 14:
        return (f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}"
                f"/{digitos[8:12]}-{digitos[12:]}")
    if len(digitos) == 11:
        return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"
    return documento or ""


def _linha(rotulo, valor, alinhamento='left'):
    return (f"<tr><td valign='top' style='color:{_SUAVE}'>{rotulo}</td>"
            f"<td valign='top' align='{alinhamento}' style='color:{_TEXTO}'>{valor}</td></tr>")


def formatar_telefone(telefone: str) -> str:
    """`"11940028922"` -> `"(11) 94002-8922"`; devolve cru o que não encaixar."""
    digitos = "".join(c for c in (telefone or "") if c.isdigit())
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    if len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return telefone or ""


def _logotipo(company):
    """Logomarca ao lado do nome, quando houver.

    `src` em `data:` porque o `QTextDocument` resolve a imagem sozinho a
    partir do Base64 — o mesmo dado que a foto de produto (US28) já guarda —
    e um caminho de arquivo obrigaria o comprovante a existir em disco para
    ser impresso.
    """
    logo = (company.logo or "").strip()
    if not logo:
        return ""
    # Escapado como qualquer outro valor vindo do banco. Base64 legítimo não
    # tem o que escapar; o que não é legítimo não sai do atributo por causa
    # desta linha.
    return (f"<img src='data:image/jpeg;base64,{escape(logo)}' width='96' "
            f"alt='Logomarca de {escape(company.name)}'>")


def _aviso_de_emitente_atual(company):
    """Diz que o cabeçalho é o cadastro de HOJE, não o da emissão.

    Só aparece no documento anterior ao versionamento da US27. Omitir o
    aviso faria a segunda via parecer fiel ao original quando não é; e
    reconstruir o cadastro da época seria inventar dado histórico.
    """
    if company.snapshot:
        return ""
    return (f"<p style='color:{_SUAVE};font-size:9pt;margin:0 0 12px 0'>"
            f"{AVISO_EMITENTE_ATUAL}</p>")


def _cabecalho_da_empresa(receipt):
    company = receipt.company
    if not company.identificada:
        # Sem cadastro legível não se inventa emitente: um cabeçalho em
        # branco diria que a empresa se chama "".
        return ""
    linhas = []
    documento = formatar_documento(company.document)
    if documento:
        linhas.append(f"CNPJ/CPF {escape(documento)}")
    if company.address.strip():
        linhas.append(escape(company.address.strip()))
    telefone = formatar_telefone(company.phone)
    if telefone:
        linhas.append(f"Telefone {escape(telefone)}")
    institucional = (
        f"<p style='color:{_SUAVE};font-size:10pt;margin-top:4px;"
        f"margin-bottom:16px;line-height:130%'>{'<br>'.join(linhas)}</p>"
        if linhas else ""
    )
    nome = (f"<p style='font-size:18pt;font-weight:bold;color:{_TEXTO};margin:0'>"
            f"{escape(company.name)}</p>")
    logotipo = _logotipo(company)
    if logotipo:
        # Tabela e não float: o subconjunto de HTML do QTextDocument não
        # posiciona com CSS moderno, e sem ela a logomarca empurraria o nome
        # para a linha de baixo.
        bloco = (f"<table width='100%' cellpadding='0' cellspacing='0'><tr>"
                 f"<td valign='top' width='110'>{logotipo}</td>"
                 f"<td valign='top'>{nome}{institucional}</td></tr></table>")
    else:
        bloco = f"{nome}{institucional}"
    return f"{bloco}{_aviso_de_emitente_atual(company)}"


def _titulo(receipt):
    if not receipt.cancelado:
        return (f"<p style='font-size:16pt;font-weight:bold;color:{_TEXTO};"
                f"margin-top:16px;margin-bottom:14px'>{TITULO_VALIDO}</p>")
    rotulo = TITULO_DE_REVERSAO[receipt.status]
    return (f"<p style='font-size:16pt;font-weight:bold;color:{_ALERTA};"
            f"margin-top:16px;margin-bottom:14px'>{rotulo}</p>")


def _dados_da_operacao(receipt):
    linhas = [_linha("Venda", escape(receipt.sale_id)),
              _linha("Data", escape(receipt.issued_on))]
    # Cliente só aparece quando a venda tem um associado (regra 3).
    if receipt.client:
        linhas.append(_linha("Cliente", escape(receipt.client)))
    linhas.append(_linha("Responsável", escape(receipt.seller or "—")))
    return "<table cellpadding='5' cellspacing='0'>" + "".join(linhas) + "</table>"


def _itens(itens, indice_inicial=0):
    cabecalho = "".join(
        f"<th width='{largura}' align='{alinhamento}' valign='top' "
        f"bgcolor='#F1F5F9' style='color:{_TEXTO};font-weight:bold'>{titulo}</th>"
        for titulo, largura, alinhamento in (
            ("Produto / código", "27%", "left"), ("Qtd.", "10%", "right"),
            ("Preço unit.", "21%", "right"),
            ("Desconto", "21%", "right"), ("Total", "21%", "right"),
        )
    )
    corpo = "".join(
        f"<tr bgcolor='{'#FFFFFF' if index % 2 else '#F8FAFC'}'>"
        f"<td valign='top'><b>{escape(item.name)}</b><br>"
        f"<span style='font-size:10pt;color:{_SUAVE}'>{escape(item.code)}<br>"
        f"Subtotal bruto: {formatar_moeda(item.subtotal)}</span></td>"
        f"<td valign='top' align='right'>{item.quantity}</td>"
        f"<td valign='top' align='right'>{formatar_moeda(item.unit_price)}</td>"
        f"<td valign='top' align='right'>{formatar_moeda(item.discount)}</td>"
        f"<td valign='top' align='right'>{formatar_moeda(item.final_subtotal)}</td>"
        "</tr>"
        for index, item in enumerate(itens, start=indice_inicial)
    )
    return (f"<table width='100%' cellpadding='8' cellspacing='0'>"
            f"<thead><tr>{cabecalho}</tr></thead>{corpo}</table>")


def _totais(receipt):
    linhas = [_linha("Subtotal bruto", formatar_moeda(receipt.gross), 'right')]
    # Os dois escopos de desconto (US22) só aparecem quando existem: linha
    # zerada ocupa espaço do papel afirmando que não houve desconto duas
    # vezes, e o total consolidado logo abaixo já diz isso.
    if receipt.item_discount:
        linhas.append(_linha("Descontos nos itens",
                             formatar_moeda(receipt.item_discount), 'right'))
    if receipt.sale_discount:
        linhas.append(_linha("Desconto na venda",
                             formatar_moeda(receipt.sale_discount), 'right'))
    linhas.append(_linha("Desconto total", formatar_moeda(receipt.total_discount), 'right'))
    linhas.append(
        f"<tr bgcolor='#EFF6FF'><td style='font-size:15pt;font-weight:bold'>TOTAL</td>"
        f"<td align='right' style='font-size:15pt;font-weight:bold'>"
        f"{formatar_moeda(receipt.net)}</td></tr>"
    )
    return "<table width='100%' cellpadding='6' cellspacing='0'>" + "".join(linhas) + "</table>"


def _pagamento(receipt):
    pagamentos = receipt.payments or (receipt.payment,)
    linhas = []
    for pg in pagamentos:
        linhas.append(_linha("Forma de pagamento", escape(pg.method or "—")))
        linhas.append(_linha("Valor pago", formatar_moeda(pg.amount)))
        if pg.change_amount > Decimal("0.00"):
            recebido = pg.received_amount if pg.received_amount is not None else pg.amount + pg.change_amount
            linhas.append(_linha("Valor recebido", formatar_moeda(recebido)))
            linhas.append(_linha("Troco", formatar_moeda(pg.change_amount)))
    return "<table cellpadding='5' cellspacing='0'>" + "".join(linhas) + "</table>"


def _cancelamento(receipt):
    reversao = receipt.cancellation
    if reversao is None:
        return ""
    return (f"<table cellpadding='5' cellspacing='0' style='color:{_ALERTA}'>"
            + _linha("Operação", escape(reversao.kind.label))
            + _linha("Motivo", escape(reversao.reason or "—"))
            + _linha("Quando", escape(reversao.when or "—"))
            + _linha("Responsável", escape(reversao.by or "—"))
            + "</table>")


def _secao(titulo):
    return (f"<p style='font-size:12pt;font-weight:bold;margin-top:18px;"
            f"margin-bottom:8px'>{titulo}</p>")


def _continuacao(receipt):
    """Identifica a folha avulsa que chega sem o cabeçalho da empresa.

    Página de continuação sem nenhuma identificação é papel solto: quem
    recebe não sabe de qual venda ela veio.
    """
    emitente = receipt.company.name.strip()
    prefixo = f"{escape(emitente)} · " if emitente else ""
    return (f"<p style='color:{_SUAVE};font-size:10pt;margin:0 0 10px 0'>"
            f"{prefixo}{CONTINUACAO} {escape(receipt.sale_id)}</p>")


def render_receipt_page_html(
    receipt: SaleReceipt,
    itens=None,
    *,
    cabecalho: bool = True,
    resumo: bool = True,
    indice_inicial: int = 0,
) -> str:
    """Uma folha do comprovante, pronta para `QTextDocument.setHtml`.

    Receber a FATIA de itens em vez do comprovante inteiro é o que permite
    paginar sem partir linha nenhuma: cada folha é um documento fechado, e
    um item que não coube nesta simplesmente não está neste HTML. Era a
    divisão de uma linha de tabela entre duas páginas que fazia o mesmo
    código de produto ser pintado — e extraído do PDF — duas vezes.

    `cabecalho` liga o bloco do emitente e os dados da operação; nas folhas
    seguintes ele dá lugar a uma linha curta de continuação. `resumo` liga
    totais, pagamento, reversão e o aviso de documento sem valor fiscal, que
    só fazem sentido na última.
    """
    if itens is None:
        itens = receipt.items
    abertura = (
        f"{_cabecalho_da_empresa(receipt)}{_titulo(receipt)}"
        f"{_dados_da_operacao(receipt)}"
        if cabecalho
        else _continuacao(receipt)
    )
    fechamento = (
        f"{_secao('Resumo')}{_totais(receipt)}"
        f"{_secao('Pagamento')}{_pagamento(receipt)}"
        f"{_cancelamento(receipt)}"
        f"<p style='color:{_SUAVE};font-size:10pt;margin-top:20px;line-height:130%'>"
        f"{AVISO_SEM_VALOR_FISCAL}</p>"
        if resumo
        else ""
    )
    # Título sem tabela embaixo é promessa vazia: a folha que só fecha o
    # comprovante não anuncia "Itens da venda".
    corpo_dos_itens = (
        f"{_secao('Itens da venda')}{_itens(itens, indice_inicial)}" if itens else ""
    )
    return (
        f"<html><body style='font-family:sans-serif;font-size:11pt;color:{_TEXTO};"
        f"background-color:#FFFFFF'>"
        f"{abertura}{corpo_dos_itens}{fechamento}"
        f"</body></html>"
    )


def render_receipt_html(receipt: SaleReceipt) -> str:
    """Documento completo, pronto para `QTextDocument.setHtml`."""
    return render_receipt_page_html(receipt)
