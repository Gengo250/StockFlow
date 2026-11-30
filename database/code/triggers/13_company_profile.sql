-- Versionamento do cadastro da empresa (US27/SCRUM-287).

-- Versão gravada não se edita nem se apaga. Mesma regra e mesmo formato do
-- log de auditoria (triggers/10): sem isto, "histórico" seria só uma tabela
-- a mais que um UPDATE reescreve.
CREATE OR REPLACE FUNCTION public.trg_prevent_company_profile_modification()
RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Versões do cadastro da empresa são imutáveis'
        USING ERRCODE = 'check_violation';
END;
$$;

DROP TRIGGER IF EXISTS trg_company_profile_versions_immutable
    ON public.company_profile_versions;
CREATE TRIGGER trg_company_profile_versions_immutable
    BEFORE UPDATE OR DELETE ON public.company_profile_versions
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_prevent_company_profile_modification();

-- Carimba a venda com a versão vigente do emitente.
--
-- No gatilho, e não dentro de `fn_register_sale_with_discounts`: existem três
-- caminhos de gravação de venda neste schema (`fn_register_sale`,
-- `fn_create_complete_sale` e o de descontos), e carimbar em um só deixaria
-- os outros dois emitindo documento sem emitente histórico. Aqui o carimbo
-- acontece na MESMA transação do INSERT, então uma edição de cadastro
-- concorrente fica inteiramente antes ou inteiramente depois da venda —
-- nunca metade de cada.
CREATE OR REPLACE FUNCTION public.trg_stamp_sale_company_profile()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public AS $$
BEGIN
    IF NEW.company_profile_version_id IS NULL THEN
        NEW.company_profile_version_id :=
            public.fn_current_company_profile_version(NEW.company_id);
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_sales_stamp_company_profile ON public.sales;
CREATE TRIGGER trg_sales_stamp_company_profile
    BEFORE INSERT ON public.sales
    FOR EACH ROW EXECUTE FUNCTION public.trg_stamp_sale_company_profile();
