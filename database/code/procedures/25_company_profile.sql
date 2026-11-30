-- Cadastro institucional da empresa emitente (US27/SCRUM-275).
--
-- Três funções e nenhuma escrita direta, como no resto deste schema: a
-- aplicação lê `company` pela policy e grava SÓ por aqui.

-- Versão vigente do cadastro, criando a primeira quando ela ainda não existe.
--
-- A criação preguiçosa é o que torna a história aplicável ao banco que já
-- está em produção: não há como existir versão anterior à migration, e
-- recusar a venda por isso seria parar o faturamento por causa de um
-- cabeçalho. A primeira versão COPIA o que está em `company` — que é, de
-- fato, o cadastro vigente naquele instante —, e não inventa nada.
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

-- Grava o cadastro e devolve a versão criada.
--
-- ADMIN e só: `fn_has_role` confere a associação do usuário À EMPRESA
-- informada, então passar o identificador de outra empresa não abre caminho
-- nenhum. A validação do documento mora aqui porque esta é a única porta de
-- escrita — e `fn_valid_br_document` já é a conta que `clients` usa, não uma
-- segunda redação dela.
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

    -- Trava a empresa antes de ler a versão vigente: duas edições
    -- simultâneas passariam a segunda por cima da primeira sem deixar
    -- versão intermediária no histórico.
    PERFORM 1 FROM public.company WHERE id = p_company_id FOR UPDATE;

    -- Garante que o cadastro ANTERIOR tenha versão própria antes de ser
    -- sobrescrito. Sem isto, a primeira edição de uma empresa legada apagaria
    -- para sempre o cadastro que as vendas antigas usaram.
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

-- Emitente gravado na venda, para a reemissão do comprovante.
--
-- Devolve NULL quando a venda é anterior ao versionamento. Quem decide o que
-- mostrar nesse caso é a aplicação, que avisa que o cabeçalho é o cadastro
-- atual — aqui não se substitui o histórico ausente por um palpite.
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
