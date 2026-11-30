"""Resumo, exportação e preferências sobre os dados da sessão atual."""

from stockflow.presentation.styles import design_system as ds


from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QLabel,
    QHBoxLayout, QScrollArea, QFrame,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from stockflow.presentation.pages.dashboard import DashboardPage
from stockflow.presentation.pages.reports import ReportsPage
from stockflow.presentation.widgets.sidebar import DEFAULT_KEY
from stockflow.presentation.widgets.form_fields import _card, _card_header, _field, FIELD_QSS
from stockflow.presentation.styles import inventory
from stockflow.domain.company_profile import CompanyProfile
from stockflow.domain.permissions import can_manage_companies
from stockflow.presentation.widgets.image_upload import (
    FILTRO_DE_ARQUIVOS,
    normalizar_imagem,
)
from stockflow.presentation.widgets.product_image import ProductImageLabel


def preference_prefix(session):
    return f"users/{getattr(session, 'company_id', None) or 'demo'}/{getattr(session, 'user_id', None) or 'guest'}"


class SettingsPage(QWidget):
    discount_limits_save_requested = Signal(str)
    #: Cadastro institucional (US27). A página não conhece serviço nem
    #: repositório: emite o pedido e a janela resolve, como já acontece
    #: com o limite de desconto.
    company_profile_save_requested = Signal(object)

    def __init__(self, session, settings=None):
        super().__init__()
        self.settings = settings or QSettings("StockFlow", "StockFlow")
        self.prefix = preference_prefix(session)
        self.setObjectName("settingsPage")
        self.setStyleSheet(ds.page_qss("settingsPage"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(ds.PAGE_MARGIN, ds.PAGE_MARGIN, ds.PAGE_MARGIN, ds.PAGE_MARGIN)
        outer.setSpacing(ds.SECTION_GAP)
        title = QLabel("Configurações")
        title.setStyleSheet(inventory.TITLE_QSS)
        outer.addWidget(title)
        subtitle = QLabel("Personalize sua experiência de trabalho neste dispositivo.")
        subtitle.setStyleSheet(inventory.SUBTITLE_QSS)
        subtitle.setWordWrap(True)
        outer.addWidget(subtitle)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(ds.SCROLL_QSS)
        content = QWidget()
        content.setObjectName("settingsContent")
        content.setStyleSheet(ds.page_qss("settingsContent"))
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(ds.SECTION_GAP)
        account = _card("settingsAccount")
        account.layout().addLayout(_card_header("fa5s.user-circle", "Conta e dispositivo", "As preferências são individuais para cada conta e empresa."))
        email = QLabel(getattr(session, "email", "") or "Sem sessão")
        email.setTextFormat(Qt.PlainText)
        email.setTextInteractionFlags(Qt.TextSelectableByMouse)
        email.setWordWrap(True)
        account.layout().addWidget(email)
        layout.addWidget(account)
        navigation = _card("settingsNavigation")
        navigation.layout().addLayout(_card_header("fa5s.desktop", "Área de trabalho", "Escolha a página exibida ao abrir o StockFlow."))
        self.start_page = QComboBox()
        for label, key in [("Dashboard", "dashboard"), ("Estoque", "estoque"), ("Produtos", "produtos"), ("Vendas", "vendas")]:
            self.start_page.addItem(label, key)
        # O padrão acompanha o item que a sidebar já nasce marcando como
        # ativo (DEFAULT_KEY). Divergir aqui abria a janela numa tela com o
        # menu apontando para outra.
        key = self.settings.value(self.prefix + "/start_page", DEFAULT_KEY)
        self.start_page.setCurrentIndex(max(0, self.start_page.findData(key)))
        self.start_page.setFixedHeight(ds.CONTROL_HEIGHT)
        self.start_page.setStyleSheet(FIELD_QSS.format(widget="QComboBox"))
        field = _field("Tela inicial")
        field.layout().addWidget(self.start_page)
        navigation.layout().addWidget(field)
        layout.addWidget(navigation)
        alerts = _card("settingsAlerts")
        alerts.layout().addLayout(_card_header("fa5s.bell", "Notificações de estoque", "Acompanhe os produtos que atingirem o estoque mínimo."))
        self.notifications = QCheckBox("Mostrar alertas de estoque")
        self.notifications.setChecked(self.settings.value(self.prefix + "/notifications", True, type=bool))
        self.notifications.setMinimumHeight(36)
        self.notifications.setCursor(Qt.PointingHandCursor)
        alerts.layout().addWidget(self.notifications)
        layout.addWidget(alerts)
        layout.addWidget(self._montar_cartao_da_empresa())
        discount_limits = _card("settingsSaleDiscountLimits")
        discount_limits.layout().addLayout(_card_header(
            "fa5s.percentage",
            "Limites de desconto em vendas",
            "Descontos acima do limite do vendedor exigem aprovação de ADMIN.",
        ))
        self.seller_discount_limit = QLineEdit()
        self.seller_discount_limit.setPlaceholderText("10")
        self.seller_discount_limit.setFixedHeight(ds.CONTROL_HEIGHT)
        self.seller_discount_limit.setStyleSheet(
            FIELD_QSS.format(widget="QLineEdit")
        )
        discount_field = _field("Limite do perfil Vendedor (%)")
        discount_field.layout().addWidget(self.seller_discount_limit)
        discount_limits.layout().addWidget(discount_field)
        discount_limits_footer = QHBoxLayout()
        self.discount_limits_feedback = QLabel()
        self.discount_limits_feedback.setWordWrap(True)
        self.discount_limits_feedback.setStyleSheet(
            "color: #166534; font-size: 13px;"
        )
        self.save_discount_limits_button = QPushButton(
            "Salvar limite de desconto"
        )
        self.save_discount_limits_button.setFixedHeight(ds.CONTROL_HEIGHT)
        self.save_discount_limits_button.setStyleSheet(inventory.NEW_BUTTON_QSS)
        self.save_discount_limits_button.clicked.connect(
            self._request_discount_limits_save
        )
        discount_limits_footer.addWidget(self.discount_limits_feedback, 1)
        discount_limits_footer.addWidget(self.save_discount_limits_button)
        discount_limits.layout().addLayout(discount_limits_footer)
        self.discount_limits_card = discount_limits
        layout.addWidget(discount_limits)
        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        footer = QHBoxLayout()
        save = QPushButton("Salvar preferências")
        save.clicked.connect(self.save)
        save.setFixedHeight(ds.CONTROL_HEIGHT)
        save.setCursor(Qt.PointingHandCursor)
        save.setStyleSheet(inventory.NEW_BUTTON_QSS)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        self.feedback.setStyleSheet("color: #166534; font-size: 13px;")
        footer.addWidget(self.feedback, 1)
        footer.addWidget(save)
        outer.addLayout(footer)
        self.apply_session(session)

    # --------------------------------------------- cadastro da empresa (US27)

    def _montar_cartao_da_empresa(self):
        cartao = _card("settingsCompanyProfile")
        cartao.layout().addLayout(_card_header(
            "fa5s.building",
            "Dados da empresa",
            "Aparecem no cabeçalho de comprovantes e relatórios emitidos a "
            "partir de agora.",
        ))
        self.company_fields = {}
        for chave, rotulo, dica, opcional in (
            ("name", "Nome da empresa", "StockFlow Comércio LTDA", False),
            ("document", "CPF/CNPJ", "00.000.000/0000-00", False),
            ("address", "Endereço", "Av. Exemplo, 1000 — Centro", True),
            ("phone", "Telefone", "(11) 4002-8922", True),
        ):
            campo = QLineEdit()
            campo.setPlaceholderText(dica)
            campo.setFixedHeight(ds.CONTROL_HEIGHT)
            campo.setStyleSheet(FIELD_QSS.format(widget="QLineEdit"))
            container = _field(rotulo, optional=opcional)
            container.layout().addWidget(campo)
            cartao.layout().addWidget(container)
            self.company_fields[chave] = campo

        self.company_logo_data = ""
        self.company_logo_preview = ProductImageLabel(180, 120)
        self.company_logo_preview.set_image_data("", "logomarca")
        logo_row = QHBoxLayout()
        logo_row.addWidget(self.company_logo_preview)
        logo_actions = QVBoxLayout()
        self.company_logo_button = QPushButton("Selecionar logomarca")
        self.company_logo_remove = QPushButton("Remover logomarca")
        for botao in (self.company_logo_button, self.company_logo_remove):
            botao.setFixedHeight(ds.CONTROL_HEIGHT)
            botao.setCursor(Qt.PointingHandCursor)
            botao.setStyleSheet(ds.button_qss())
            logo_actions.addWidget(botao)
        logo_actions.addStretch()
        logo_row.addLayout(logo_actions, 1)
        campo_logo = _field("Logomarca", optional=True)
        campo_logo.layout().addLayout(logo_row)
        cartao.layout().addWidget(campo_logo)
        self.company_logo_button.clicked.connect(self._escolher_logomarca)
        self.company_logo_remove.clicked.connect(
            lambda: self.set_company_logo("")
        )

        rodape = QHBoxLayout()
        self.company_feedback = QLabel()
        self.company_feedback.setWordWrap(True)
        self.company_feedback.setStyleSheet("color: #166534; font-size: 13px;")
        self.cancel_company_button = QPushButton("Cancelar")
        self.save_company_button = QPushButton("Salvar dados da empresa")
        for botao in (self.cancel_company_button, self.save_company_button):
            botao.setFixedHeight(ds.CONTROL_HEIGHT)
            botao.setCursor(Qt.PointingHandCursor)
        self.cancel_company_button.setStyleSheet(ds.button_qss())
        self.save_company_button.setStyleSheet(inventory.NEW_BUTTON_QSS)
        self.cancel_company_button.clicked.connect(self.reset_company_profile)
        self.save_company_button.clicked.connect(self._request_company_save)
        rodape.addWidget(self.company_feedback, 1)
        rodape.addWidget(self.cancel_company_button)
        rodape.addWidget(self.save_company_button)
        cartao.layout().addLayout(rodape)
        self.company_profile_card = cartao
        #: Último cadastro CARREGADO. Cancelar volta para ele, e não para
        #: vazio: o usuário que desiste da edição quer o que estava na tela
        #: quando ela abriu.
        self._company_profile = CompanyProfile(name="")
        return cartao

    def set_company_profile(self, profile):
        """Preenche a tela com o cadastro vindo do serviço."""
        self._company_profile = profile
        self.company_fields["name"].setText(profile.name)
        self.company_fields["document"].setText(profile.document)
        self.company_fields["address"].setText(profile.address)
        self.company_fields["phone"].setText(profile.phone)
        self.set_company_logo(profile.logo)
        self.company_feedback.setStyleSheet("color: #166534; font-size: 13px;")
        self.company_feedback.setText("Dados da empresa carregados.")
        self.set_company_loading(False)

    def reset_company_profile(self):
        self.set_company_profile(self._company_profile)
        self.company_feedback.setText("Edição cancelada.")

    def set_company_logo(self, data):
        self.company_logo_data = data or ""
        self.company_logo_preview.set_image_data(
            self.company_logo_data, "logomarca"
        )
        self.company_logo_remove.setEnabled(bool(self.company_logo_data))
        self.company_logo_button.setText(
            "Trocar logomarca" if self.company_logo_data
            else "Selecionar logomarca"
        )

    def company_profile_from_fields(self) -> CompanyProfile:
        return CompanyProfile(
            name=self.company_fields["name"].text().strip(),
            document=self.company_fields["document"].text().strip(),
            address=self.company_fields["address"].text().strip(),
            phone=self.company_fields["phone"].text().strip(),
            logo=self.company_logo_data,
            company_id=self._company_profile.company_id,
        )

    def set_company_loading(self, carregando):
        """Desabilita a edição enquanto a gravação está em voo.

        Sem isto, um segundo clique no botão enviaria o mesmo cadastro duas
        vezes e criaria duas versões idênticas no histórico.
        """
        permitido = self._company_editavel and not carregando
        for campo in self.company_fields.values():
            campo.setReadOnly(not permitido)
        for botao in (self.save_company_button, self.cancel_company_button,
                      self.company_logo_button):
            botao.setEnabled(permitido)
        self.company_logo_remove.setEnabled(
            permitido and bool(self.company_logo_data)
        )
        if carregando:
            self.company_feedback.setStyleSheet(
                "color: #475569; font-size: 13px;"
            )
            self.company_feedback.setText("Salvando dados da empresa...")

    def show_company_error(self, error):
        # Reabilita ANTES de escrever a mensagem: `set_company_loading`
        # também mexe no texto, e a ordem inversa apagaria a recusa que o
        # usuário precisa ler.
        self.set_company_loading(False)
        self.company_feedback.setStyleSheet("color: #B91C1C; font-size: 13px;")
        self.company_feedback.setText(
            f"Não foi possível salvar os dados da empresa: {error}"
        )

    def show_company_saved(self, profile):
        self.set_company_profile(profile)
        self.company_feedback.setStyleSheet("color: #166534; font-size: 13px;")
        self.company_feedback.setText(
            "Dados da empresa salvos. Documentos já emitidos continuam com o "
            "cadastro anterior."
        )

    def _escolher_logomarca(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Logomarca da empresa", "", FILTRO_DE_ARQUIVOS
        )
        if not path:
            return
        try:
            self.set_company_logo(normalizar_imagem(path))
        except ValueError as erro:
            # A logomarca anterior permanece: trocar por nada porque o
            # arquivo novo não serve seria perder o que já estava gravado.
            self.show_company_error(erro)

    def _request_company_save(self):
        self.company_feedback.setText("")
        self.company_profile_save_requested.emit(self.company_profile_from_fields())

    def apply_session(self, session):
        allowed = can_manage_companies(session)
        self.discount_limits_card.setVisible(allowed)
        self.save_discount_limits_button.setEnabled(allowed)
        # Cadastro da empresa é ADMIN, igual ao limite de desconto: quem não
        # pode administrar não vê o cartão nem alcança os campos.
        self._company_editavel = allowed
        self.company_profile_card.setVisible(allowed)
        self.set_company_loading(False)

    def set_discount_limits(self, limits):
        value = limits.get("SELLER")
        self.seller_discount_limit.setText(
            "10" if value is None else str(value).replace(".", ",")
        )
        self.discount_limits_feedback.setStyleSheet(
            "color: #166534; font-size: 13px;"
        )
        self.discount_limits_feedback.setText("Limites carregados.")

    def show_discount_limits_error(self, error):
        self.discount_limits_feedback.setStyleSheet(
            "color: #B91C1C; font-size: 13px;"
        )
        self.discount_limits_feedback.setText(
            f"Não foi possível carregar/salvar o limite: {error}"
        )

    def _request_discount_limits_save(self):
        self.discount_limits_feedback.setText("")
        self.discount_limits_save_requested.emit(
            self.seller_discount_limit.text().strip()
        )

    def save(self):
        self.settings.setValue(self.prefix + "/start_page", self.start_page.currentData())
        self.settings.setValue(self.prefix + "/notifications", self.notifications.isChecked())
        self.settings.sync()
        self.feedback.setText("Preferências salvas neste dispositivo.")
