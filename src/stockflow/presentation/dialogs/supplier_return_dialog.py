"""Seleção e confirmação da devolução; o serviço decide a validade transacional."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView,
)
from stockflow.application.dto.supplier_return_input import (
    SupplierReturnInput, SupplierReturnItemInput, normalize_supplier_return,
)
from stockflow.domain.enums.purchase_status import PurchaseStatus
from stockflow.domain.exceptions.permission_denied import PermissionDeniedError
from stockflow.presentation.styles import design_system as ds
from stockflow.presentation.widgets.form_fields import FORM_CONTROL_QSS


class SupplierReturnDialog(QDialog):
    submit_requested = Signal(object)

    def __init__(self, products, parent=None):
        super().__init__(parent)
        self.products = products
        self._purchases = {}
        self._items = []
        self._pending = None
        self._busy = False
        self.setWindowTitle('Devolver ao fornecedor')
        self.resize(720, 650)
        self.setMinimumSize(560, 480)
        self.setObjectName('supplierReturnDialog')
        self.setStyleSheet(ds.page_qss('supplierReturnDialog') + FORM_CONTROL_QSS + ds.button_qss())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        intro = QLabel('Selecione o fornecedor e os itens. A compra de origem é opcional.\nA confirmação registra a saída do estoque; não gera reembolso financeiro.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.form = QWidget()
        fields = QFormLayout(self.form)
        self.purchase_combo = QComboBox()
        self.supplier_combo = QComboBox()
        self.product_combo = QComboBox()
        for widget, caption in ((self.purchase_combo, 'Compra de origem'), (self.supplier_combo, 'Fornecedor'), (self.product_combo, 'Produto')):
            widget.setAccessibleName(caption)
            widget.setMinimumHeight(ds.CONTROL_HEIGHT)
            widget.setMinimumWidth(0)
            widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            widget.setMinimumContentsLength(18)
            fields.addRow(caption, widget)
        self.quantity_input = QSpinBox()
        self.quantity_input.setRange(1, 1_000_000)
        self.quantity_input.setAccessibleName('Quantidade a devolver')
        fields.addRow('Quantidade', self.quantity_input)
        self.reason_input = QLineEdit()
        self.reason_input.setMaxLength(1000)
        self.reason_input.setAccessibleName('Motivo da devolução')
        fields.addRow('Motivo por item', self.reason_input)
        self.add_button = QPushButton('Adicionar item')
        fields.addRow(self.add_button)
        layout.addWidget(self.form)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Produto', 'Quantidade', 'Motivo', 'Ação'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ds.ROW_HEIGHT)
        self.table.setStyleSheet(ds.TABLE_QSS)
        layout.addWidget(self.table, 1)
        self.feedback = QLabel()
        self.feedback.setTextFormat(Qt.PlainText)
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        actions = QHBoxLayout()
        self.close_button = QPushButton('Fechar')
        self.close_button.clicked.connect(self.reject)
        self.submit_button = QPushButton('Confirmar devolução')
        self.submit_button.setStyleSheet(ds.button_qss(primary=True))
        self.submit_button.setMinimumHeight(ds.CONTROL_HEIGHT)
        self.close_button.setMinimumHeight(ds.CONTROL_HEIGHT)
        actions.addWidget(self.close_button)
        actions.addStretch()
        actions.addWidget(self.submit_button)
        layout.addLayout(actions)
        self.purchase_combo.currentIndexChanged.connect(self._purchase_changed)
        self.supplier_combo.currentIndexChanged.connect(self._supplier_changed)
        self.add_button.clicked.connect(self._add_item)
        self.submit_button.clicked.connect(self._submit)
        self.set_options((), ())

    def set_options(self, suppliers, purchases):
        if self._pending is not None:
            return
        self._purchases = {p.purchase_id: p for p in purchases if p.status == PurchaseStatus.RECEBIDA}
        self.supplier_combo.blockSignals(True)
        self.supplier_combo.clear()
        self.supplier_combo.addItem('Selecione um fornecedor…', None)
        for supplier in suppliers:
            self.supplier_combo.addItem(supplier.name + (' (inativo)' if not supplier.active else ''), supplier.supplier_id)
        self.supplier_combo.blockSignals(False)
        self.purchase_combo.blockSignals(True)
        self.purchase_combo.clear()
        self.purchase_combo.addItem('Sem compra de origem', None)
        for purchase in self._purchases.values():
            self.purchase_combo.addItem(f'{purchase.purchase_id} · {purchase.supplier_name}', purchase.purchase_id)
        self.purchase_combo.blockSignals(False)
        self._purchase_changed()

    def _purchase_changed(self):
        purchase = self._purchases.get(self.purchase_combo.currentData())
        if purchase:
            self.supplier_combo.setCurrentIndex(self.supplier_combo.findData(purchase.supplier_id))
        self.supplier_combo.setEnabled(purchase is None)
        self._supplier_changed()

    def _supplier_changed(self):
        self._items.clear()
        self._render_items()
        self.product_combo.clear()
        self.product_combo.addItem('Selecione um produto…', None)
        purchase = self._purchases.get(self.purchase_combo.currentData())
        allowed = {item.product_code for item in purchase.items} if purchase else self.products.keys()
        for code in sorted(allowed):
            product = self.products.get(code)
            if product:
                self.product_combo.addItem(f'{code} — {product.name} · saldo {product.stock}', code)

    def _add_item(self):
        try:
            code = self.product_combo.currentData()
            item = SupplierReturnItemInput(code, self.quantity_input.value(), self.reason_input.text())
            data = normalize_supplier_return(SupplierReturnInput(
                self.supplier_combo.currentData(), tuple(self._items) + (item,), self.purchase_combo.currentData()))
            total = sum(i.quantity for i in data.items if i.product_code == code)
            if total > int(self.products[code].stock):
                raise ValueError('Quantidade excede o saldo disponível do produto.')
            self._items = list(data.items)
        except (ValueError, KeyError) as error:
            self.feedback.setText(str(error))
            return
        self.feedback.clear()
        self.reason_input.clear()
        self._render_items()

    def _render_items(self):
        self.table.setRowCount(len(self._items))
        for row, item in enumerate(self._items):
            product = self.products.get(item.product_code)
            for column, text in enumerate((f'{item.product_code} — {product.name if product else ""}', str(item.quantity), item.reason)):
                self.table.setItem(row, column, QTableWidgetItem(text))
            button = QPushButton('Remover')
            button.clicked.connect(lambda checked=False, index=row: self._remove_item(index))
            self.table.setCellWidget(row, 3, button)

    def _remove_item(self, index):
        if self._pending is None:
            self._items.pop(index)
            self._render_items()

    def _submit(self):
        if self._busy:
            return
        if self._pending is None:
            try:
                data = normalize_supplier_return(SupplierReturnInput(self.supplier_combo.currentData(), tuple(self._items), self.purchase_combo.currentData()))
            except ValueError as error:
                self.feedback.setText(str(error))
                return
            summary = '\n'.join(f'{item.product_code}: {item.quantity} unidade(s) — {item.reason}' for item in data.items)
            if QMessageBox.question(self, 'Confirmar saída do estoque',
                                    f'Fornecedor: {self.supplier_combo.currentText()}\n{summary}\n\nConfirmar devolução?',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            self._pending = data
        self.set_busy(True)
        self.submit_requested.emit(self._pending)

    def set_busy(self, busy):
        self._busy = busy
        self.form.setEnabled(not busy and self._pending is None)
        self.table.setEnabled(not busy and self._pending is None)
        self.submit_button.setEnabled(not busy)
        self.close_button.setEnabled(not busy)
        if busy:
            self.feedback.setText('Registrando devolução…')

    @property
    def has_pending_request(self):
        return self._pending is not None or self._busy

    def show_error(self, error):
        # Validation/SQL refusals rolled back. Unknown transport/parse failures
        # may have committed: keep the same key and immutable request for retry.
        if isinstance(error, (ValueError, LookupError, PermissionDeniedError)) or str(getattr(error, 'code', '')) in {'23514', '23503', '22023', '42501', 'P0001'}:
            self._pending = None
            self.submit_button.setText('Confirmar devolução')
        self.set_busy(False)
        if self._pending is not None:
            self.submit_button.setText('Tentar novamente')
            self.feedback.setText(f'{error}\nReenvie a mesma solicitação para consultar/concluir sem duplicar a saída. Os itens foram preservados.')
        else:
            self.feedback.setText(str(error))

    def succeeded(self, result):
        self._pending = None
        self._items.clear()
        self._render_items()
        self.set_busy(False)
        self.submit_button.setText('Confirmar devolução')
        self.feedback.setText(f'Devolução {result.return_id} registrada. Estoque atualizado.')
        self.accept()

    def reject(self):
        if not self._busy:
            super().reject()
