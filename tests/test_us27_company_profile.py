"""Cadastro institucional da empresa e preservação histórica (US27/SCRUM-275).

O que esta suíte cobra, em ordem de importância:

1. editar o cadastro NÃO reescreve documento já emitido (SCRUM-287);
2. só ADMIN altera, e só a própria empresa (SCRUM-286);
3. documento, telefone e endereço são validados antes de gravar;
4. a logomarca entra, troca e sai pelo mesmo caminho da foto de produto;
5. venda legada, sem cadastro histórico, avisa em vez de inventar.
"""

import pytest

from stockflow.application.services.company_service import CompanyService
from stockflow.application.services.receipt_renderer import (
    AVISO_EMITENTE_ATUAL,
    render_receipt_html,
)
from stockflow.application.services.receipt_service import ReceiptService
from stockflow.domain.company_profile import (
    DOCUMENTO_INVALIDO,
    DOCUMENTO_OBRIGATORIO,
    LOGO_MAXIMO,
    NOME_OBRIGATORIO,
    TELEFONE_INVALIDO,
    CompanyProfile,
    validar_perfil,
)
from stockflow.domain.enums.user_role import UserRole
from stockflow.domain.exceptions.permission_denied import PermissionDeniedError
from stockflow.infrastructure.repositories.demo_company_repository import (
    DemoCompanyRepository,
)
from stockflow.presentation.demo_accounts import conta_por_papel

PERFIL_A = CompanyProfile(
    name="Empresa A LTDA", document="11222333000181",
    address="Rua A, 1 — Centro", phone="(11) 4002-8922", company_id="c-1",
    version_id="v1",
)
PERFIL_B = dict(
    name="Empresa B S/A", document="04252011000110",
    address="Rua B, 2 — Bairro", phone="(21) 3030-4040",
)


def _sessao(papel=UserRole.ADMIN):
    return conta_por_papel(papel).session()


def _venda(sale_id="venda-1"):
    return {
        "id": sale_id, "cliente": "Ana", "seller": "ana", "status": "CONCLUIDA",
        "data": "30/11/2026 10:00", "payment_method": "PIX",
        "discount": "0.00", "original_total": "30.00", "total": "30.00",
        "items": [{"product_code": "PRD-1", "product_name": "Teclado",
                   "quantity": 1, "unit_price": "30.00", "subtotal": "30.00",
                   "discount_amount": "0.00", "final_subtotal": "30.00"}],
    }


class _Vendas:
    """Histórico mínimo, só o que `ReceiptService` consulta."""

    def __init__(self, *vendas):
        self._por_id = {v["id"]: v for v in vendas}

    def get_sale(self, session, sale_id):
        return self._por_id.get(str(sale_id))


@pytest.fixture
def cadastro():
    return DemoCompanyRepository(PERFIL_A)


@pytest.fixture
def servico(cadastro):
    return CompanyService(profiles=cadastro)


# ------------------------------------------------------------- validação

def test_cadastro_valido_e_normalizado_antes_de_gravar(servico, cadastro):
    gravado = servico.save_profile(
        _sessao(), CompanyProfile(**PERFIL_B)
    )
    assert gravado.name == "Empresa B S/A"
    # Documento vai sem pontuação: é a forma que o banco guarda, e manter a
    # máscara faria o mesmo CNPJ escapar da unicidade por causa de um ponto.
    assert gravado.document == "04252011000110"
    assert cadastro.load_profile().address == "Rua B, 2 — Bairro"


def test_nome_vazio_e_recusado(servico):
    with pytest.raises(ValueError, match=NOME_OBRIGATORIO):
        servico.save_profile(_sessao(), CompanyProfile(name="   ", document="11222333000181"))


def test_documento_ausente_e_recusado(servico):
    with pytest.raises(ValueError, match=DOCUMENTO_OBRIGATORIO):
        servico.save_profile(_sessao(), CompanyProfile(name="Empresa", document=""))


@pytest.mark.parametrize("documento", [
    "11111111111",        # repetição, reprovada pelos dígitos
    "11222333000182",     # dígito verificador trocado
    "123",                # curto demais
    "abcdefghijklmn",     # sem dígito nenhum
])
def test_documento_invalido_e_recusado(servico, documento):
    with pytest.raises(ValueError, match=DOCUMENTO_INVALIDO):
        servico.save_profile(
            _sessao(), CompanyProfile(name="Empresa", document=documento)
        )


@pytest.mark.parametrize("telefone", ["123", "(11) 9", "telefone"])
def test_telefone_invalido_e_recusado(servico, telefone):
    with pytest.raises(ValueError, match=TELEFONE_INVALIDO):
        servico.save_profile(_sessao(), CompanyProfile(
            name="Empresa", document="11222333000181", phone=telefone,
        ))


def test_telefone_vazio_continua_aceito(servico):
    gravado = servico.save_profile(_sessao(), CompanyProfile(
        name="Empresa", document="11222333000181", phone="",
    ))
    assert gravado.phone == ""


def test_endereco_longo_demais_e_recusado(servico):
    with pytest.raises(ValueError, match="endereço"):
        servico.save_profile(_sessao(), CompanyProfile(
            name="Empresa", document="11222333000181", address="x" * 201,
        ))


def test_logomarca_acima_do_teto_e_recusada(servico):
    with pytest.raises(ValueError, match="grande"):
        servico.save_profile(_sessao(), CompanyProfile(
            name="Empresa", document="11222333000181", logo="A" * (LOGO_MAXIMO + 1),
        ))


def test_validacao_nao_altera_um_cadastro_ja_normalizado():
    """Validar duas vezes tem que dar o mesmo resultado; se não der, a
    normalização está mudando dado a cada gravação."""
    uma = validar_perfil(CompanyProfile(**PERFIL_B))
    assert validar_perfil(uma) == uma


# ------------------------------------------------------------- permissão

@pytest.mark.parametrize("papel", [UserRole.SELLER, UserRole.STOCK])
def test_apenas_administrador_altera_o_cadastro(servico, cadastro, papel):
    with pytest.raises(PermissionDeniedError):
        servico.save_profile(_sessao(papel), CompanyProfile(**PERFIL_B))
    assert cadastro.load_profile() == PERFIL_A


@pytest.mark.parametrize("papel", [UserRole.SELLER, UserRole.STOCK])
def test_apenas_administrador_le_o_cadastro(servico, papel):
    with pytest.raises(PermissionDeniedError):
        servico.load_profile(_sessao(papel))


def test_sem_sessao_o_cadastro_nao_abre(servico):
    with pytest.raises(PermissionDeniedError):
        servico.load_profile(None)


def test_o_identificador_da_empresa_vem_do_adaptador_e_nao_da_tela(servico, cadastro):
    """Mandar outro `company_id` não muda a empresa gravada: o adaptador já
    nasce amarrado à empresa da sessão."""
    gravado = servico.save_profile(
        _sessao(), CompanyProfile(**PERFIL_B, company_id="OUTRA-EMPRESA")
    )
    assert gravado.company_id == "c-1"
    assert cadastro.load_profile().company_id == "c-1"


# --------------------------------------------------------------- logomarca

def test_logomarca_entra_troca_e_sai(servico, cadastro):
    com_logo = servico.save_profile(_sessao(), CompanyProfile(
        **PERFIL_B, logo="QUFB",
    ))
    assert com_logo.logo == "QUFB"
    trocada = servico.save_profile(_sessao(), CompanyProfile(
        **PERFIL_B, logo="QkJC",
    ))
    assert trocada.logo == "QkJC"
    removida = servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))
    assert removida.logo == ""
    assert cadastro.load_profile().logo == ""


def test_logomarca_entra_no_cabecalho_do_comprovante():
    cadastro = DemoCompanyRepository(
        CompanyProfile(**PERFIL_B, logo="QUFB", company_id="c-1", version_id="v1")
    )
    cadastro.stamp_sale("venda-1")
    comprovante = ReceiptService(_Vendas(_venda()), cadastro).issue(
        _sessao(), "venda-1"
    )
    html = render_receipt_html(comprovante)
    assert "data:image/jpeg;base64,QUFB" in html


# --------------------------------------- preservação histórica (SCRUM-287)

def test_reemissao_mantem_o_emitente_da_epoca(servico, cadastro):
    vendas = _Vendas(_venda())
    cadastro.stamp_sale("venda-1")
    emissao = ReceiptService(vendas, cadastro).issue(_sessao(), "venda-1")
    assert emissao.company.name == "Empresa A LTDA"

    servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))

    reemissao = ReceiptService(vendas, cadastro).issue(_sessao(), "venda-1")
    assert reemissao.company.name == "Empresa A LTDA"
    assert reemissao.company.document == "11222333000181"
    assert reemissao.company.address == "Rua A, 1 — Centro"
    assert reemissao.company.phone == "(11) 4002-8922"
    assert reemissao.company.snapshot


def test_documento_novo_usa_o_cadastro_atual(servico, cadastro):
    cadastro.stamp_sale("venda-1")
    servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))
    cadastro.stamp_sale("venda-2")

    vendas = _Vendas(_venda("venda-1"), _venda("venda-2"))
    servico_de_comprovante = ReceiptService(vendas, cadastro)
    antiga = servico_de_comprovante.issue(_sessao(), "venda-1")
    nova = servico_de_comprovante.issue(_sessao(), "venda-2")

    assert antiga.company.name == "Empresa A LTDA"
    assert nova.company.name == "Empresa B S/A"


def test_reemissao_preserva_os_valores_comerciais(servico, cadastro):
    vendas = _Vendas(_venda())
    cadastro.stamp_sale("venda-1")
    emissao = ReceiptService(vendas, cadastro).issue(_sessao(), "venda-1")
    servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))
    reemissao = ReceiptService(vendas, cadastro).issue(_sessao(), "venda-1")

    assert reemissao.items == emissao.items
    assert reemissao.net == emissao.net
    assert reemissao.total_discount == emissao.total_discount
    assert reemissao.payments == emissao.payments


def test_versao_gravada_nao_muda_quando_o_cadastro_muda(servico, cadastro):
    versao = cadastro.load_profile().version_id
    antes = cadastro.version(versao)
    servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))
    assert cadastro.version(versao) == antes


def test_edicao_concorrente_nao_mistura_duas_versoes(servico, cadastro):
    """O carimbo lê a versão inteira, nunca campo a campo.

    Se a venda copiasse nome agora e endereço depois, uma edição no meio
    produziria um emitente que nunca existiu.
    """
    cadastro.stamp_sale("venda-1")
    servico.save_profile(_sessao(), CompanyProfile(**PERFIL_B))
    cadastro.stamp_sale("venda-2")
    servico.save_profile(_sessao(), CompanyProfile(
        name="Empresa C ME", document="11222333000181",
        address="Rua C, 3", phone="(31) 2020-1010",
    ))
    cadastro.stamp_sale("venda-3")

    vendas = _Vendas(_venda("venda-1"), _venda("venda-2"), _venda("venda-3"))
    emissor = ReceiptService(vendas, cadastro)
    emitentes = [
        emissor.issue(_sessao(), f"venda-{i}").company for i in (1, 2, 3)
    ]
    # Cada cabeçalho é UM cadastro completo, não uma mistura.
    assert [(e.name, e.address) for e in emitentes] == [
        ("Empresa A LTDA", "Rua A, 1 — Centro"),
        ("Empresa B S/A", "Rua B, 2 — Bairro"),
        ("Empresa C ME", "Rua C, 3"),
    ]


# ------------------------------------------------------- documento legado

def test_venda_sem_cadastro_historico_avisa_em_vez_de_inventar(cadastro):
    """Venda anterior ao versionamento: não há versão para ler.

    O comprovante sai com o cadastro atual e DIZ que saiu. Reconstruir o
    cadastro da época seria fabricar dado histórico.
    """
    comprovante = ReceiptService(_Vendas(_venda("legada")), cadastro).issue(
        _sessao(), "legada"
    )
    assert not comprovante.company.snapshot
    assert comprovante.company.name == "Empresa A LTDA"
    assert AVISO_EMITENTE_ATUAL in render_receipt_html(comprovante)


def test_documento_com_historico_nao_traz_o_aviso(cadastro):
    cadastro.stamp_sale("venda-1")
    comprovante = ReceiptService(_Vendas(_venda()), cadastro).issue(
        _sessao(), "venda-1"
    )
    assert AVISO_EMITENTE_ATUAL not in render_receipt_html(comprovante)


def test_emissao_e_reemissao_nao_gravam_nada_na_venda(cadastro):
    """O comprovante continua só de leitura (regra 6/7 da US19).

    Se `ReceiptService` ganhasse um caminho de escrita ao buscar o emitente,
    uma falha na emissão poderia alterar a venda.
    """
    publicos = [nome for nome in dir(ReceiptService) if not nome.startswith("_")]
    assert publicos == ["issue"]


# ---------------------------------------------------- adaptador demo/banco

def test_demo_guarda_versoes_e_nao_as_reescreve(cadastro):
    primeira = cadastro.load_profile().version_id
    cadastro.save_profile(CompanyProfile(**PERFIL_B))
    segunda = cadastro.load_profile().version_id
    assert primeira != segunda
    assert cadastro.version(primeira).name == "Empresa A LTDA"
    assert cadastro.version(segunda).name == "Empresa B S/A"


def test_supabase_grava_por_rpc_com_a_empresa_do_adaptador():
    from stockflow.infrastructure.repositories.supabase_company_repository import (
        SupabaseCompanyRepository,
    )

    chamadas = {}

    class _Resposta:
        def __init__(self, data):
            self.data = data

    class _Rpc:
        def __init__(self, data):
            self._data = data

        def execute(self):
            return _Resposta(self._data)

    class _Cliente:
        def rpc(self, nome, params):
            chamadas["nome"], chamadas["params"] = nome, params
            return _Rpc({
                "version_id": "v9", "name": params["p_name"],
                "document": params["p_document"], "address": params["p_address"],
                "phone": params["p_phone"], "logo": params["p_logo"],
            })

    gravado = SupabaseCompanyRepository(_Cliente(), "c-1").save_profile(
        CompanyProfile(**PERFIL_B, company_id="OUTRA")
    )

    assert chamadas["nome"] == "fn_update_company_profile"
    assert chamadas["params"]["p_company_id"] == "c-1"
    assert gravado.version_id == "v9"
    assert gravado.company_id == "c-1"


def test_supabase_le_o_emitente_historico_da_venda():
    from stockflow.infrastructure.repositories.supabase_company_repository import (
        SupabaseCompanyRepository,
    )

    class _Resposta:
        def __init__(self, data):
            self.data = data

    class _Rpc:
        def __init__(self, data):
            self._data = data

        def execute(self):
            return _Resposta(self._data)

    class _Cliente:
        def rpc(self, nome, params):
            assert nome == "fn_get_sale_company_profile"
            return _Rpc({
                "version_id": "v1", "name": "Empresa A LTDA",
                "document": "11222333000181", "address": "Rua A, 1",
                "phone": "(11) 4002-8922", "logo": None,
            })

    empresa = SupabaseCompanyRepository(_Cliente(), "c-1").profile_for_sale("s-1")
    assert empresa.name == "Empresa A LTDA"
    assert empresa.address == "Rua A, 1"
    assert empresa.snapshot


def test_supabase_cai_no_cadastro_atual_quando_a_venda_e_legada():
    from stockflow.infrastructure.repositories.supabase_company_repository import (
        SupabaseCompanyRepository,
    )

    class _Resposta:
        def __init__(self, data):
            self.data = data

    class _Consulta:
        def __init__(self, data):
            self._data = data

        def select(self, *_):
            return self

        def eq(self, *_):
            return self

        def limit(self, *_):
            return self

        def execute(self):
            return _Resposta(self._data)

    class _Cliente:
        def rpc(self, nome, params):
            return _Consulta(None)

        def table(self, _):
            return _Consulta([{
                "id": "c-1", "name": "Empresa Atual", "cnpj": "11222333000181",
                "address": "", "phone": "", "logo": None,
            }])

    empresa = SupabaseCompanyRepository(_Cliente(), "c-1").profile_for_sale("s-1")
    assert empresa.name == "Empresa Atual"
    assert not empresa.snapshot
