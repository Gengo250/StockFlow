"""Medições de desempenho do modo mock com volumes crescentes.

Sem meta de desempenho inventada: o roteiro mede e relata. O que importa aqui
é a FORMA da curva — se dobrar o catálogo dobra o tempo ou faz explodir — e se
navegar repetidamente acumula widgets.
"""
import gc
import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", STOCKFLOW_BACKEND="demo",
                  QT_STYLE_OVERRIDE="Fusion", QT_QPA_PLATFORMTHEME="")
RAIZ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ / "src"))

from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])

from stockflow.domain.enums.user_role import UserRole
from stockflow.presentation.demo_accounts import conta_por_papel
from stockflow.presentation.windows.main_window import MainWindow

SAIDA = Path(__file__).resolve().parent.parent
MEDIDAS = []


def rss_mb():
    try:
        with open("/proc/self/status", encoding="utf-8") as arquivo:
            for linha in arquivo:
                if linha.startswith("VmRSS:"):
                    return round(int(linha.split()[1]) / 1024, 1)
    except OSError:
        pass
    return None


def cronometrar(rotulo, funcao, repeticoes=1):
    inicio = time.perf_counter()
    for _ in range(repeticoes):
        funcao()
    decorrido = (time.perf_counter() - inicio) / repeticoes
    MEDIDAS.append({"medida": rotulo, "segundos": round(decorrido, 4),
                    "rss_mb": rss_mb()})
    print(f"{rotulo:52} {decorrido:8.4f}s   RSS {rss_mb()} MB")
    return decorrido


PAGINAS = ["dashboard", "estoque", "movimentacoes", "compras", "fornecedores",
           "clientes", "vendas", "produtos", "relatorios", "configuracoes"]


def catalogo_ampliado(base, alvo):
    """Replica o catálogo de demonstração até `alvo` produtos.

    `replace` mantém o tipo real do produto; montar dicionários soltos faria a
    medição passar por um objeto que a tela não usa.
    """
    ampliado = dict(base)
    modelos = list(base.values())
    indice = 0
    while len(ampliado) < alvo:
        modelo = modelos[indice % len(modelos)]
        indice += 1
        codigo = f"PERF-{indice:05}"
        ampliado[codigo] = replace(modelo, code=codigo,
                                   name=f"{modelo.name} #{indice}")
    return ampliado


print("=" * 86)
print("Medições de desempenho — modo mock, Qt offscreen")
print("=" * 86)

inicio_frio = time.perf_counter()
janela = MainWindow(conta_por_papel(UserRole.ADMIN).session())
janela.resize(1440, 900)
janela.show()
app.processEvents()
abertura = time.perf_counter() - inicio_frio
MEDIDAS.append({"medida": "abertura da janela (catálogo demo)",
                "segundos": round(abertura, 4), "rss_mb": rss_mb()})
print(f"{'abertura da janela (catálogo demo)':52} {abertura:8.4f}s   RSS {rss_mb()} MB")

BASE = dict(janela.products)
print(f"catálogo de demonstração: {len(BASE)} produtos\n")

for alvo in (100, 500, 1000):
    janela.products.clear()
    janela.products.update(catalogo_ampliado(BASE, alvo))
    janela._reconsultar_estoque()
    app.processEvents()

    def abrir_estoque():
        janela.show_page("estoque")
        app.processEvents()

    def buscar():
        janela.estoque_page.search_input.setText("#7")
        app.processEvents()
        janela.estoque_page.search_input.clear()
        app.processEvents()

    cronometrar(f"abrir Estoque com {alvo} produtos", abrir_estoque, 3)
    cronometrar(f"buscar no Estoque com {alvo} produtos", buscar, 3)

    def abrir_produtos():
        janela.show_page("produtos")
        app.processEvents()

    cronometrar(f"abrir Produtos com {alvo} produtos", abrir_produtos, 3)

print()


def navegar_todas():
    for chave in PAGINAS:
        janela.show_page(chave)
        app.processEvents()


cronometrar("navegar pelas 10 telas principais", navegar_todas, 3)

antes_widgets = len(app.allWidgets())
for _ in range(10):
    navegar_todas()
gc.collect()
app.processEvents()
depois_widgets = len(app.allWidgets())
MEDIDAS.append({"medida": "widgets após 10 voltas de navegação",
                "antes": antes_widgets, "depois": depois_widgets,
                "rss_mb": rss_mb()})
print(f"{'widgets Qt antes/depois de 10 voltas':52} {antes_widgets} -> {depois_widgets}"
      f"   RSS {rss_mb()} MB")


def abrir_fechar_comprovante():
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    venda = janela.sale_service.list_sales(janela.session, None, 1, 1).rows[0]
    dialogo = SaleReceiptDialog(janela.receipt_service.issue(janela.session, venda["id"]))
    dialogo.show()
    app.processEvents()
    dialogo.close()
    dialogo.deleteLater()
    app.processEvents()


antes_dialogo = len(app.allWidgets())
cronometrar("abrir e fechar o comprovante", abrir_fechar_comprovante, 10)
gc.collect()
app.processEvents()
depois_dialogo = len(app.allWidgets())
MEDIDAS.append({"medida": "widgets após 10 aberturas do comprovante",
                "antes": antes_dialogo, "depois": depois_dialogo,
                "rss_mb": rss_mb()})
print(f"{'widgets Qt antes/depois de 10 comprovantes':52} {antes_dialogo} -> {depois_dialogo}"
      f"   RSS {rss_mb()} MB")


def gerar_pdf():
    from stockflow.domain.sale_receipt import build_sale_receipt
    from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog

    base = janela.sale_service.get_sale(
        janela.session,
        janela.sale_service.list_sales(janela.session, None, 1, 1).rows[0]["id"])
    itens = [dict(product_code=f"ITEM-{i:03}", product_name=f"Produto {i:03}",
                  quantity=1, unit_price="30.00", subtotal="30.00",
                  discount_amount="0.00", final_subtotal="30.00")
             for i in range(1, 41)]
    dados = dict(base) | dict(items=itens, total="1200.00",
                              original_total="1200.00", discount="0.00",
                              payments=[], change_total="0.00")
    dialogo = SaleReceiptDialog(
        build_sale_receipt(dados, janela.company_repository.get_profile()))
    dialogo.export_pdf(str(SAIDA / "performance" / "desempenho-40-itens.pdf"))
    dialogo.close()


cronometrar("gerar PDF de 40 itens", gerar_pdf, 3)


def gerar_relatorio():
    janela.show_page("relatorios")
    app.processEvents()
    janela.reports_page.refresh_button.click()
    app.processEvents()


cronometrar("abrir e atualizar Relatórios", gerar_relatorio, 3)

janela.close()
app.processEvents()

destino = SAIDA / "performance" / "medidas.json"
destino.write_text(json.dumps(MEDIDAS, indent=2, ensure_ascii=False), encoding="utf-8")
print("\nmedidas gravadas em", destino.relative_to(RAIZ))
