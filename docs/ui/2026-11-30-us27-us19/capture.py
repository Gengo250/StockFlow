"""Capturas da US27 (cadastro da empresa) e do comprovante paginado da US19.

Offscreen, estilo Fusion e dados de demonstração, como as capturas de 30/11.
A logomarca é uma figura geométrica gerada aqui mesmo: usar a marca de uma
empresa real numa captura de demonstração seria atribuir o documento a ela.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(QT_QPA_PLATFORM='offscreen', STOCKFLOW_BACKEND='demo',
                  QT_STYLE_OVERRIDE='Fusion', QT_QPA_PLATFORMTHEME='')

from PySide6.QtWidgets import QApplication, QScrollArea
from PySide6.QtGui import QColor, QImage, QPainter

from stockflow.presentation.demo_accounts import conta_admin
from stockflow.presentation.widgets.image_upload import codificar_imagem
from stockflow.presentation.widgets.sale_receipt_dialog import SaleReceiptDialog
from stockflow.presentation.windows.main_window import MainWindow

app = QApplication([])


def mostrar_cartao_da_empresa(janela):
    """Rola Configurações até o cartão da empresa.

    Sem isto a captura mostra só o topo da página e o cartão — que é o objeto
    da história — fica fora do quadro."""
    pagina = janela.settings_page
    for scroll in pagina.findChildren(QScrollArea):
        if scroll.widget() and scroll.widget().isAncestorOf(pagina.company_profile_card):
            scroll.ensureWidgetVisible(pagina.company_profile_card, 0, 0)
            app.processEvents()
out = Path(__file__).resolve().parent

logo = QImage(256, 256, QImage.Format_RGB32)
logo.fill(QColor('#0F172A'))
painter = QPainter(logo)
painter.fillRect(48, 48, 160, 160, QColor('#38BDF8'))
painter.fillRect(96, 96, 64, 64, QColor('#0F172A'))
painter.end()
LOGO = codificar_imagem(logo)

janela = MainWindow(conta_admin().session())
janela.show_page('configuracoes')
pagina = janela.settings_page
app.processEvents()

venda = janela.sale_service.list_sales(janela.session, None, 1, 5).rows[0]['id']
antes = janela.receipt_service.issue(janela.session, venda)

for largura, altura in ((1024, 768), (1440, 900)):
    janela.resize(largura, altura)
    janela.show()
    janela.show_page('configuracoes')
    app.processEvents()
    mostrar_cartao_da_empresa(janela)
    janela.grab().save(str(out / f'configuracoes-{largura}.png'))

# Comprovante ANTES da alteração do cadastro.
dialogo = SaleReceiptDialog(antes)
dialogo.resize(900, 760)
dialogo.show()
app.processEvents()
dialogo.grab().save(str(out / 'comprovante-antes.png'))
dialogo.export_pdf(str(out / 'comprovante-antes.pdf'))
dialogo.close()

# Altera o cadastro pela PRÓPRIA tela, como o usuário faria.
pagina.company_fields['name'].setText('StockFlow Distribuidora LTDA')
pagina.company_fields['document'].setText('04.252.011/0001-10')
pagina.company_fields['address'].setText('Av. das Nações, 2200 — Jardim, Campinas/SP')
pagina.company_fields['phone'].setText('(19) 3344-5566')
pagina.set_company_logo(LOGO)
pagina.save_company_button.click()
app.processEvents()
print('feedback:', pagina.company_feedback.text())

for largura, altura in ((1024, 768), (1440, 900)):
    janela.resize(largura, altura)
    app.processEvents()
    mostrar_cartao_da_empresa(janela)
    janela.grab().save(str(out / f'configuracoes-salvo-{largura}.png'))

# Reemissão do MESMO comprovante: tem de continuar com o emitente antigo.
reemissao = janela.receipt_service.issue(janela.session, venda)
dialogo = SaleReceiptDialog(reemissao)
dialogo.resize(900, 760)
dialogo.show()
app.processEvents()
dialogo.grab().save(str(out / 'comprovante-reemissao.png'))
dialogo.export_pdf(str(out / 'comprovante-reemissao.pdf'))
dialogo.close()

# Venda nova depois da alteração: sai com o cadastro novo e a logomarca.
from stockflow.application.dto.sale_item import SaleItemInput

janela.cash_register_service.open('100.00')
cliente = janela.client_repository.list_all()[0]
produto = next(iter(janela.products.values()))
nova = janela.sale_service.register_multiple(
    janela.session, cliente.client_id,
    (SaleItemInput(product_code=produto.code, quantity=2),),
    payment_method='PIX',
)
dialogo = SaleReceiptDialog(janela.receipt_service.issue(janela.session, nova['id']))
dialogo.resize(900, 760)
dialogo.show()
app.processEvents()
dialogo.grab().save(str(out / 'comprovante-cadastro-novo.png'))
dialogo.export_pdf(str(out / 'comprovante-cadastro-novo.pdf'))
dialogo.close()

# Comprovante longo: prova visual da paginação corrigida da US19.
from stockflow.domain.sale_receipt import build_sale_receipt

modelo = janela.sale_service.get_sale(janela.session, venda)
itens = [
    dict(product_code=f'ITEM-{i:03}',
         product_name=f'Produto {i:03} com descrição longa para forçar a quebra de página',
         quantity=1, unit_price='30.00', subtotal='30.00',
         discount_amount='0.00', final_subtotal='30.00')
    for i in range(1, 41)
]
longo = dict(modelo) | dict(items=itens, total='1200.00', original_total='1200.00',
                            discount='0.00', payments=[], change_total='0.00')
dialogo = SaleReceiptDialog(build_sale_receipt(longo, antes.company))
dialogo.resize(900, 760)
dialogo.show()
app.processEvents()
dialogo.grab().save(str(out / 'comprovante-longo.png'))
dialogo.export_pdf(str(out / 'comprovante-longo.pdf'))
dialogo.close()

janela.close()
print('Capturas geradas em', out)
