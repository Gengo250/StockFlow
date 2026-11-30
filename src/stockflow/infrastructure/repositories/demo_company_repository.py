"""Empresa emitente no modo demonstração (US19, versionada pela US27).

Guarda o histórico de versões em memória pelo mesmo motivo que o banco o
guarda em tabela: sem ele a demonstração da US27 provaria o contrário do que
a história pede — bastaria editar o cadastro para o comprovante antigo mudar
de emitente.
"""

from stockflow.domain.company_profile import CompanyProfile, validar_perfil
from stockflow.domain.sale_receipt import ReceiptCompany

#: CNPJ válido pelos dígitos verificadores e declaradamente de exemplo. Um
#: número inventado faria o comprovante da demonstração passar por documento
#: de uma empresa real.
EMPRESA_DEMO = ReceiptCompany(
    name="StockFlow Comércio LTDA (demonstração)",
    document="11222333000181",
    address="Av. Exemplo, 1000 — Centro, São Paulo/SP",
    phone="(11) 4002-8922",
)

PERFIL_DEMO = CompanyProfile(
    name=EMPRESA_DEMO.name,
    document=EMPRESA_DEMO.document,
    address=EMPRESA_DEMO.address,
    phone=EMPRESA_DEMO.phone,
    company_id="demo",
    version_id="demo-v1",
)


class DemoCompanyRepository:
    def __init__(self, profile: CompanyProfile | None = None):
        inicial = profile or PERFIL_DEMO
        self._versions: dict[str, CompanyProfile] = {inicial.version_id: inicial}
        self._current = inicial
        #: venda -> versão vigente na gravação. Sem entrada aqui a venda é
        #: legada, exatamente como `sales.company_profile_version_id` nulo.
        self._by_sale: dict[str, str] = {}

    # ------------------------------------------------------------- leitura

    def get_profile(self) -> ReceiptCompany:
        return self._current.to_receipt_company()

    def load_profile(self) -> CompanyProfile:
        return self._current

    def profile_for_sale(self, sale_id) -> ReceiptCompany:
        versao = self._versions.get(self._by_sale.get(str(sale_id), ""))
        if versao is None:
            return self._current.to_receipt_company(snapshot=False)
        return versao.to_receipt_company()

    # ------------------------------------------------------------- escrita

    def save_profile(self, profile: CompanyProfile) -> CompanyProfile:
        validado = validar_perfil(profile)
        nova = CompanyProfile(
            name=validado.name,
            document=validado.document,
            address=validado.address,
            phone=validado.phone,
            logo=validado.logo,
            company_id=self._current.company_id,
            version_id=f"demo-v{len(self._versions) + 1}",
        )
        self._versions[nova.version_id] = nova
        self._current = nova
        return nova

    def stamp_sale(self, sale_id) -> str:
        """Carimba a venda com a versão vigente AGORA.

        Equivale ao gatilho `BEFORE INSERT` de `sales` no banco: a versão é
        lida e gravada no mesmo instante do registro da venda, então uma
        edição de cadastro concorrente fica inteiramente antes ou
        inteiramente depois — nunca metade de cada.
        """
        self._by_sale[str(sale_id)] = self._current.version_id
        return self._current.version_id

    def version(self, version_id) -> CompanyProfile | None:
        return self._versions.get(str(version_id))
