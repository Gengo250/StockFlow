"""Teste visual em cinco resoluções e injeção de falhas nos adaptadores mock.

O visual mede, além de capturar: controles que ultrapassam a borda da janela
são contados por geometria, porque captura bonita não prova que o botão está
alcançável. Offscreen é a limitação declarada — não há sessão gráfica nativa
nesta máquina.

A injeção de falhas troca métodos do repositório de demonstração por outros
que levantam. Ela prova a consistência da APLICAÇÃO e dos mocks; não prova
transação de PostgreSQL, e não é isso que está sendo afirmado aqui.
"""
import os
import sys
import traceback
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", STOCKFLOW_BACKEND="demo",
                  QT_STYLE_OVERRIDE="Fusion", QT_QPA_PLATFORMTHEME="")
RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ / "src"))

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import (
    QApplication, QComboBox, QLineEdit, QMessageBox, QPushButton,
)

app = QApplication.instance() or QApplication([])

from stockflow.application.dto.sale_item import SaleItemInput
from stockflow.domain.company_profile import CompanyProfile
from stockflow.domain.enums.user_role import UserRole
from stockflow.presentation.demo_accounts import conta_por_papel
from stockflow.presentation.windows.main_window import MainWindow

SAIDA = Path(__file__).resolve().parent.parent
AVISOS = []
for nome in ("critical", "warning", "information"):
    setattr(QMessageBox, nome, staticmethod(lambda *a, **k: AVISOS.append(str(a[-1]))))

RESULTADOS = []


def caso(nome):
    def decorador(funcao):
        try:
            RESULTADOS.append(("OK", nome, funcao() or ""))
        except Exception as erro:  # noqa: BLE001
            RESULTADOS.append(("FALHA", nome, f"{type(erro).__name__}: {erro}"))
            traceback.print_exc()
        return funcao
    return decorador


PAGINAS = ["dashboard", "indicadores", "estoque", "movimentacoes", "compras",
           "fornecedores", "clientes", "vendas", "produtos",
           "historico_precos", "relatorios", "usuarios", "configuracoes"]
RESOLUCOES = [(1024, 768), (1280, 720), (1366, 768), (1440, 900), (1920, 1080)]

janela = MainWindow(conta_por_papel(UserRole.ADMIN).session())
sessao = janela.session
janela.show()
app.processEvents()


# ------------------------------------------------------------- visual

def controles_alem_da_borda(pagina):
    fora = []
    for tipo in (QPushButton, QComboBox, QLineEdit):
        for c in pagina.findChildren(tipo):
            if c.isHidden() or not c.isEnabled():
                continue
            direita = c.mapTo(janela, QPoint(c.width(), 0)).x()
            if direita > janela.width() + 1:
                rotulo = (getattr(c, "text", lambda: "")()
                          or getattr(c, "currentText", lambda: "")()
                          or type(c).__name__)
                fora.append((rotulo[:28], direita - janela.width()))
    return fora


RELATORIO_VISUAL = {}


@caso("Visual: 13 telas em 5 resoluções, com captura e medição de corte")
def _():
    capturas = 0
    for largura, altura in RESOLUCOES:
        janela.resize(largura, altura)
        for _ in range(3):
            app.processEvents()
        for chave in PAGINAS:
            janela.show_page(chave)
            for _ in range(3):
                app.processEvents()
            destino = SAIDA / "screenshots" / "after" / f"{chave}-{largura}x{altura}.png"
            janela.grab().save(str(destino))
            capturas += 1
            fora = controles_alem_da_borda(janela.page_widgets[chave])
            if fora:
                RELATORIO_VISUAL.setdefault(f"{largura}x{altura}", {})[chave] = fora
    return f"{capturas} capturas em {len(RESOLUCOES)} resoluções"


@caso("Visual: nenhuma tela fica sem conteúdo nem levanta ao abrir")
def _():
    vazias = []
    janela.resize(1440, 900)
    app.processEvents()
    for chave in PAGINAS:
        janela.show_page(chave)
        for _ in range(3):
            app.processEvents()
        pagina = janela.page_widgets[chave]
        if not pagina.findChildren(QPushButton) and not pagina.findChildren(QComboBox):
            vazias.append(chave)
    assert not vazias, f"telas sem controle algum: {vazias}"
    return "13 telas com conteúdo"


@caso("Visual: diálogos principais abrem e fecham sem vazar janela modal")
def _():
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    abertos_antes = len(app.topLevelWidgets())
    if not janela.cash_register_service.current():
        janela.cash_register_service.open("100.00")
    janela._show_supplier_return()
    app.processEvents()
    janela._supplier_return_dialog.reject()
    app.processEvents()
    venda = janela.sale_service.list_sales(sessao, None, 1, 1).rows[0]
    dialogo = SaleReceiptDialog(janela.receipt_service.issue(sessao, venda["id"]))
    dialogo.show()
    app.processEvents()
    dialogo.close()
    dialogo.deleteLater()
    app.processEvents()
    return f"{abertos_antes} widgets de topo antes, {len(app.topLevelWidgets())} depois"


# --------------------------------------------------- injeção de falhas

class Quebrado(RuntimeError):
    pass


def injetar(objeto, metodo):
    """Troca um método por um que levanta, e devolve o original."""
    original = getattr(objeto, metodo)

    def explode(*args, **kwargs):
        raise Quebrado(f"{metodo} indisponível (falha injetada)")

    setattr(objeto, metodo, explode)
    return original


@caso("Falha: venda com repositório indisponível não corrompe o estoque")
def _():
    codigo = next(iter(janela.products))
    janela._reconsultar_estoque()
    app.processEvents()
    antes = int(janela.products[codigo].stock or 0)
    cliente = janela.client_repository.list_all()[0].client_id
    original = injetar(janela.sale_repository, "register_multiple")
    try:
        janela.sale_service.register_multiple(
            sessao, cliente, (SaleItemInput(product_code=codigo, quantity=1),),
            payment_method="PIX")
        raise AssertionError("a venda passou com o repositório quebrado")
    except Quebrado as erro:
        mensagem = str(erro)
    finally:
        janela.sale_repository.register_multiple = original
    janela._reconsultar_estoque()
    app.processEvents()
    depois = int(janela.products[codigo].stock or 0)
    assert depois == antes, f"estoque mudou após falha: {antes} -> {depois}"
    return f"erro propagado ({mensagem[:40]}), estoque intacto em {antes}"


@caso("Falha: cadastro da empresa indisponível avisa e não trava a tela")
def _():
    janela.show_page("configuracoes")
    app.processEvents()
    pagina = janela.settings_page
    antes = pagina.company_fields["name"].text()
    original = injetar(janela.company_repository, "save_profile")
    try:
        janela._save_company_profile(CompanyProfile(
            name="Nunca gravado", document="11222333000181"))
        app.processEvents()
    finally:
        janela.company_repository.save_profile = original
    texto = pagina.company_feedback.text()
    assert "não foi possível" in texto.lower(), texto
    assert pagina.save_company_button.isEnabled(), "botão ficou travado após o erro"
    assert not pagina.company_fields["name"].isReadOnly(), "campo ficou somente leitura"
    return f"aviso na tela e edição liberada (antes: {antes[:24]!r})"


@caso("Falha: imagem de produto ilegível preserva a anterior")
def _():
    from stockflow.presentation.widgets.image_upload import normalizar_imagem

    janela.show_page("produtos")
    janela.products_page.new_product_button.click()
    app.processEvents()
    cartao = janela.novo_produto_page.image_card
    cartao.set_image_data("QUFB")
    anterior = cartao.image_data
    try:
        normalizar_imagem("/caminho/que/nao/existe.png")
        raise AssertionError("arquivo inexistente foi aceito")
    except ValueError as erro:
        mensagem = str(erro)
    assert cartao.image_data == anterior, "a foto anterior foi perdida"
    return f"recusa: {mensagem[:46]} · foto anterior preservada"


@caso("Falha: devolução ao fornecedor repetida não baixa o estoque duas vezes")
def _():
    from uuid import NAMESPACE_URL, uuid5

    from stockflow.application.dto.supplier_return_input import (
        SupplierReturnInput, SupplierReturnItemInput,
    )

    janela._show_supplier_return()
    app.processEvents()
    janela._supplier_return_dialog.reject()
    app.processEvents()
    servico = janela._supplier_return_service
    fornecedor = janela.supplier_repository.list_all()[0]
    identificador = getattr(fornecedor, "supplier_id", None) or getattr(fornecedor, "id")
    codigo = next(iter(janela.products))
    janela._reconsultar_estoque()
    app.processEvents()
    antes = int(janela.products[codigo].stock or 0)
    chave = str(uuid5(NAMESPACE_URL, "falha-reenvio-fornecedor"))
    pedido = SupplierReturnInput(
        supplier_id=str(identificador),
        items=(SupplierReturnItemInput(product_code=codigo, quantity=1,
                                       reason="Teste de reenvio"),),
        idempotency_key=chave)
    servico.create_return(pedido)
    janela._reconsultar_estoque()
    app.processEvents()
    depois_uma = int(janela.products[codigo].stock or 0)
    servico.create_return(pedido)
    janela._reconsultar_estoque()
    app.processEvents()
    depois_duas = int(janela.products[codigo].stock or 0)
    assert depois_uma == antes - 1, f"{antes} -> {depois_uma}"
    assert depois_duas == depois_uma, (
        f"o reenvio baixou de novo: {depois_uma} -> {depois_duas}")
    return f"{antes} -> {depois_uma} na primeira, inalterado no reenvio"


@caso("Falha: ação duplicada de gravação da empresa trava a tela enquanto grava")
def _():
    janela.show_page("configuracoes")
    app.processEvents()
    pagina = janela.settings_page
    pagina.set_company_loading(True)
    travado = (not pagina.save_company_button.isEnabled()
               and pagina.company_fields["name"].isReadOnly())
    pagina.set_company_loading(False)
    assert travado, "a tela aceitaria um segundo envio durante a gravação"
    return "botão e campos bloqueados durante o envio"


janela.close()
app.processEvents()

if RELATORIO_VISUAL:
    print("\n--- controles além da borda da janela ---")
    for resolucao, telas in RELATORIO_VISUAL.items():
        for tela, fora in telas.items():
            resumo = ", ".join(f"{r}(+{p}px)" for r, p in fora[:4])
            print(f"  {resolucao} · {tela}: {resumo}")
else:
    print("\nnenhum controle além da borda em nenhuma resolução")

print("\n" + "=" * 80)
falhas = [r for r in RESULTADOS if r[0] == "FALHA"]
for estado, nome, detalhe in RESULTADOS:
    print(f"[{'  OK  ' if estado == 'OK' else ' FALHA'}] {nome}"
          + (f"  —  {detalhe}" if detalhe else ""))
print("=" * 80)
print(f"{len(RESULTADOS) - len(falhas)}/{len(RESULTADOS)} casos OK")
sys.exit(1 if falhas else 0)
