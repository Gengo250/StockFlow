"""Matrizes determinísticas de US18 (pagamentos), US27 (fronteira histórica)
e US19 (paginação do PDF), em modo mock.

Valores financeiros conferidos como `Decimal` exato, nunca como texto da tela.
"""
import os
import re
import sys
import traceback
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

os.environ.update(QT_QPA_PLATFORM="offscreen", STOCKFLOW_BACKEND="demo",
                  QT_STYLE_OVERRIDE="Fusion", QT_QPA_PLATFORMTHEME="")
RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ / "src"))

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from stockflow.application.dto.sale_item import SaleItemInput
from stockflow.domain.company_profile import CompanyProfile
from stockflow.domain.enums.user_role import UserRole
from stockflow.domain.sale_receipt import build_sale_receipt
from stockflow.presentation.demo_accounts import conta_por_papel
from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog
from stockflow.presentation.windows.main_window import MainWindow

SAIDA = Path(__file__).resolve().parent.parent
RESULTADOS = []

janela = MainWindow(conta_por_papel(UserRole.ADMIN).session())
sessao = janela.session
if not janela.cash_register_service.current():
    janela.cash_register_service.open("1000.00")


def registra(estado, nome, detalhe=""):
    RESULTADOS.append((estado, nome, detalhe))


def caso(nome):
    def decorador(funcao):
        try:
            registra("OK", nome, funcao() or "")
        except Exception as erro:  # noqa: BLE001
            registra("FALHA", nome, f"{type(erro).__name__}: {erro}")
            traceback.print_exc()
        return funcao
    return decorador


# --------------------------------------------------- produto de valor exato

def produto_de_100():
    """Produto a R$ 100,00 para que o total da venda seja exatamente 100.

    A matriz da US18 fala em total 100,00; usar um produto do catálogo de
    demonstração traria preços quebrados e a comparação viraria aproximação.
    """
    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    form = janela.novo_produto_page
    codigo = form.code_input.text()
    form.name_input.setText("Produto da matriz de pagamentos")
    form.sale_price_input.setValue(100)
    form.cost_price_input.setValue(40)
    form.initial_stock_input.setValue(5000)
    form.minimum_stock_input.setValue(1)
    form.category_input.setCurrentIndex(1)
    form.save_button.click()
    app.processEvents()
    assert janela.last_save_error is None, str(janela.last_save_error)
    return codigo


CODIGO = produto_de_100()
CLIENTE = janela.client_repository.list_all()[0].client_id


def vender(pagamentos, quantidade=1, desconto="0"):
    return janela.sale_service.register_multiple(
        sessao, CLIENTE,
        (SaleItemInput(product_code=CODIGO, quantity=quantidade),),
        payment_method=(pagamentos[0]["payment_method"] if pagamentos else "PIX"),
        discount=desconto, payments=pagamentos,
    )


def recibo_de(venda_id):
    return janela.receipt_service.issue(sessao, venda_id)


# ------------------------------------------------------- US18: aceitos

MATRIZ_ACEITA = [
    ("Pix único de 100,00", [{"payment_method": "PIX", "amount": "100.00"}],
     Decimal("0.00")),
    ("Dinheiro exato de 100,00",
     [{"payment_method": "DINHEIRO", "amount": "100.00",
       "received_amount": "100.00"}], Decimal("0.00")),
    ("Dinheiro com troco (recebido 150,00)",
     [{"payment_method": "DINHEIRO", "amount": "100.00",
       "received_amount": "150.00"}], Decimal("50.00")),
    ("Dividido Pix 40 + Cartão 60",
     [{"payment_method": "PIX", "amount": "40.00"},
      {"payment_method": "CREDITO", "amount": "60.00"}], Decimal("0.00")),
    ("Dividido Pix 40 + Dinheiro 60 recebendo 80",
     [{"payment_method": "PIX", "amount": "40.00"},
      {"payment_method": "DINHEIRO", "amount": "60.00",
       "received_amount": "80.00"}], Decimal("20.00")),
]

for rotulo, pagamentos, troco_esperado in MATRIZ_ACEITA:
    def _(rotulo=rotulo, pagamentos=pagamentos, troco=troco_esperado):
        venda = vender(pagamentos)
        recibo = recibo_de(venda["id"])
        assert recibo.net == Decimal("100.00"), f"total {recibo.net}"
        assert recibo.change_total == troco, (
            f"troco {recibo.change_total}, esperado {troco}")
        soma = sum((p.amount for p in recibo.payments), start=Decimal("0.00"))
        assert soma == Decimal("100.00"), f"soma dos pagamentos {soma}"
        return f"total 100,00 · troco {recibo.change_total} · {len(recibo.payments)} pagamento(s)"
    caso(f"US18 aceita: {rotulo}")(_)


# ------------------------------------------------------- US18: recusados

MATRIZ_RECUSA = [
    ("Pagamento insuficiente (Pix 90,00)",
     [{"payment_method": "PIX", "amount": "90.00"}]),
    ("Excesso em pagamento não-dinheiro (Cartão 110,00)",
     [{"payment_method": "CREDITO", "amount": "110.00"}]),
    ("Pagamento zerado (Pix 0,00)",
     [{"payment_method": "PIX", "amount": "0.00"}]),
    ("Pagamento negativo (Dinheiro -10,00)",
     [{"payment_method": "DINHEIRO", "amount": "-10.00",
       "received_amount": "-10.00"}]),
]

for rotulo, pagamentos in MATRIZ_RECUSA:
    def _(rotulo=rotulo, pagamentos=pagamentos):
        antes = int(janela.products[CODIGO].stock or 0)
        try:
            vender(pagamentos)
        except ValueError as erro:
            janela._reconsultar_estoque()
            app.processEvents()
            depois = int(janela.products[CODIGO].stock or 0)
            assert depois == antes, (
                f"venda recusada mexeu no estoque: {antes} -> {depois}")
            return f"recusado: {str(erro)[:62]}"
        raise AssertionError("a venda inválida foi aceita")
    caso(f"US18 recusa: {rotulo}")(_)


@caso("US18: desconto recalcula o total e o pagamento acompanha")
def _():
    venda = vender([{"payment_method": "PIX", "amount": "180.00"}],
                   quantidade=2, desconto="20")
    recibo = recibo_de(venda["id"])
    assert recibo.gross == Decimal("200.00"), recibo.gross
    assert recibo.total_discount == Decimal("20.00"), recibo.total_discount
    assert recibo.net == Decimal("180.00"), recibo.net
    return f"bruto {recibo.gross} · desconto {recibo.total_discount} · líquido {recibo.net}"


# ----------------------------------------- US27: fronteira do histórico

@caso("US27: fronteira — venda antes da troca, comprovante emitido depois")
def _():
    """A pergunta do roteiro: o histórico congela na GRAVAÇÃO da venda ou na
    primeira emissão do documento?

    Registra a venda com o perfil A, troca para B e só então emite pela
    primeira vez. Se o cabeçalho sair com A, a fronteira é a gravação."""
    janela.company_service.save_profile(sessao, CompanyProfile(
        name="Fronteira Perfil A LTDA", document="11222333000181",
        address="Rua A da Fronteira, 1", phone="(11) 4002-8922"))
    venda = vender([{"payment_method": "PIX", "amount": "100.00"}])
    janela.company_service.save_profile(sessao, CompanyProfile(
        name="Fronteira Perfil B S/A", document="04252011000110",
        address="Rua B da Fronteira, 2", phone="(21) 2020-3030"))
    primeiro_recibo = recibo_de(venda["id"])
    fronteira = ("gravação da venda"
                 if primeiro_recibo.company.name == "Fronteira Perfil A LTDA"
                 else "primeira emissão do documento")
    assert primeiro_recibo.company.name == "Fronteira Perfil A LTDA", (
        f"emitente veio {primeiro_recibo.company.name}")
    return f"fronteira observada: {fronteira}"


@caso("US27: venda nova após a troca sai com o perfil B")
def _():
    venda = vender([{"payment_method": "PIX", "amount": "100.00"}])
    recibo = recibo_de(venda["id"])
    assert recibo.company.name == "Fronteira Perfil B S/A", recibo.company.name
    return recibo.company.name


@caso("US27: alterar o cadastro não mexe em estoque nem em valores")
def _():
    saldo_antes = int(janela.products[CODIGO].stock or 0)
    venda = vender([{"payment_method": "PIX", "amount": "100.00"}])
    recibo_antes = recibo_de(venda["id"])
    janela.company_service.save_profile(sessao, CompanyProfile(
        name="Perfil C ME", document="11222333000181",
        address="Rua C, 3", phone="(31) 3030-4040"))
    janela._reconsultar_estoque()
    app.processEvents()
    saldo_depois = int(janela.products[CODIGO].stock or 0)
    recibo_depois = recibo_de(venda["id"])
    assert saldo_depois == saldo_antes - 1, f"{saldo_antes} -> {saldo_depois}"
    assert recibo_depois.net == recibo_antes.net
    assert recibo_depois.items == recibo_antes.items
    assert recibo_depois.payments == recibo_antes.payments
    return "estoque e valores intactos após a troca de cadastro"


# ------------------------------------------- US19: matriz de paginação

def recibo_sintetico(quantidade, descricao="", **extra):
    base = janela.sale_service.get_sale(
        sessao, janela.sale_service.list_sales(sessao, None, 1, 1).rows[0]["id"])
    itens = [dict(product_code=f"ITEM-{i:03}",
                  product_name=f"Produto {i:03} {descricao}".strip(),
                  quantity=1, unit_price="30.00", subtotal="30.00",
                  discount_amount="0.00", final_subtotal="30.00")
             for i in range(1, quantidade + 1)]
    total = f"{30 * quantidade}.00"
    dados = dict(base) | dict(items=itens, total=total, original_total=total,
                              discount="0.00", payments=[], change_total="0.00")
    dados.update(extra)
    return build_sale_receipt(dados, janela.company_repository.get_profile())


def conferir_pdf(recibo, nome, itens_esperados):
    from PySide6.QtPdf import QPdfDocument

    dialogo = SaleReceiptDialog(recibo)
    destino = SAIDA / "pdf" / f"{nome}.pdf"
    dialogo.export_pdf(str(destino))
    dialogo.close()
    pdf = QPdfDocument()
    pdf.load(str(destino))
    paginas = [pdf.getAllText(i).text() for i in range(pdf.pageCount())]
    numero = pdf.pageCount()
    pdf.close()
    texto = "\n".join(paginas)
    codigos = set(re.findall(r"ITEM-\d{3}", texto))
    duplicados = sorted(c for c in codigos if texto.count(c) != 1)
    assert not duplicados, f"códigos duplicados: {duplicados[:5]}"
    assert len(codigos) == itens_esperados, (
        f"{len(codigos)} códigos no PDF, esperados {itens_esperados}")
    for indice, pagina in enumerate(paginas, start=1):
        compacto = "".join(pagina.split())
        assert f"{indice}/{numero}" in compacto, f"página {indice} sem numeração"
        if "ITEM-" in pagina:
            assert "Preçounit." in compacto, f"página {indice} sem cabeçalho da tabela"
    assert "Nãotemvalorfiscal" in "".join(paginas[-1].split())
    return numero, paginas


for quantidade in (1, 2, 10, 35, 40, 60):
    def _(quantidade=quantidade):
        paginas, _texto = conferir_pdf(
            recibo_sintetico(quantidade), f"us19-{quantidade:02}-itens", quantidade)
        return f"{paginas} página(s), {quantidade} códigos, 0 duplicados"
    caso(f"US19 PDF com {quantidade} itens")(_)


@caso("US19 PDF com descrições longas (40 itens)")
def _():
    longa = "descricao extremamente longa " * 6
    paginas, _t = conferir_pdf(
        recibo_sintetico(40, longa), "us19-descricao-longa", 40)
    assert paginas > 1
    return f"{paginas} páginas sem perda nem duplicação"


@caso("US19 PDF com valores altos e centavos")
def _():
    recibo = recibo_sintetico(
        3, total="999999.99", original_total="999999.99")
    paginas, texto = conferir_pdf(recibo, "us19-valores-altos", 3)
    assert "999.999,99" in "\n".join(texto), "valor alto não saiu formatado"
    return "R$ 999.999,99 legível no documento"


@caso("US19 PDF de venda cancelada")
def _():
    from stockflow.application.services.receipt_renderer import TITULO_CANCELADO

    recibo = recibo_sintetico(
        12, status="CANCELADA", reversal_kind="CANCELAMENTO",
        reversal_reason="Registro em duplicidade",
        reversal_on="30/11/2026 20:00", reversal_by="ana.ferreira")
    paginas, texto = conferir_pdf(recibo, "us19-cancelada", 12)
    assert TITULO_CANCELADO in texto[0]
    assert "Registro em duplicidade" in texto[-1]
    return f"{paginas} página(s), marcado sem validade"


@caso("US19 PDF de venda devolvida")
def _():
    from stockflow.application.services.receipt_renderer import TITULO_DEVOLVIDO

    recibo = recibo_sintetico(
        12, status="DEVOLVIDA", reversal_kind="DEVOLUCAO",
        reversal_reason="Produto avariado",
        reversal_on="30/11/2026 20:10", reversal_by="ana.ferreira")
    paginas, texto = conferir_pdf(recibo, "us19-devolvida", 12)
    assert TITULO_DEVOLVIDO in texto[0]
    return f"{paginas} página(s), marcado sem validade"


@caso("US19 PDF com vários pagamentos, troco e desconto")
def _():
    recibo = recibo_sintetico(
        15, total="400.00", original_total="450.00", discount="50.00",
        payments=[{"payment_method": "DINHEIRO", "amount": "200.00",
                   "received_amount": "250.00", "change_amount": "50.00"},
                  {"payment_method": "PIX", "amount": "200.00",
                   "received_amount": "200.00", "change_amount": "0.00"}])
    paginas, texto = conferir_pdf(recibo, "us19-pagamentos", 15)
    ultima = texto[-1]
    assert "DINHEIRO" in ultima and "PIX" in ultima
    assert "50,00" in ultima
    return f"{paginas} página(s) com dois pagamentos e troco"


@caso("US19 PDF sem cadastro institucional")
def _():
    from stockflow.domain.sale_receipt import ReceiptCompany

    base = janela.sale_service.get_sale(
        sessao, janela.sale_service.list_sales(sessao, None, 1, 1).rows[0]["id"])
    itens = [dict(product_code=f"ITEM-{i:03}", product_name=f"Produto {i:03}",
                  quantity=1, unit_price="30.00", subtotal="30.00",
                  discount_amount="0.00", final_subtotal="30.00")
             for i in range(1, 13)]
    dados = dict(base) | dict(items=itens, total="360.00",
                              original_total="360.00", discount="0.00",
                              payments=[], change_total="0.00")
    recibo = build_sale_receipt(dados, ReceiptCompany(name="", document=""))
    paginas, _t = conferir_pdf(recibo, "us19-sem-empresa", 12)
    return f"{paginas} página(s) sem cabeçalho de emitente"


@caso("US19 PDF com logomarca da empresa")
def _():
    from PySide6.QtGui import QColor, QImage, QPainter

    from stockflow.presentation.widgets.image_upload import codificar_imagem

    imagem = QImage(200, 200, QImage.Format_RGB32)
    imagem.fill(QColor("#111827"))
    pintor = QPainter(imagem)
    pintor.fillRect(50, 50, 100, 100, QColor("#38BDF8"))
    pintor.end()
    janela.company_service.save_profile(sessao, CompanyProfile(
        name="Empresa com Logomarca LTDA", document="11222333000181",
        address="Av. da Marca, 100", phone="(11) 4002-8922",
        logo=codificar_imagem(imagem)))
    paginas, texto = conferir_pdf(recibo_sintetico(8), "us19-com-logomarca", 8)
    assert "Empresa com Logomarca LTDA" in texto[0]
    return f"{paginas} página(s) com logomarca e dados institucionais"


janela.close()
app.processEvents()

print("\n" + "=" * 80)
falhas = [r for r in RESULTADOS if r[0] == "FALHA"]
for estado, nome, detalhe in RESULTADOS:
    print(f"[{'  OK  ' if estado == 'OK' else ' FALHA'}] {nome}"
          + (f"  —  {detalhe}" if detalhe else ""))
print("=" * 80)
print(f"{len(RESULTADOS) - len(falhas)}/{len(RESULTADOS)} casos OK")
sys.exit(1 if falhas else 0)
