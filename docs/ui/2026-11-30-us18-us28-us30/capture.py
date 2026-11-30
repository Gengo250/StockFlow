import sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.update(QT_QPA_PLATFORM='offscreen', STOCKFLOW_BACKEND='demo', QT_STYLE_OVERRIDE='Fusion', QT_QPA_PLATFORMTHEME='')
from PySide6.QtWidgets import QApplication, QScrollArea
from PySide6.QtGui import QImage, QPainter, QColor
from stockflow.presentation.windows.main_window import MainWindow
from stockflow.presentation.demo_accounts import conta_admin
from stockflow.presentation.widgets.product_form import ProductImageCard
from dataclasses import replace
app=QApplication([])
out=Path(__file__).resolve().parent
image=QImage(320,240,QImage.Format_RGB32); image.fill(QColor('#dbeafe'))
painter=QPainter(image); painter.fillRect(90,45,140,150,QColor('#2563eb'));painter.end()
image.save('/tmp/stockflow-test-photo.png')
card=ProductImageCard();card.load_image('/tmp/stockflow-test-photo.png')
w=MainWindow(conta_admin().session())
w.products['PRD-009']=replace(w.products['PRD-009'],image_data=card.image_data)
w._refresh_product_views('PRD-009')
for width,height in [(1024,768),(1440,900)]:
 w.resize(width,height); w.show();app.processEvents()
 for page in ['produtos','estoque','vendas','compras']:
  w.show_page(page);app.processEvents()
  if page=='vendas':
   v=w.vendas_page
   v.cliente_combo.setCurrentIndex(1);v.produto_combo.setCurrentIndex(1);v.qtd_input.setText('1');v._adicionar_item()
   v.valor_pago_input.setText('10,00');v._adicionar_pagamento();app.processEvents()
   for scroll in v.findChildren(QScrollArea):
    if scroll.widget().isAncestorOf(v.pagamentos_table):
     scroll.ensureWidgetVisible(v.pagamentos_table);app.processEvents()
  w.grab().save(str(out/f'{page}-{width}.png'))
 w._show_product_details('PRD-009');app.processEvents();w.grab().save(str(out/f'detalhes-{width}.png'))
 w._show_supplier_return();app.processEvents()
 d=w._supplier_return_dialog;d.supplier_combo.setCurrentIndex(1);d.product_combo.setCurrentIndex(d.product_combo.findData('PRD-009'));d.reason_input.setText('Produto avariado');d.add_button.click();app.processEvents()
 d.grab().save(str(out/f'devolucao-{width}.png'));d.reject()
w.close();card.close()
print('Capturas geradas',out)
