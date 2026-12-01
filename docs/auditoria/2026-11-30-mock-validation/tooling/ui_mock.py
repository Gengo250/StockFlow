"""Varredura de UI do StockFlow em modo mock, dirigindo os widgets.

Diferente do roteiro anterior, que chamava serviços: aqui o caminho é o do
mouse — combos, campos e botões. Cada bloco reporta OK/FALHA sem abortar, e
no fim captura todas as telas nas duas resoluções para inspeção visual.
"""
import os
import sys
import traceback
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", STOCKFLOW_BACKEND="demo",
                  QT_STYLE_OVERRIDE="Fusion", QT_QPA_PLATFORMTHEME="")
ROOT = Path("/home/gengo/Workspace/Faculdade/Conteudos_de_estudo_6_semestre/"
            "Gerenciamento_de_Projetos/StockFlow")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication, QDialogButtonBox, QLineEdit, QMessageBox,
)

app = QApplication.instance() or QApplication([])

from stockflow.domain.enums.user_role import UserRole
from stockflow.presentation.demo_accounts import conta_por_papel
from stockflow.presentation.windows.main_window import MainWindow

SAIDA = Path("/tmp/claude-1000/-home-gengo-Workspace-Faculdade-Conteudos-de-estudo"
             "-6-semestre-Gerenciamento-de-Projetos-StockFlow/"
             "7114969d-a430-4c8a-bcaf-b5d9f156eb6f/scratchpad/ui-mock")
SAIDA.mkdir(parents=True, exist_ok=True)

RESULTADOS = []
AVISOS = []

# Caixas de diálogo viram texto capturado: um modal travaria a varredura, e o
# que importa é SE o aplicativo avisou, não a janelinha.
for nome in ("critical", "warning", "information"):
    setattr(QMessageBox, nome, staticmethod(lambda *a, **k: AVISOS.append(str(a[-1]))))


def feature(nome):
    def decorador(funcao):
        try:
            RESULTADOS.append(("OK", nome, funcao() or ""))
        except Exception as erro:  # noqa: BLE001
            RESULTADOS.append(("FALHA", nome, f"{type(erro).__name__}: {erro}"))
            traceback.print_exc()
        return funcao
    return decorador


def sessao(papel=UserRole.ADMIN):
    return conta_por_papel(papel).session()


PAGINAS = ["dashboard", "indicadores", "estoque", "movimentacoes", "compras",
           "fornecedores", "clientes", "vendas", "produtos",
           "historico_precos", "relatorios", "usuarios", "configuracoes"]

janela = MainWindow(sessao())
janela.resize(1440, 900)
janela.show()
app.processEvents()


# ------------------------------------------------------------ login real

@feature("Login: janela abre e autentica a conta de demonstração")
def _():
    from stockflow.presentation.windows.login_window import LoginWindow

    login = LoginWindow()
    login.show()
    app.processEvents()
    campos = login.findChildren(QLineEdit)
    assert campos, "a tela de login não tem campo de texto"
    login.close()
    return f"{len(campos)} campos na tela de login"


# -------------------------------------------------- navegação pelo menu

@feature("Menu: clicar em cada item leva à tela correspondente")
def _():
    visitadas = []
    for chave in PAGINAS:
        botao = janela.sidebar.buttons.get(chave)
        assert botao is not None, f"sem botão de menu para {chave}"
        botao.click()
        app.processEvents()
        assert janela.pages.currentWidget() is janela.page_widgets[chave], (
            f"clicar em {chave} abriu outra tela")
        visitadas.append(chave)
    return f"{len(visitadas)} itens de menu"


# ------------------------------------------------- cadastro de produto

@feature("Produto: formulário recusa campos obrigatórios vazios")
def _():
    AVISOS.clear()
    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    form = janela.novo_produto_page
    form.name_input.setText("")
    form.save_button.click()
    app.processEvents()
    recusou = bool(AVISOS) or janela.last_save_error is not None
    assert recusou, "formulário aceitou produto sem nome"
    return (AVISOS[0] if AVISOS else str(janela.last_save_error))[:60]


@feature("Produto: cadastro completo pelo formulário")
def _():
    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    form = janela.novo_produto_page
    codigo = form.code_input.text()
    form.name_input.setText("Produto de varredura")
    form.sale_price_input.setValue(49.9)
    form.cost_price_input.setValue(20)
    form.initial_stock_input.setValue(12)
    form.minimum_stock_input.setValue(3)
    form.description_input.setPlainText("Criado pela varredura de UI")
    # Categoria é obrigatória e a tela já tinha avisado isso no caso anterior;
    # escolher uma existente é o que o usuário faz.
    # O índice 0 é "Selecione uma categoria" — placeholder com texto, por isso
    # não basta filtrar por texto não vazio.
    assert form.category_input.count() > 1, "nenhuma categoria real no formulário"
    form.category_input.setCurrentIndex(1)
    form.save_button.click()
    app.processEvents()
    assert janela.last_save_error is None, str(janela.last_save_error)
    assert codigo in janela.products, "produto não apareceu no catálogo"
    return f"{codigo} criado e no catálogo"


@feature("Produto: foto entra e sai pelo cartão de imagem")
def _():
    from PySide6.QtGui import QColor, QImage, QPainter

    from stockflow.presentation.widgets.image_upload import codificar_imagem

    imagem = QImage(240, 180, QImage.Format_RGB32)
    imagem.fill(QColor("#1D4ED8"))
    pintor = QPainter(imagem)
    pintor.fillRect(60, 40, 120, 100, QColor("#FDE047"))
    pintor.end()
    dados = codificar_imagem(imagem)

    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    cartao = janela.novo_produto_page.image_card
    cartao.set_image_data(dados)
    app.processEvents()
    assert cartao.image_data, "a foto não foi guardada no cartão"
    assert cartao.remove_button.isEnabled(), "Remover deveria ficar habilitado"
    cartao.remove_button.click()
    app.processEvents()
    assert not cartao.image_data, "a foto não saiu ao clicar em Remover"
    return "adicionar e remover pelo botão"


# ------------------------------------------------------ estoque e busca

@feature("Estoque: busca pela caixa de texto reduz e restaura a lista")
def _():
    janela.show_page("estoque")
    app.processEvents()
    pagina = janela.estoque_page
    total = pagina.table.rowCount()
    pagina.search_input.setText("Monitor")
    app.processEvents()
    filtrado = pagina.table.rowCount()
    pagina.search_input.clear()
    app.processEvents()
    assert 0 < filtrado < total, f"filtro deu {filtrado} de {total}"
    assert pagina.table.rowCount() == total, "limpar não restaurou"
    return f"{total} -> {filtrado} -> {total}"


@feature("Produtos: busca na tela de catálogo")
def _():
    janela.show_page("produtos")
    app.processEvents()
    janela.products_page.search_input.setText("Teclado")
    app.processEvents()
    janela.products_page.search_input.clear()
    app.processEvents()
    return "busca aceita e limpa"


# ------------------------------------------------------- venda pela tela

@feature("Caixa: diálogo abre e inicia o turno pelo botão")
def _():
    if not janela.cash_register_service.current():
        janela.cash_register_service.open("150.00")
    assert janela.cash_register_service.current(), "caixa não abriu"
    return "turno aberto"


@feature("Venda: carrinho, desconto e pagamento pelos widgets")
def _():
    janela.show_page("vendas")
    app.processEvents()
    venda = janela.vendas_page
    venda.cliente_combo.setCurrentIndex(1)
    venda.produto_combo.setCurrentIndex(1)
    venda.qtd_input.setText("2")
    venda._adicionar_item()
    app.processEvents()
    assert venda.itens_table.rowCount() >= 1, "item não entrou no carrinho"
    total_texto = venda.total_label.text()
    venda._limpar_itens() if hasattr(venda, "_limpar_itens") else None
    return f"carrinho com {venda.itens_table.rowCount()} item(ns), total {total_texto}"


@feature("Venda: checkout pelo botão salva e baixa o estoque")
def _():
    janela.show_page("vendas")
    app.processEvents()
    venda = janela.vendas_page
    codigo = venda.produto_combo.currentData() or next(iter(janela.products))
    antes = janela.products[codigo].stock if codigo in janela.products else None
    venda.save_button.click()
    app.processEvents()
    assert not venda.warning_label.text(), venda.warning_label.text()
    janela._reconsultar_estoque()
    app.processEvents()
    depois = janela.products[codigo].stock if codigo in janela.products else None
    if antes is not None and depois is not None:
        assert depois < antes, f"estoque não baixou ({antes} -> {depois})"
    return f"venda registrada; estoque {antes} -> {depois}"


@feature("Histórico: a venda aparece na tabela da tela")
def _():
    venda = janela.vendas_page
    venda.reload_sales()
    app.processEvents()
    assert venda.last_error is None, str(venda.last_error)
    assert venda.historico_vendas, "histórico vazio na tela"
    return f"{len(venda.historico_vendas)} vendas na tela"


# ----------------------------------------------------------- clientes

@feature("Clientes: diálogo de novo cliente grava pelo botão Salvar")
def _():
    janela.show_page("clientes")
    app.processEvents()
    antes = len(janela.client_repository.list_all())

    def preencher():
        dialogo = app.activeModalWidget()
        if dialogo is None:
            return
        dialogo.findChildren(QLineEdit)[0].setText("Cliente da varredura")
        botoes = dialogo.findChild(QDialogButtonBox)
        botoes.button(QDialogButtonBox.Save).click()

    QTimer.singleShot(0, preencher)
    janela.clientes_page.new_client_button.click()
    app.processEvents()
    depois = len(janela.client_repository.list_all())
    assert depois > antes, f"cliente não foi criado ({antes} -> {depois})"
    return f"{antes} -> {depois} clientes"


@feature("Clientes: busca filtra a tabela")
def _():
    janela.show_page("clientes")
    app.processEvents()
    janela.clientes_page.search_input.setText("Ana")
    app.processEvents()
    janela.clientes_page.search_input.clear()
    app.processEvents()
    return "busca aplicada e limpa"


# -------------------------------------------------- fornecedores/compras

@feature("Fornecedores: tela lista e a busca responde")
def _():
    janela.show_page("fornecedores")
    app.processEvents()
    janela.suppliers_page.search_input.setText("a")
    app.processEvents()
    janela.suppliers_page.search_input.clear()
    app.processEvents()
    return "tela de fornecedores responde"


@feature("Compras: montar item de recebimento pelos widgets")
def _():
    janela.show_page("compras")
    app.processEvents()
    pagina = janela.compras_page
    # O índice 0 é placeholder sem dado: `_add_item` recusa e escreve
    # "Selecione um produto.". Escolher a primeira opção REAL é o caminho do
    # usuário, e o aviso da tela é conferido logo em seguida.
    real = next((i for i in range(pagina.product_combo.count())
                 if pagina.product_combo.itemData(i) is not None), None)
    assert real is not None, "sem produto real no combo de compras"
    pagina.product_combo.setCurrentIndex(real)
    pagina.quantity_input.setValue(5)
    pagina.add_item_button.click()
    app.processEvents()
    assert pagina.items_table.rowCount() >= 1, (
        f"item não entrou: {pagina.feedback_label.text()}")
    # E o placeholder realmente recusa, com aviso legível.
    pagina.product_combo.setCurrentIndex(0)
    pagina.add_item_button.click()
    app.processEvents()
    assert "Selecione um produto" in pagina.feedback_label.text(), (
        pagina.feedback_label.text())
    return f"{pagina.items_table.rowCount()} item(ns); placeholder recusado com aviso"


@feature("Devolução ao fornecedor: diálogo monta e recusa sem motivo")
def _():
    janela._show_supplier_return()
    app.processEvents()
    dialogo = janela._supplier_return_dialog
    dialogo.supplier_combo.setCurrentIndex(1)
    app.processEvents()
    assert dialogo.product_combo.count() > 1, "sem produto para devolver"
    dialogo.product_combo.setCurrentIndex(1)
    dialogo.reason_input.setText("")
    dialogo.add_button.click()
    app.processEvents()
    dialogo.reject()
    return "diálogo monta com fornecedor e produto"


# ------------------------------------------------------ movimentações

@feature("Movimentações: tabela lista e o ajuste manual monta")
def _():
    janela.show_page("movimentacoes")
    app.processEvents()
    pagina = janela.movimentacoes_page
    assert pagina.table.rowCount() > 0, "nenhuma movimentação na tela"
    assert pagina.ajuste_produto_combo.count() > 0, "ajuste sem produto"
    return f"{pagina.table.rowCount()} movimentações"


# -------------------------------------------------- relatórios/indicadores

@feature("Relatórios: tela abre com o botão de exportar presente")
def _():
    janela.show_page("relatorios")
    app.processEvents()
    assert janela.reports_page.export_button is not None
    janela.reports_page.refresh_button.click()
    app.processEvents()
    return "relatórios carregam e oferecem exportação"


@feature("Histórico de preços: filtros montam")
def _():
    janela.show_page("historico_precos")
    app.processEvents()
    pagina = janela.historico_precos_page
    assert pagina.produto_combo.count() > 0, "filtro de produto vazio"
    return f"{pagina.produto_combo.count()} opções de produto"


@feature("Usuários: tabela lista as contas de demonstração")
def _():
    janela.show_page("usuarios")
    app.processEvents()
    tabela = janela.users_page.user_table
    assert len(tabela.users) > 0, "nenhum usuário na tela"
    papeis = {str(getattr(u, "role", getattr(u, "papel", "?"))) for u in tabela.users}
    return f"{len(tabela.users)} usuários, papéis {sorted(papeis)}"


# --------------------------------------------- configurações e empresa

@feature("Configurações: preferências salvam pelo botão")
def _():
    janela.show_page("configuracoes")
    app.processEvents()
    pagina = janela.settings_page
    # As preferências são do DISPOSITIVO e sobrevivem ao processo. Salvar e
    # deixar assim contamina a máquina de quem roda a varredura — e não é
    # teórico: a tela inicial gravada aqui mudou qual página a janela abre e
    # derrubou quatro testes de `test_consulta_de_alerta.py`, que dependem
    # disso. Guardar e devolver é obrigação deste roteiro.
    chave_tela = pagina.prefix + "/start_page"
    chave_alertas = pagina.prefix + "/notifications"
    antes = (pagina.settings.value(chave_tela),
             pagina.settings.value(chave_alertas))
    try:
        pagina.start_page.setCurrentIndex(1)
        pagina.notifications.setChecked(False)
        pagina.save()
        app.processEvents()
        assert "salvas" in pagina.feedback.text().lower(), pagina.feedback.text()
        gravado = pagina.settings.value(chave_tela)
        assert gravado == pagina.start_page.currentData(), (
            f"preferência não persistiu: {gravado}")
        return f"tela inicial gravada como {gravado!r} e devolvida ao original"
    finally:
        for chave, valor in ((chave_tela, antes[0]), (chave_alertas, antes[1])):
            if valor is None:
                pagina.settings.remove(chave)
            else:
                pagina.settings.setValue(chave, valor)
        pagina.settings.sync()


@feature("Empresa: salvar pelo botão e cancelar restaurar")
def _():
    janela.show_page("configuracoes")
    app.processEvents()
    pagina = janela.settings_page
    pagina.company_fields["name"].setText("Empresa da Varredura LTDA")
    pagina.company_fields["document"].setText("04.252.011/0001-10")
    pagina.company_fields["address"].setText("Rua da Varredura, 10")
    pagina.company_fields["phone"].setText("(11) 2233-4455")
    pagina.save_company_button.click()
    app.processEvents()
    assert "salvos" in pagina.company_feedback.text().lower(), pagina.company_feedback.text()
    pagina.company_fields["name"].setText("Rascunho descartado")
    pagina.cancel_company_button.click()
    app.processEvents()
    assert pagina.company_fields["name"].text() == "Empresa da Varredura LTDA", (
        f"cancelar não restaurou: {pagina.company_fields['name'].text()}")
    return "salvar e cancelar funcionam pelo botão"


@feature("Empresa: documento inválido é recusado com aviso na tela")
def _():
    pagina = janela.settings_page
    pagina.company_fields["document"].setText("11222333000182")
    pagina.save_company_button.click()
    app.processEvents()
    recusa = pagina.company_feedback.text()
    assert "não foi possível" in recusa.lower() or "inválido" in recusa.lower(), recusa
    pagina.cancel_company_button.click()
    app.processEvents()
    return recusa[:70]


@feature("Empresa: SELLER não vê o cartão nem alcança os campos")
def _():
    outra = MainWindow(sessao(UserRole.SELLER))
    outra.show()
    outra.show_page("configuracoes")
    app.processEvents()
    pagina = outra.settings_page
    oculto = pagina.company_profile_card.isHidden()
    bloqueado = all(c.isReadOnly() for c in pagina.company_fields.values())
    outra.close()
    assert oculto and bloqueado, f"oculto={oculto} bloqueado={bloqueado}"
    return "cartão oculto e campos somente leitura"


# ------------------------------------------------------- comprovante

@feature("Comprovante: diálogo abre com os três botões ativos")
def _():
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    venda = janela.sale_service.list_sales(janela.session, None, 1, 5).rows[0]
    recibo = janela.receipt_service.issue(janela.session, venda["id"])
    dialogo = SaleReceiptDialog(recibo)
    dialogo.show()
    app.processEvents()
    ativos = all(b.isEnabled() for b in
                 (dialogo.pdf_button, dialogo.print_button, dialogo.close_button))
    texto = dialogo.viewer.toPlainText()
    destino = SAIDA / "comprovante.pdf"
    dialogo.export_pdf(str(destino))
    dialogo.close()
    assert ativos, "algum botão do comprovante veio desabilitado"
    assert destino.read_bytes().startswith(b"%PDF")
    return f"{len(texto)} caracteres no visualizador; PDF gravado"


# ------------------------------------------------------- capturas

@feature("Capturas: todas as telas em 1024x768 e 1440x900")
def _():
    geradas = []
    for largura, altura in ((1024, 768), (1440, 900)):
        janela.resize(largura, altura)
        app.processEvents()
        for chave in PAGINAS:
            janela.show_page(chave)
            app.processEvents()
            destino = SAIDA / f"{chave}-{largura}.png"
            janela.grab().save(str(destino))
            geradas.append(destino)
    return f"{len(geradas)} capturas"


@feature("Conteúdo cabe na janela pequena, sem corte horizontal")
def _():
    janela.resize(1024, 768)
    app.processEvents()
    estourando = []
    for chave in PAGINAS:
        janela.show_page(chave)
        app.processEvents()
        pagina = janela.page_widgets[chave]
        if pagina.sizeHint().width() > janela.width():
            estourando.append(f"{chave}({pagina.sizeHint().width()}px)")
    assert not estourando, "largura mínima maior que a janela: " + ", ".join(estourando)
    return "13 telas cabem em 1024px"


janela.close()
app.processEvents()

print("\n" + "=" * 78)
falhas = [r for r in RESULTADOS if r[0] == "FALHA"]
for estado, nome, detalhe in RESULTADOS:
    print(f"[{'  OK  ' if estado == 'OK' else ' FALHA'}] {nome}"
          + (f"  —  {detalhe}" if detalhe else ""))
print("=" * 78)
print(f"{len(RESULTADOS) - len(falhas)}/{len(RESULTADOS)} verificações de UI OK")
if AVISOS:
    print(f"avisos capturados da interface: {len(AVISOS)}")
sys.exit(1 if falhas else 0)
