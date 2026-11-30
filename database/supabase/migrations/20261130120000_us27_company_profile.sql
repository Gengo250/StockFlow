-- US27/SCRUM-275 — cadastro institucional da empresa e preservação histórica.
--
-- Não destrutiva: só acrescenta colunas com default, uma tabela nova, duas
-- funções, um gatilho e uma policy. Nenhuma linha existente é reescrita e
-- nenhum objeto é removido. As vendas anteriores continuam com
-- `company_profile_version_id` nulo de propósito — é o estado honesto de um
-- documento cujo cadastro da época nunca foi registrado.

-- ----------------------------------------------------- cadastro da empresa

ALTER TABLE public.company
    ADD COLUMN IF NOT EXISTS address text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS phone   text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS logo    text;

-- ------------------------------------------------------ versões imutáveis

CREATE TABLE IF NOT EXISTS public.company_profile_versions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id  uuid NOT NULL REFERENCES public.company(id) ON DELETE CASCADE,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    document    text NOT NULL DEFAULT '',
    address     text NOT NULL DEFAULT '',
    phone       text NOT NULL DEFAULT '',
    logo        text,
    created_on  timestamptz NOT NULL DEFAULT now(),
    -- Ordem de criação, e não `created_on`: a primeira edição de uma empresa
    -- legada grava DUAS versões na MESMA transação — a que preserva o
    -- cadastro antigo e a nova —, e `now()` devolve o mesmo instante para as
    -- duas. Sem um contador monotônico, "a versão vigente" virava sorteio
    -- entre dois uuids e a venda seguinte podia nascer carimbada com o
    -- cadastro ANTIGO.
    seq         bigint GENERATED ALWAYS AS IDENTITY,
    created_by  uuid,
    UNIQUE (company_id, id)
);

CREATE INDEX IF NOT EXISTS idx_company_profile_versions_company
    ON public.company_profile_versions (company_id, seq DESC);

-- ------------------------------------------------------- vínculo da venda

ALTER TABLE public.sales
    ADD COLUMN IF NOT EXISTS company_profile_version_id uuid;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'fk_sales_company_profile_version'
           AND conrelid = 'public.sales'::regclass
    ) THEN
        ALTER TABLE public.sales
            ADD CONSTRAINT fk_sales_company_profile_version
            FOREIGN KEY (company_id, company_profile_version_id)
            REFERENCES public.company_profile_versions (company_id, id)
            ON DELETE RESTRICT;
    END IF;
END $$;

-- ------------------------------------------------------------- funções

CREATE OR REPLACE FUNCTION public.fn_current_company_profile_version(
    p_company_id uuid
) RETURNS uuid
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = public AS $$
DECLARE
    v_id uuid;
    v_company record;
BEGIN
    IF p_company_id IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT v.id INTO v_id
      FROM public.company_profile_versions v
     WHERE v.company_id = p_company_id
     ORDER BY v.seq DESC
     LIMIT 1;
    IF FOUND THEN
        RETURN v_id;
    END IF;

    SELECT c.name, c.cnpj, c.address, c.phone, c.logo
      INTO v_company
      FROM public.company c
     WHERE c.id = p_company_id;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;

    INSERT INTO public.company_profile_versions (
        company_id, name, document, address, phone, logo, created_by
    ) VALUES (
        p_company_id, v_company.name, COALESCE(v_company.cnpj, ''),
        COALESCE(v_company.address, ''), COALESCE(v_company.phone, ''),
        v_company.logo, public.fn_current_user_id()
    )
    RETURNING id INTO v_id;
    RETURN v_id;
END;
$$;

CREATE OR REPLACE FUNCTION public.fn_update_company_profile(
    p_company_id uuid,
    p_name text,
    p_document text,
    p_address text DEFAULT '',
    p_phone text DEFAULT '',
    p_logo text DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = public AS $$
DECLARE
    v_name text := btrim(COALESCE(p_name, ''));
    v_document text := regexp_replace(COALESCE(p_document, ''), '\D', '', 'g');
    v_address text := btrim(COALESCE(p_address, ''));
    v_phone text := btrim(COALESCE(p_phone, ''));
    v_phone_digits text := regexp_replace(COALESCE(p_phone, ''), '\D', '', 'g');
    v_logo text := NULLIF(btrim(COALESCE(p_logo, '')), '');
    v_version uuid;
BEGIN
    IF NOT public.fn_has_role(
        p_company_id, ARRAY['ADMIN']::public.user_role[]
    ) THEN
        RAISE EXCEPTION 'Apenas administradores podem alterar o cadastro da empresa'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_name = '' OR length(v_name) > 120 THEN
        RAISE EXCEPTION 'Nome da empresa é obrigatório e deve ter até 120 caracteres'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT public.fn_valid_br_document(v_document) THEN
        RAISE EXCEPTION 'CPF/CNPJ da empresa é inválido'
            USING ERRCODE = 'check_violation';
    END IF;
    IF length(v_address) > 200 THEN
        RAISE EXCEPTION 'Endereço da empresa deve ter até 200 caracteres'
            USING ERRCODE = 'check_violation';
    END IF;
    IF v_phone <> '' AND length(v_phone_digits) NOT IN (10, 11) THEN
        RAISE EXCEPTION 'Telefone da empresa é inválido'
            USING ERRCODE = 'check_violation';
    END IF;
    IF v_logo IS NOT NULL AND length(v_logo) > 350000 THEN
        RAISE EXCEPTION 'Logomarca da empresa excede o tamanho permitido'
            USING ERRCODE = 'check_violation';
    END IF;

    PERFORM 1 FROM public.company WHERE id = p_company_id FOR UPDATE;
    PERFORM public.fn_current_company_profile_version(p_company_id);

    UPDATE public.company
       SET name = v_name, cnpj = v_document, address = v_address,
           phone = v_phone, logo = v_logo
     WHERE id = p_company_id;

    INSERT INTO public.company_profile_versions (
        company_id, name, document, address, phone, logo, created_by
    ) VALUES (
        p_company_id, v_name, v_document, v_address, v_phone, v_logo,
        public.fn_current_user_id()
    )
    RETURNING id INTO v_version;

    RETURN jsonb_build_object(
        'version_id', v_version, 'company_id', p_company_id, 'name', v_name,
        'document', v_document, 'address', v_address, 'phone', v_phone,
        'logo', v_logo
    );
END;
$$;

CREATE OR REPLACE FUNCTION public.fn_get_sale_company_profile(p_sale_id uuid)
RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public AS $$
DECLARE
    v_company uuid;
    v_version uuid;
    v_row record;
BEGIN
    SELECT s.company_id, s.company_profile_version_id
      INTO v_company, v_version
      FROM public.sales s
     WHERE s.id = p_sale_id;
    IF NOT FOUND OR NOT public.fn_is_member(v_company) THEN
        RETURN NULL;
    END IF;
    IF v_version IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT v.id, v.company_id, v.name, v.document, v.address, v.phone, v.logo
      INTO v_row
      FROM public.company_profile_versions v
     WHERE v.id = v_version AND v.company_id = v_company;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;

    RETURN jsonb_build_object(
        'version_id', v_row.id, 'company_id', v_row.company_id,
        'name', v_row.name, 'document', v_row.document,
        'address', v_row.address, 'phone', v_row.phone, 'logo', v_row.logo
    );
END;
$$;

-- ------------------------------------------------------------- gatilhos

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

-- ------------------------------------------------------------ segurança

ALTER TABLE public.company_profile_versions ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.company_profile_versions
    FROM PUBLIC, anon, authenticated, app_backend;
GRANT SELECT ON public.company_profile_versions TO authenticated, app_backend;

DROP POLICY IF EXISTS company_profile_versions_select
    ON public.company_profile_versions;
CREATE POLICY company_profile_versions_select
    ON public.company_profile_versions FOR SELECT TO authenticated, app_backend
    USING (public.fn_is_member(company_id));

REVOKE ALL ON FUNCTION
    public.trg_prevent_company_profile_modification(),
    public.trg_stamp_sale_company_profile(),
    public.fn_current_company_profile_version(uuid)
    FROM PUBLIC, anon, authenticated, app_backend;

REVOKE ALL ON FUNCTION
    public.fn_update_company_profile(uuid, text, text, text, text, text),
    public.fn_get_sale_company_profile(uuid)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION
    public.fn_update_company_profile(uuid, text, text, text, text, text),
    public.fn_get_sale_company_profile(uuid)
    TO authenticated, app_backend;
