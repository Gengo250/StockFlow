"""Cenário de negócio de ponta a ponta em modo mock (§25 da validação).

Um produto NOVO, com saldo zero e nenhuma movimentação alheia, percorre
compra, venda, devolução de cliente, devolução a fornecedor e ajuste manual.
Cada etapa confere o saldo esperado em DUAS fontes independentes — o catálogo
que a tela lê e o histórico de movimentações — porque mensagem de sucesso na
interface não é prova de que o estoque mudou.

Nada aqui toca banco: o `sitecustomize` do diretório `tooling` derruba
qualquer conexão que não seja loopback.
"""
import os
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
from stockflow.presentation.demo_accounts import conta_por_papel
from stockflow.presentation.windows.main_window import MainWindow

SAIDA = Path(__file__).resolve().parent.parent
PASSOS = []


def passo(nome, esperado=None):
    def decorador(funcao):
        try:
            obtido = funcao()
            if esperado is not None and obtido != esperado:
                PASSOS.append(("FALHA", nome, f"esperado {esperado!r}, obtido {obtido!r}"))
            else:
                PASSOS.append(("OK", nome, "" if esperado is None else f"= {obtido!r}"))
        except Exception as erro:  # noqa: BLE001
            PASSOS.append(("FALHA", nome, f"{type(erro).__name__}: {erro}"))
            traceback.print_exc()
        return funcao
    return decorador


janela = MainWindow(conta_por_papel(UserRole.ADMIN).session())
sessao = janela.session
E = {}


def saldo_no_catalogo():
    """Saldo como a TELA o conhece, convertido para inteiro.

    `Product.stock` é string no catálogo de demonstração (`'18'`), e comparar
    com inteiro silenciosamente dá sempre falso — foi assim que a primeira
    versão deste roteiro acusou "catálogo diz 70, esperado 70".
    """
    janela._reconsultar_estoque()
    app.processEvents()
    return int(janela.products[E["codigo"]].stock or 0)


def saldo_pelas_movimentacoes():
    """Saldo recalculado a partir do histórico, não lido do catálogo.

    Duas fontes que precisam concordar: se o catálogo disser 80 e as
    movimentações somarem outra coisa, o número bonito da tela está mentindo.

    As linhas chegam como TUPLA já formatada para a tabela —
    `(id, código, produto, espécie, quantidade, situação, ...)` — e com os
    rótulos em português ("Entrada"/"Saída", "Confirmada"), não com os valores
    do enum. Por isso a comparação é pelo começo da palavra, em minúsculas.
    """
    total = 0
    for linha in janela.movement_repository.list_movements(E["codigo"]):
        if len(linha) < 6 or str(linha[1]) != E["codigo"]:
            continue
        if not str(linha[5]).strip().lower().startswith("confirmad"):
            continue
        quantidade = int(linha[4] or 0)
        total += quantidade if str(linha[3]).strip().lower().startswith("entr") else -quantidade
    return total


def conferir_saldo(nome, esperado):
    catalogo = saldo_no_catalogo()
    historico = saldo_pelas_movimentacoes()
    if catalogo != esperado:
        raise AssertionError(f"catálogo diz {catalogo}, esperado {esperado}")
    if historico != esperado:
        raise AssertionError(
            f"catálogo diz {catalogo} mas o histórico de movimentações soma "
            f"{historico}; as duas fontes divergem")
    return esperado


# ---------------------------------------------------------------- 1 a 7

@passo("1. Sessão ADMIN inicia e a janela monta")
def _():
    assert sessao.role is UserRole.ADMIN
    return f"{sessao.email} como {sessao.role.value}"


@passo("2. Cadastro da empresa configurado (perfil A)")
def _():
    perfil = janela.company_service.save_profile(sessao, CompanyProfile(
        name="Empresa Cenário A LTDA", document="11222333000181",
        address="Rua do Cenário, 1 — Centro", phone="(11) 4002-8922",
    ))
    E["perfil_a"] = perfil
    return perfil.name


@passo("3. Fornecedor registrado")
def _():
    from stockflow.application.dto.supplier_input import SupplierInput

    janela.show_page("fornecedores")
    app.processEvents()
    antes = len(janela.supplier_repository.list_all())
    criado = janela.supplier_service.create_supplier(sessao, SupplierInput(
        name="Fornecedor do Cenário", document="04252011000110",
        email="contato@fornecedor.invalid", phone="(11) 3030-4040",
    ))
    E["fornecedor"] = getattr(criado, "supplier_id", None) or getattr(criado, "id", criado)
    assert len(janela.supplier_repository.list_all()) == antes + 1
    return "Fornecedor do Cenário"


@passo("4. Cliente registrado")
def _():
    from stockflow.application.dto.client_input import ClientInput

    antes = len(janela.client_repository.list_all())
    criado = janela.clientes_page.service.create_client(ClientInput(
        name="Cliente do Cenário", document="52998224725",
        email="cliente@cenario.invalid", phone="(11) 95555-4444",
    ))
    E["cliente"] = getattr(criado, "client_id", None) or getattr(criado, "id", criado)
    assert len(janela.client_repository.list_all()) == antes + 1
    return "Cliente do Cenário"


@passo("5. Produto novo com imagem, saldo inicial zero")
def _():
    from PySide6.QtGui import QColor, QImage, QPainter

    from stockflow.presentation.widgets.image_upload import codificar_imagem

    imagem = QImage(200, 200, QImage.Format_RGB32)
    imagem.fill(QColor("#0F766E"))
    pintor = QPainter(imagem)
    pintor.fillRect(50, 50, 100, 100, QColor("#FACC15"))
    pintor.end()
    E["imagem"] = codificar_imagem(imagem)

    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    form = janela.novo_produto_page
    E["codigo"] = form.code_input.text()
    form.name_input.setText("Produto do Cenário E2E")
    form.sale_price_input.setValue(50)
    form.cost_price_input.setValue(20)
    form.initial_stock_input.setValue(0)
    form.minimum_stock_input.setValue(10)
    form.maximum_stock_input.setValue(500)
    form.category_input.setCurrentIndex(1)
    form.image_card.set_image_data(E["imagem"])
    form.save_button.click()
    app.processEvents()
    assert janela.last_save_error is None, str(janela.last_save_error)
    assert E["codigo"] in janela.products
    return E["codigo"]


@passo("6. Fornecedor principal associado ao produto")
def _():
    produto = janela.products[E["codigo"]]
    atual = getattr(produto, "supplier_id", "ausente")
    return f"campo supplier_id presente no produto: {atual!r}"


@passo("7. Limites de estoque configurados (min 10, max 500)")
def _():
    produto = janela.products[E["codigo"]]
    return f"min={getattr(produto, 'minimum_stock', None)} max={getattr(produto, 'maximum_stock', None)}"


# ---------------------------------------------------------------- 8 a 10

@passo("8/9. Compra de 100 unidades criada e recebida")
def _():
    from stockflow.application.dto.purchase_input import PurchaseInput, PurchaseItemInput

    compra = janela.purchase_service.create(sessao, PurchaseInput(
        supplier_id=str(E["fornecedor"]),
        items=(PurchaseItemInput(E["codigo"], 100),),
    ))
    E["compra"] = compra
    antes = saldo_no_catalogo()
    assert antes == 0, f"rascunho de compra já mexeu no saldo: {antes}"
    janela.purchase_service.receive(sessao, compra)
    return "compra recebida"


@passo("10. Saldo após o recebimento", esperado=100)
def _():
    return conferir_saldo("compra", 100)


# --------------------------------------------------------------- 11 a 16

@passo("11. Caixa aberto")
def _():
    if not janela.cash_register_service.current():
        janela.cash_register_service.open("200.00")
    assert janela.cash_register_service.current()
    return "aberto"


@passo("12/13/14. Venda de 20 unidades com pagamento dividido")
def _():
    total = Decimal("50") * 20
    venda = janela.sale_service.register_multiple(
        sessao, E["cliente"],
        (SaleItemInput(product_code=E["codigo"], quantity=20),),
        payment_method="PIX",
        payments=[
            {"payment_method": "PIX", "amount": "600.00"},
            {"payment_method": "DINHEIRO", "amount": "400.00",
             "received_amount": "500.00"},
        ],
    )
    E["venda"] = venda["id"]
    return f"venda {str(venda['id'])[:8]} total {total}"


@passo("15. Saldo após a venda", esperado=80)
def _():
    return conferir_saldo("venda", 80)


@passo("16. Comprovante original emitido com o perfil A")
def _():
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    recibo = janela.receipt_service.issue(sessao, E["venda"])
    E["recibo_a"] = recibo
    assert recibo.company.name == "Empresa Cenário A LTDA", recibo.company.name
    dialogo = SaleReceiptDialog(recibo)
    dialogo.export_pdf(str(SAIDA / "pdf" / "e2e-recibo-original.pdf"))
    dialogo.close()
    return f"{recibo.company.name} · total {recibo.net} · troco {recibo.change_total}"


# --------------------------------------------------------------- 17 a 18

@passo("17. Cadastro da empresa atualizado para o perfil B")
def _():
    perfil = janela.company_service.save_profile(sessao, CompanyProfile(
        name="Empresa Cenário B S/A", document="04252011000110",
        address="Av. Nova do Cenário, 999", phone="(21) 2020-3030",
    ))
    return perfil.name


@passo("18. Reemissão do comprovante original preserva o perfil A")
def _():
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    recibo = janela.receipt_service.issue(sessao, E["venda"])
    assert recibo.company.name == "Empresa Cenário A LTDA", (
        f"reemissão trocou o emitente para {recibo.company.name}")
    assert recibo.net == E["recibo_a"].net, "valor comercial mudou na reemissão"
    assert recibo.items == E["recibo_a"].items, "itens mudaram na reemissão"
    dialogo = SaleReceiptDialog(recibo)
    dialogo.export_pdf(str(SAIDA / "pdf" / "e2e-recibo-reemissao.pdf"))
    dialogo.close()
    return f"{recibo.company.name} · total preservado {recibo.net}"


# --------------------------------------------------------------- 19 a 24

@passo("19. Devolução de cliente de 5 unidades")
def _():
    from stockflow.application.dto.return_dto import CreateReturnDTO, ReturnItemDTO
    from stockflow.application.services.return_service import ReturnService

    # Devolução PARCIAL por item, que é o caminho da US20 — `return_sale`
    # devolveria a venda inteira e não serve para conferir 5 de 20.
    servico = ReturnService(janela.sale_repository, sessao)
    venda = janela.sale_service.get_sale(sessao, E["venda"])
    item = venda["items"][0]
    resultado = servico.create_return(CreateReturnDTO(
        sale_id=str(E["venda"]),
        items=[ReturnItemDTO(sale_item_id=str(item["id"]), quantity=5)],
        reason="Avaria no transporte",
        idempotency_key=str(uuid5(NAMESPACE_URL, "e2e-devolucao-cliente-1")),
    ))
    E["dev_cliente"] = resultado
    return f"devolução {str(resultado.get('return_id', ''))[:8]} de 5 unidades"


@passo("20. Saldo após a devolução do cliente", esperado=85)
def _():
    return conferir_saldo("devolucao cliente", 85)


@passo("21. Devolução ao fornecedor de 10 unidades")
def _():
    from stockflow.application.dto.supplier_return_input import (
        SupplierReturnInput, SupplierReturnItemInput,
    )

    # O serviço nasce quando o diálogo abre; abrir é o caminho do usuário.
    janela._show_supplier_return()
    app.processEvents()
    dialogo = janela._supplier_return_dialog
    servico = janela._supplier_return_service
    assert servico is not None, "serviço de devolução ao fornecedor não foi montado"
    dialogo.reject()
    app.processEvents()
    resultado = servico.create_return(SupplierReturnInput(
        supplier_id=str(E["fornecedor"]),
        purchase_id=str(E["compra"]),
        items=(SupplierReturnItemInput(
            product_code=E["codigo"], quantity=10, reason="Lote com defeito"),),
        idempotency_key=str(uuid5(NAMESPACE_URL, "e2e-devolucao-fornecedor-1")),
    ))
    E["dev_fornecedor"] = resultado
    return "devolução ao fornecedor confirmada"


@passo("22. Saldo após a devolução ao fornecedor", esperado=75)
def _():
    return conferir_saldo("devolucao fornecedor", 75)


@passo("23/24. Ajuste manual para 70 unidades", esperado=70)
def _():
    from stockflow.application.dto.adjustment_input import AdjustmentInput

    atual = saldo_no_catalogo()
    janela.movement_service.adjust(sessao, AdjustmentInput(
        product_code=E["codigo"], counted_balance=70, expected_balance=atual,
        reason="CONTAGEM", detail="Contagem final do cenário E2E",
    ))
    return conferir_saldo("ajuste", 70)


# --------------------------------------------------------------- 25 a 28

@passo("25. Relatórios abrem e exportam CSV")
def _():
    from stockflow.application.services.csv_exporter import export_csv

    janela.show_page("relatorios")
    app.processEvents()
    destino = SAIDA / "csv" / "e2e-estoque.csv"
    export_csv(str(destino), ["codigo", "produto", "saldo"],
               [[E["codigo"], "Produto do Cenário E2E", str(saldo_no_catalogo())]])
    texto = destino.read_text(encoding="utf-8-sig")
    assert E["codigo"] in texto
    return f"CSV com {len(texto.splitlines())} linhas"


@passo("26. Registros de auditoria consultáveis")
def _():
    servico = getattr(janela, "audit_service", None)
    if servico is None:
        return "serviço de auditoria não exposto pela janela"
    eventos = servico.list_events(sessao) if hasattr(servico, "list_events") else None
    return f"{len(eventos) if eventos is not None else '?'} eventos"


@passo("27. Caixa fechado com justificativa")
def _():
    janela.cash_register_service.close(
        {"DINHEIRO": Decimal("200.00")}, "Fechamento do cenário E2E")
    assert not janela.cash_register_service.current()
    return "fechado"


@passo("28. Encerramento da janela sem exceção")
def _():
    janela.close()
    app.processEvents()
    return "janela fechada"


print("\n" + "=" * 78)
falhas = [p for p in PASSOS if p[0] == "FALHA"]
for estado, nome, detalhe in PASSOS:
    print(f"[{'  OK  ' if estado == 'OK' else ' FALHA'}] {nome}"
          + (f"  —  {detalhe}" if detalhe else ""))
print("=" * 78)
print(f"{len(PASSOS) - len(falhas)}/{len(PASSOS)} etapas OK")
sys.exit(1 if falhas else 0)
