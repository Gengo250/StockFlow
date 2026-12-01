"""O Dashboard precisa renderizar a reposição de um catálogo grande (US31).

Defeito que originou este teste: `QHeaderView.ResizeToContents` no cabeçalho
da tabela faz o Qt recalcular a largura das colunas sobre TODAS as linhas a
cada `setItem`. Com ~1000 sugestões isso vira custo quadrático e a tela
congelava por mais de trinta segundos a cada reabertura — a primeira abertura
escapava só porque a tabela ainda estava vazia quando a página apareceu.

O limite abaixo é generoso de propósito. Medido nesta máquina: 36 s antes da
correção e menos de 0,2 s depois. Um teto de 5 s está a duas ordens de
grandeza do defeito e a uma ordem do comportamento correto, então ele acusa a
volta do problema sem depender da carga da máquina.
"""
import time

import pytest

from stockflow.domain.replenishment import Replenishment
from stockflow.presentation.pages.dashboard import DashboardPage

LIMITE_DE_SEGUNDOS = 5.0
LINHAS = 1000


class _Vazio:
    def list_all(self):
        return ()


@pytest.fixture
def dashboard(qapp):
    pagina = DashboardPage(products=_Vazio(), sales=_Vazio(), clients=_Vazio())
    # Mostrar é parte do caso, não cerimônia: com a tabela fora da tela o Qt
    # adia o trabalho de layout e `setItem` fica barato. O congelamento só
    # aparece quando o cabeçalho precisa medir de verdade, que é a situação do
    # usuário olhando o Dashboard.
    pagina.resize(1200, 800)
    pagina.show()
    qapp.processEvents()
    yield pagina
    pagina.close()


def _sugestoes(quantidade):
    return [
        Replenishment(
            code=f"PRD-{i:05}", name=f"Produto de catálogo grande {i}",
            status="Crítico" if i % 2 else "Baixo",
            stock=0, minimum=10, target=12, quantity=12,
        )
        for i in range(quantidade)
    ]


@pytest.fixture
def janela_com_catalogo_grande(qapp):
    """Janela real com catálogo inflado — é onde o congelamento acontece.

    A página isolada NÃO reproduz: fora da cadeia de layout da janela, o Qt
    adia a medição e `setItem` fica barato. Medido com o profiler na janela
    real: 36,7 s dos 36,8 s dentro de `QTableWidget.setItem`, em 4004
    chamadas.
    """
    from dataclasses import replace

    from stockflow.domain.enums.user_role import UserRole
    from stockflow.presentation.demo_accounts import conta_por_papel
    from stockflow.presentation.windows.main_window import MainWindow

    janela = MainWindow(conta_por_papel(UserRole.ADMIN).session())
    janela.resize(1440, 900)
    janela.show()
    qapp.processEvents()

    modelos = list(janela.products.values())
    indice = 0
    while len(janela.products) < LINHAS:
        indice += 1
        modelo = modelos[indice % len(modelos)]
        codigo = f"PERF-{indice:05}"
        janela.products[codigo] = replace(
            modelo, code=codigo, name=f"{modelo.name} #{indice}")
    janela._reconsultar_estoque()
    qapp.processEvents()
    yield janela
    janela.close()


def test_reabrir_o_dashboard_com_catalogo_grande_nao_congela(
    janela_com_catalogo_grande, qapp
):
    janela = janela_com_catalogo_grande
    # A primeira abertura escapava do defeito porque a tabela ainda estava
    # vazia quando a página apareceu; o congelamento é na REABERTURA.
    janela.show_page("dashboard")
    qapp.processEvents()
    janela.show_page("estoque")
    qapp.processEvents()

    inicio = time.perf_counter()
    janela.show_page("dashboard")
    qapp.processEvents()
    decorrido = time.perf_counter() - inicio

    assert janela.dashboard_page.table.rowCount() > 0, (
        "o cenário precisa de sugestões de reposição para medir alguma coisa")
    assert decorrido < LIMITE_DE_SEGUNDOS, (
        f"reabrir o Dashboard levou {decorrido:.1f}s com {len(janela.products)} "
        f"produtos; o limite é {LIMITE_DE_SEGUNDOS}s. Confira se o cabeçalho "
        f"voltou a redimensionar por conteúdo durante o preenchimento."
    )


def test_todas_as_linhas_chegam_a_tabela_com_o_conteudo_certo(dashboard):
    """A correção não pode ganhar tempo deixando de desenhar linha.

    Sem esta conferência, apagar o preenchimento passaria no teste de tempo.
    """
    dashboard.suggestions = _sugestoes(50)
    dashboard._loaded = True
    dashboard._render_suggestions()

    assert dashboard.table.rowCount() == 50
    assert dashboard.table.item(0, 0).text() == "PRD-00000"
    assert dashboard.table.item(49, 0).text() == "PRD-00049"
    assert dashboard.table.item(49, 1).text() == "Produto de catálogo grande 49"
    assert dashboard.table.item(0, 6).text() == "12"


def test_colunas_continuam_dimensionadas_depois_do_preenchimento(dashboard):
    """O ganho vem de adiar o cálculo, não de abandoná-lo."""
    from PySide6.QtWidgets import QHeaderView

    dashboard.suggestions = _sugestoes(20)
    dashboard._loaded = True
    dashboard._render_suggestions()

    cabecalho = dashboard.table.horizontalHeader()
    assert cabecalho.sectionResizeMode(1) == QHeaderView.Stretch
    assert cabecalho.sectionSize(0) > 0
