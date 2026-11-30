"""Cadastro da empresa emitente, lido de `public.company` (US19/US27).

A leitura não precisa de RPC: `company_select` (`USING fn_is_member(id)`) e o
`GRANT SELECT ... TO authenticated` existem desde
`20261003120100_policies_security.sql`. A RLS é quem escopa; o `eq("id", ...)`
só evita trazer as demais empresas do usuário.

A ESCRITA, não: ela vai por `fn_update_company_profile`, `SECURITY DEFINER`,
que confere ADMIN e cria a versão imutável. É a mesma regra do resto do
projeto — nenhuma tabela aceita escrita direta da aplicação.
"""

import logging

from stockflow.domain.company_profile import CompanyProfile, perfil_de_linha
from stockflow.domain.sale_receipt import ReceiptCompany

logger = logging.getLogger("stockflow.company")

SEM_EMPRESA = ReceiptCompany(name="", document="")
SEM_PERFIL = CompanyProfile(name="")

#: Colunas institucionais da US27 somadas às duas da US19.
COLUNAS = "id,name,cnpj,address,phone,logo"


class SupabaseCompanyRepository:
    def __init__(self, client, company_id):
        self._client, self._company_id = client, company_id

    # ------------------------------------------------------------- leitura

    def _linha_da_empresa(self):
        return (
            self._client.table("company")
            .select(COLUNAS)
            .eq("id", self._company_id)
            .limit(1)
            .execute()
            .data
            or []
        )

    def load_profile(self) -> CompanyProfile:
        try:
            linhas = self._linha_da_empresa()
        except Exception as erro:
            logger.warning("Cadastro da empresa indisponível: %s", erro)
            return SEM_PERFIL
        if not linhas:
            return SEM_PERFIL
        return perfil_de_linha(linhas[0], company_id=str(self._company_id))

    def get_profile(self) -> ReceiptCompany:
        # Degradar, não derrubar: o comprovante é da VENDA, e o cabeçalho da
        # empresa é um bloco dele. `42501` aqui significa policy fora do ar
        # neste ambiente, e não venda inválida.
        perfil = self.load_profile()
        if not perfil.name:
            return SEM_EMPRESA
        return perfil.to_receipt_company()

    def profile_for_sale(self, sale_id) -> ReceiptCompany:
        """Emitente gravado na emissão da venda.

        Cai no cadastro atual — e diz que caiu, por `snapshot=False` — quando
        a venda é anterior ao versionamento ou quando a leitura falha. O
        comprovante avisa; não inventa o cadastro da época.
        """
        try:
            dados = self._client.rpc(
                "fn_get_sale_company_profile", {"p_sale_id": str(sale_id)}
            ).execute().data
        except Exception as erro:
            logger.warning("Emitente histórico indisponível: %s", erro)
            dados = None
        if isinstance(dados, list):
            dados = dados[0] if dados else None
        if not dados or not str(dados.get("name") or "").strip():
            atual = self.load_profile()
            return (
                atual.to_receipt_company(snapshot=False)
                if atual.name
                else SEM_EMPRESA
            )
        return perfil_de_linha(
            dados, company_id=str(self._company_id)
        ).to_receipt_company()

    # ------------------------------------------------------------- escrita

    def save_profile(self, profile: CompanyProfile) -> CompanyProfile:
        """Grava por RPC e devolve a versão criada.

        O `company_id` vem do adaptador, nunca do argumento: aceitar o da
        tela deixaria a interface escolher a empresa a editar. A função ainda
        confere a associação no banco, porque guarda só aqui não defende o
        banco.
        """
        dados = self._client.rpc(
            "fn_update_company_profile",
            {
                "p_company_id": str(self._company_id),
                "p_name": profile.name,
                "p_document": profile.document,
                "p_address": profile.address,
                "p_phone": profile.phone,
                # Vazio e ausente são a mesma coisa para a coluna: remover a
                # logomarca é gravar nulo, não gravar a string "".
                "p_logo": profile.logo or None,
            },
        ).execute().data
        if isinstance(dados, list):
            dados = dados[0] if dados else None
        if not dados:
            raise ValueError("Não foi possível gravar o cadastro da empresa.")
        return perfil_de_linha(dados, company_id=str(self._company_id))
