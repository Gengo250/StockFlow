from dataclasses import replace

from PySide6.QtWidgets import QMessageBox

from stockflow.domain.purchase import Purchase, PurchaseItem
from stockflow.domain.enums.purchase_status import PurchaseStatus
from stockflow.presentation.demo_products import DEMO_PRODUCTS


def test_return_dialog_filters_purchase_products_and_retains_request(qapp, monkeypatch):
    from stockflow.presentation.dialogs.supplier_return_dialog import SupplierReturnDialog
    from types import SimpleNamespace
    products = dict(DEMO_PRODUCTS)
    code = next(iter(products))
    products[code] = replace(products[code], stock='10', active=False)
    suppliers = [SimpleNamespace(supplier_id='s1', name='Fornecedor inativo', active=False)]
    purchases = [Purchase('p1', 's1', 'Fornecedor', PurchaseStatus.RECEBIDA,
                          (PurchaseItem(code, products[code].name, 3),))]
    dialog = SupplierReturnDialog(products)
    dialog.set_options(suppliers, purchases)
    dialog.purchase_combo.setCurrentIndex(1)
    assert dialog.supplier_combo.currentData() == 's1'
    assert not dialog.supplier_combo.isEnabled()
    assert dialog.product_combo.count() == 2
    dialog.product_combo.setCurrentIndex(1)
    dialog.quantity_input.setValue(2)
    dialog.reason_input.setText('Avaria')
    dialog.add_button.click()
    captured = []
    dialog.submit_requested.connect(captured.append)
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.Yes)
    dialog.submit_button.click()
    assert len(captured) == 1
    assert captured[0].items[0].quantity == 2
    assert captured[0].purchase_id == 'p1'
    dialog.show_error(RuntimeError('Conexão perdida'))
    dialog.submit_button.click()
    assert len(captured) == 2
    assert captured[0] is captured[1]
    assert not dialog.form.isEnabled()
    dialog.close()


def test_return_button_hidden_from_seller_and_demo_updates_stock(qapp, monkeypatch):
    from stockflow.presentation.windows.main_window import MainWindow
    from stockflow.presentation.demo_accounts import conta_admin, conta_por_papel
    from stockflow.domain.enums.user_role import UserRole
    monkeypatch.setenv('STOCKFLOW_BACKEND', 'demo')
    window = MainWindow(conta_admin().session())
    window._show_supplier_return()
    dialog = window._supplier_return_dialog
    assert dialog is not None
    dialog.supplier_combo.setCurrentIndex(1)
    code = next(code for code, p in window.products.items() if int(p.stock) > 0)
    dialog.product_combo.setCurrentIndex(dialog.product_combo.findData(code))
    dialog.reason_input.setText('Avaria')
    dialog.add_button.click()
    before = int(window.products[code].stock)
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.Yes)
    dialog.submit_button.click()
    assert int(window.products[code].stock) == before - 1
    window.apply_session(conta_por_papel(UserRole.SELLER).session())
    assert not window.compras_page.return_button.isEnabled()
    assert not dialog.isVisible()
    window.close()


def test_definitive_rejection_unlocks_form_but_unknown_result_keeps_key(qapp, monkeypatch):
    from stockflow.presentation.dialogs.supplier_return_dialog import SupplierReturnDialog
    from stockflow.application.dto.supplier_return_input import SupplierReturnInput, SupplierReturnItemInput
    dialog = SupplierReturnDialog(dict(DEMO_PRODUCTS))
    data = SupplierReturnInput('supplier', (SupplierReturnItemInput('PRD-009', 1, 'Avaria'),))
    dialog._pending = data
    dialog.set_busy(True)
    dialog.show_error(ValueError('Saldo disponível insuficiente'))
    assert dialog._pending is None
    assert dialog.form.isEnabled()
    dialog._pending = data
    dialog.set_busy(True)
    dialog.show_error(RuntimeError('Resposta inválida'))
    assert dialog._pending is data
    assert not dialog.form.isEnabled()
    dialog.close()


def test_reopen_cancelled_return_reloads_options(qapp, monkeypatch):
    from stockflow.presentation.windows.main_window import MainWindow
    from stockflow.presentation.demo_accounts import conta_admin
    from types import SimpleNamespace
    monkeypatch.setenv('STOCKFLOW_BACKEND', 'demo')
    window = MainWindow(conta_admin().session())
    window._show_supplier_return()
    window._supplier_return_dialog.reject()
    original = window.supplier_service.list_suppliers
    monkeypatch.setattr(window.supplier_service, 'list_suppliers', lambda session: tuple(original(session)) + (SimpleNamespace(supplier_id='new', name='Novo fornecedor', active=True),))
    window._show_supplier_return()
    assert window._supplier_return_dialog.supplier_combo.findData('new') > 0
    window.close()


def test_lost_response_retries_without_second_stock_decrement(qapp, monkeypatch):
    from stockflow.presentation.windows.main_window import MainWindow
    from stockflow.presentation.demo_accounts import conta_admin
    monkeypatch.setenv('STOCKFLOW_BACKEND', 'demo')
    window = MainWindow(conta_admin().session())
    window._show_supplier_return()
    dialog = window._supplier_return_dialog
    dialog.supplier_combo.setCurrentIndex(1)
    code = next(c for c, p in window.products.items() if int(p.stock) > 0)
    dialog.product_combo.setCurrentIndex(dialog.product_combo.findData(code))
    dialog.reason_input.setText('Avaria')
    dialog.add_button.click()
    service = window._supplier_return_service
    original = service.create_return
    requests = []
    def lose_first_response(data):
        requests.append(data)
        result = original(data)
        if len(requests) == 1:
            raise RuntimeError('Resposta perdida após commit')
        return result
    monkeypatch.setattr(service, 'create_return', lose_first_response)
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.Yes)
    before = int(window.products[code].stock)
    dialog.submit_button.click()
    assert int(window.products[code].stock) == before - 1
    dialog.reject()
    window._show_supplier_return()
    assert window._supplier_return_dialog is dialog
    dialog.submit_button.click()
    assert requests[0] is requests[1]
    assert int(window.products[code].stock) == before - 1
    assert len(service.list_returns()) == 1
    window.close()


def test_late_options_from_previous_session_are_ignored(qapp, monkeypatch):
    from stockflow.presentation.windows.main_window import MainWindow
    from stockflow.presentation.demo_accounts import conta_admin, conta_por_papel
    from stockflow.domain.enums.user_role import UserRole
    monkeypatch.setenv('STOCKFLOW_BACKEND', 'demo')
    window = MainWindow(conta_admin().session())
    callbacks = []
    original = window._load
    def defer(key, fetch, loaded, failed):
        if key == 'supplier_return_options':
            callbacks.append((fetch, loaded))
        else:
            return original(key, fetch, loaded, failed)
    monkeypatch.setattr(window, '_load', defer)
    window._show_supplier_return()
    dialog = window._supplier_return_dialog
    fetch, loaded = callbacks[0]
    options = fetch()
    window.apply_session(conta_por_papel(UserRole.SELLER).session())
    loaded(options)
    assert window._supplier_return_dialog is None
    assert not dialog.isVisible()
    assert dialog.supplier_combo.count() == 1
    window.close()
