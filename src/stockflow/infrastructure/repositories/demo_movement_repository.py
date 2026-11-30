"""Adaptador de `MovementRepository` sobre o catálogo em memória da demonstração.

Mesma porta do `SupabaseMovementRepository`, para que o `MovementService` e a
tela não saibam qual dos dois está em uso.

O QUE ESTE ARQUIVO PRECISA IMITAR do banco, e por quê:

1. **Histórico próprio.** Movimentação é linha de `stock_movements`, não
   atributo do produto. Guardar só o saldo faria a tela de Movimentações
   nascer vazia no modo demonstração, e "por que o saldo mudou?" deixaria de
   ter resposta.
2. **Confirmar é o que move o saldo.** No banco quem move é o trigger, ao ver
   a situação virar `CONFIRMADA`; aqui o equivalente é aplicar a diferença no
   `Product` do catálogo compartilhado. Uma PENDENTE não pode mexer em nada —
   é a distinção inteira da US03.
3. **Cancelar uma confirmada devolve o saldo.** Lá, porque
   `fn_confirmed_balance` recalcula a soma das que seguem confirmadas; aqui,
   desfazendo a diferença que a confirmação aplicou.

O dict `code -> Product` é o MESMO que as telas leem — é essa identidade que
faz a confirmação aparecer na tabela de Estoque sem ninguém recarregar nada,
como em `DemoProductRepository`.
"""

import dataclasses
from datetime import datetime
from functools import wraps
from threading import RLock

from stockflow.application.dto.movement_input import MovementInput
from stockflow.domain.enums.adjustment_reason import AdjustmentReason
from stockflow.domain.enums.movement_kind import MovementKind
from stockflow.domain.enums.movement_status import MovementStatus
from stockflow.domain.exceptions.adjustment_errors import SaldoDesatualizadoError
from stockflow.domain.stock_adjustment import calcular_ajuste, saldo_contado
from stockflow.domain.stock_level import derive_stock_status, to_int, to_min
from stockflow.domain.sale_return import (
    return_identifier, return_quantity, validate_return_stock,
)
from stockflow.infrastructure.repositories.movement_mapper import row_to_movement

# "MOV-" + três dígitos, no espírito de `next_product_code`: sequencial e
# legível, para que o identificador apareça inteligível numa tela de
# demonstração. No banco é um uuid, e nada acima desta camada lê o formato —
# o id é opaco para quem confirma e cancela.
ID_PREFIX = "MOV-"
ID_DIGITS = 3


def _sob_o_lock(metodo):
    """Serializa toda escrita no catálogo e no histórico.

    `register_sale` desfaz o carrinho inteiro restaurando o dict de produtos
    e a lista de movimentações como estavam antes. Só ele tomava o lock, então
    uma confirmação ou um cancelamento que acontecesse entre a foto e o
    rollback era apagado junto -- sem erro nenhum, e sem deixar rastro.

    O `RLock` é reentrante de propósito: `register_sale` continua chamando
    `register` por dentro do próprio bloco.
    """
    @wraps(metodo)
    def interno(self, *args, **kwargs):
        with self.lock:
            return metodo(self, *args, **kwargs)

    return interno


class DemoMovementRepository:
    def __init__(self, products: dict, movements=None, agora=None, suppliers=None,
                 *, company_max_stock_limit=None, actor_id=None):
        self.actor_id = actor_id
        self._products = products
        self._suppliers = suppliers
        self.lock = RLock()
        # Lista, e não dict por id: a ordem de inserção É o histórico, e a
        # leitura só precisa invertê-la para entregar a mais recente primeiro.
        self._movements = list(movements or ())
        # Referência de "agora" para a formatação da coluna de data. Igual ao
        # `agora` de `formatar_ultimo_acesso`: sem ele o teste de "Hoje"
        # dependeria do relógio e do fuso da máquina.
        self._agora = agora
        # Configuração explícita: não importar um limite de empresa fictício.
        self.company_max_stock_limit = company_max_stock_limit

    @property
    def products(self) -> dict:
        """O dict `code -> Product` que este repositório mutila.

        Público porque o repositório de vendas precisa compartilhar
        exatamente este, e não uma cópia: duas visões do catálogo divergem
        em silêncio na primeira baixa.
        """
        return self._products

    # ======================================================
    # LEITURA
    # ======================================================

    def list_movements(self, product_code: str | None = None) -> tuple:
        """Da mais recente para a mais antiga, em todas as situações.

        Canceladas incluídas de propósito: escondê-las tiraria da tela a
        resposta para "por que o saldo subiu e voltou".
        """
        linhas = reversed(self._movements)
        if product_code:
            linhas = [m for m in linhas if m["product_code"] == product_code]
        result = []
        for linha in linhas:
            supplier_name = ""
            if linha.get("supplier_id"):
                supplier = (
                    self._suppliers.get(linha["supplier_id"])
                    if self._suppliers else None
                )
                supplier_name = getattr(supplier, "name", "") or "Fornecedor indisponível"
            result.append(row_to_movement(
                linha,
                product_code=linha["product_code"],
                product_name=self._nome_do_produto(linha["product_code"]),
                agora=self._agora,
                supplier_name=supplier_name,
            ))
        return tuple(result)

    def _nome_do_produto(self, code: str) -> str:
        produto = self._products.get(code)
        return produto.name if produto else ""

    # ======================================================
    # ESCRITA
    # ======================================================

    @_sob_o_lock
    def register(self, data: MovementInput) -> str:
        """Registra e devolve o id. Nasce PENDENTE salvo `confirm=True`.

        Produto inexistente levanta, espelhando o `foreign_key_violation` de
        `fn_register_movement`: aceitar em silêncio criaria histórico apontando
        para nada, e o saldo que ele deveria mover não existiria em lugar
        nenhum.
        """
        if data.product_code not in self._products:
            raise LookupError(f"Produto {data.product_code} não encontrado.")

        if not self._products[data.product_code].active:
            raise ValueError("Selecione um produto ativo.")
        especie = MovementKind.from_value(data.kind)
        confirmada = bool(data.confirm)
        agora = self._agora or datetime.now()
        linha = {
            "id": self._proximo_id(),
            "product_code": data.product_code,
            "kind": especie.value,
            "quantity": to_int(data.quantity),
            "status": (
                MovementStatus.CONFIRMADA if confirmada else MovementStatus.PENDENTE
            ).value,
            "note": data.note,
            "supplier_id": getattr(data, "supplier_id", None),
            "created_by": self.actor_id,
            "created_on": agora,
            "confirmed_on": agora if confirmada else None,
        }
        # Só a confirmada mexe no saldo. Aplicar aqui para a pendente faria o
        # modo demonstração contradizer o `fn_confirmed_balance` do banco, que
        # soma exclusivamente `status = 'CONFIRMADA'`.
        if confirmada:
            self._aplicar_no_saldo(linha, sentido=1)
        self._movements.append(linha)
        return linha["id"]

    @_sob_o_lock
    def register_purchase(self, purchase_id, supplier_id, items) -> tuple[str, ...]:
        """Registra todas as entradas da compra ou restaura catálogo e ledger."""
        quantities = {}
        for item in items:
            product = self._products.get(item.product_code)
            if product is None or not product.active:
                raise ValueError("A compra contém produto inativo ou inexistente.")
            quantities[item.product_code] = (
                quantities.get(item.product_code, 0) + int(item.quantity)
            )

        for code, quantity in quantities.items():
            product = self._products[code]
            maximum = to_min(getattr(product, "maximum_stock", None))
            if maximum is None:
                maximum = to_min(self.company_max_stock_limit)
            if maximum is not None and to_int(product.stock) + quantity > maximum:
                raise ValueError(
                    f"A entrada de {product.name} ultrapassa o estoque máximo ({maximum})."
                )

        stock_before = {code: self._products[code] for code in quantities}
        movements_before = list(self._movements)
        try:
            movement_ids = []
            for item in items:
                movement_id = self.register(MovementInput(
                    item.product_code, MovementKind.ENTRADA, item.quantity,
                    note=f"Entrada de compra {purchase_id}",
                    supplier_id=supplier_id, confirm=True,
                ))
                self._linha(movement_id)["purchase_id"] = str(purchase_id)
                movement_ids.append(movement_id)
        except Exception:
            self._products.update(stock_before)
            self._movements[:] = movements_before
            raise
        return tuple(movement_ids)

    @_sob_o_lock
    def confirm(self, movement_id: str) -> None:
        """Confirma uma pendente. É esta transição que altera o saldo."""
        linha = self._linha(movement_id)
        if not self._products[linha["product_code"]].active:
            raise ValueError("Produto inativo não pode ser movimentado.")
        if linha["status"] != MovementStatus.PENDENTE.value:
            # Mesma recusa de `fn_confirm_movement`: confirmar duas vezes
            # aplicaria a diferença duas vezes, e o saldo deixaria de ser a
            # soma das confirmadas.
            raise ValueError(
                "Só movimentação pendente pode ser confirmada "
                f"(situação atual: {linha['status']})."
            )
        self._aplicar_no_saldo(linha, sentido=1)
        linha["status"] = MovementStatus.CONFIRMADA.value
        linha["confirmed_on"] = self._agora or datetime.now()

    @_sob_o_lock
    def cancel(self, movement_id: str) -> None:
        """Cancela. Cancelar uma CONFIRMADA devolve o saldo.

        Idempotente: cancelar o que já está cancelado não desfaz nada duas
        vezes. É o mesmo efeito do banco, onde o UPDATE reescreve a mesma
        situação e a soma das confirmadas não muda.
        """
        linha = self._linha(movement_id)
        if linha.get("supplier_return_id"):
            raise ValueError("Movimentação de devolução ao fornecedor não pode ser cancelada isoladamente.")
        if linha.get("sale_id"):
            raise ValueError("A saída pertence a uma venda e não pode ser cancelada isoladamente.")
        if linha["status"] == MovementStatus.CANCELADA.value:
            return
        if linha["status"] == MovementStatus.CONFIRMADA.value:
            self._aplicar_no_saldo(linha, sentido=-1)
        linha["status"] = MovementStatus.CANCELADA.value

    @_sob_o_lock
    def reverse_sale(self, sale_id, itens, kind: str, *, created_by, company_id,
                     cancellation_id=None, publish=None) -> None:
        """Preserva saídas e publica entradas/auditoria como uma única operação.

        O cancelamento usa cancellation_id. A devolução integral legada mantém
        sua nota; a US20 publica entradas com return_id em register_return.
        Nenhum vínculo de saída histórica é inferido pelo código do produto.
        """
        if kind not in ("CANCELAMENTO", "DEVOLUCAO"):
            raise ValueError("Espécie de reversão inválida.")
        if (not isinstance(created_by, str) or not created_by.strip()
                or not isinstance(company_id, str) or not company_id.strip()):
            raise ValueError("Restituição exige responsável e empresa.")
        if kind == "CANCELAMENTO":
            cancellation_id = return_identifier(cancellation_id)
        if not isinstance(itens, (list, tuple)) or not itens:
            raise ValueError("Venda concluída sem itens; restituição recusada.")
        alvo = str(sale_id)
        expected = {}
        quantities = {}
        for item in itens:
            item_id = return_identifier(item["id"])
            quantity = return_quantity(item["quantity"])
            code = item["product_code"]
            if item_id in expected:
                raise ValueError("Item de venda repetido; restituição recusada.")
            expected[item_id] = (code, quantity)
            quantities[code] = quantities.get(code, 0) + quantity
        originals = [row for row in self._movements if str(row.get("sale_id") or "") == alvo]
        if len(originals) != len(expected):
            raise ValueError("Inconsistência entre itens e saídas confirmadas da venda.")
        seen = set()
        for row in originals:
            item_id = row.get("sale_item_id")
            if (item_id not in expected or item_id in seen
                    or row.get("company_id") != company_id
                    or (row["product_code"], row["quantity"]) != expected[item_id]
                    or row["kind"] != "SAIDA" or row["status"] != "CONFIRMADA"
                    or row.get("confirmed_on") is None
                    or row.get("return_id") is not None or row.get("cancellation_id") is not None
                    or row.get("adjustment_reason") is not None or row.get("counted_balance") is not None):
                raise ValueError("Inconsistência entre itens e saídas confirmadas da venda.")
            seen.add(item_id)
        for code, quantity in quantities.items():
            product = self._products.get(code)
            if product is None:
                raise ValueError("Produto da venda não encontrado; restituição recusada.")
            validate_return_stock(
                int(product.stock), quantity, getattr(product, "maximum_stock", None),
                self.company_max_stock_limit,
            )
        stock_before = {code: self._products[code] for code in quantities}
        movements_before = list(self._movements)
        committed = False
        try:
            for item_id, (code, quantity) in expected.items():
                now = self._agora or datetime.now()
                note = (f"CANCELAMENTO_VENDA - venda {alvo} - cancelamento {cancellation_id}"
                        if kind == "CANCELAMENTO" else f"DEVOLUCAO_VENDA - venda {alvo}")
                entry = {
                    "id": self._proximo_id(), "product_code": code,
                    "kind": "ENTRADA", "quantity": quantity, "status": "CONFIRMADA",
                    "company_id": company_id, "created_by": created_by,
                    "sale_id": alvo, "sale_item_id": item_id,
                    "cancellation_id": cancellation_id, "return_id": None,
                    "note": note, "supplier_id": None,
                    "created_on": now, "confirmed_on": now,
                }
                self._aplicar_no_saldo(entry, sentido=1)
                self._movements.append(entry)
            if publish is not None:
                publish()
            committed = True
        finally:
            if not committed:
                self._products.update(stock_before)
                self._movements[:] = movements_before

    @_sob_o_lock
    def adjust(self, data) -> str:
        """Ajuste manual de inventário, imitando `fn_register_adjustment`.

        A ordem das recusas é a MESMA da função SQL
        (`database/code/procedures/04a_movements.sql`), e isso não é
        capricho: o modo demonstração que aceitasse o que o Postgres recusa
        esconderia o bug de quem não roda com banco até a primeira gravação
        real — e, pior, a MESMA entrada errada produziria uma mensagem
        diferente aqui e lá, o que já custou caro neste projeto (ver a nota
        do README sobre a regra de `stock_status` que divergia de
        `fn_stock_state` em 5 de 11 casos antes de alguém notar).

        O saldo resultante é conferido ANTES de mexer no catálogo. Lá a
        garantia vem da transação; aqui não há transação, então a única
        forma de não deixar estado pela metade é calcular, conferir e só
        então aplicar.
        """
        # `saldo_contado`, e não `to_int`: o padrão zero de `to_int` existe
        # para não derrubar uma listagem por causa de uma célula ilegível, e
        # aqui zero não é um valor neutro — é a contagem que ESVAZIA o
        # produto. Um contado ausente ou ilegível tem que recusar, como o
        # `p_counted_balance IS NULL` do banco recusa.
        contado = saldo_contado(data.counted_balance)
        if contado < 0:
            # Espelha o guard `p_counted_balance IS NULL OR
            # p_counted_balance < 0` da função SQL, que roda ANTES até de
            # travar a linha do produto: um contado negativo é erro de
            # entrada, e não depende de qual produto foi escolhido.
            # `calcular_ajuste` faz a MESMA checagem mais abaixo, mas só
            # depois de resolver produto e saldo esperado — tarde demais
            # para honrar esta ordem, por isso o guard se repete aqui em vez
            # de mover a chamada de `calcular_ajuste` para cima (o que
            # obrigaria a resolver `atual` antes da hora).
            raise ValueError(f"O saldo contado não pode ser negativo (recebido: {contado}).")

        motivo = AdjustmentReason.from_value(data.reason)
        detalhe = str(data.detail or "").strip()
        if motivo.exige_detalhe and not detalhe:
            raise ValueError('O motivo "Outro" exige uma justificativa escrita.')

        produto = self._products.get(data.product_code)
        if produto is None:
            raise LookupError(f"Produto {data.product_code} não encontrado.")
        if not produto.active:
            raise ValueError("Selecione um produto ativo.")

        atual = to_int(produto.stock)
        esperado = data.expected_balance
        if esperado is not None and to_int(esperado) != atual:
            raise SaldoDesatualizadoError.de_saldos(to_int(esperado), atual)

        especie, quantidade = calcular_ajuste(atual, contado)

        # A conferência do saldo resultante, antes de qualquer escrita. Se
        # `calcular_ajuste` e `_aplicar_no_saldo` algum dia discordarem, é
        # aqui que aparece — e nada foi alterado ainda.
        if atual + especie.sinal * quantidade != contado:
            raise AssertionError(
                f"Ajuste calculado levaria o saldo a "
                f"{atual + especie.sinal * quantidade}, não ao contado {contado}."
            )

        agora = self._agora or datetime.now()
        linha = {
            "id": self._proximo_id(),
            "product_code": data.product_code,
            "kind": especie.value,
            "quantity": quantidade,
            "status": MovementStatus.CONFIRMADA.value,
            "note": detalhe,
            "supplier_id": None,
            "adjustment_reason": motivo.value,
            "counted_balance": contado,
            "created_on": agora,
            "confirmed_on": agora,
        }
        self._aplicar_no_saldo(linha, sentido=1)
        self._movements.append(linha)
        return linha["id"]

    def register_sale(self, sale_id, itens):
        """Valida o carrinho inteiro antes de registrar qualquer saída."""
        with self.lock:
            quantidades = {}
            for item in itens:
                code = item["product"].code
                quantidades[code] = quantidades.get(code, 0) + item["quantity"]
            stock_before = {
                code: self._products[code] for code in quantidades if code in self._products
            }
            movements_before = list(self._movements)
            try:
                for code, quantity in quantidades.items():
                    produto = self._products.get(code)
                    if produto is None or not produto.active:
                        raise ValueError("Selecione um produto ativo válido.")
                    if to_int(produto.stock) < quantity:
                        raise ValueError(
                            f"Estoque insuficiente para {produto.name} "
                            f"(disponível: {produto.stock}, vendido: {quantity})."
                        )
                for item in itens:
                    code, quantity = item["product"].code, item["quantity"]
                    movement_id = self.register(MovementInput(
                        code, MovementKind.SAIDA, quantity,
                        note=f"SAIDA_VENDA - venda {sale_id}", confirm=True,
                    ))
                    self._linha(movement_id).update(
                        sale_id=str(sale_id), sale_item_id=item.get("sale_item_id"),
                        company_id=item.get("company_id"), created_by=item.get("created_by"),
                    )
            except Exception:
                self._products.update(stock_before)
                self._movements[:] = movements_before
                raise

    @_sob_o_lock
    def register_return(self, return_id, sale_id, items, *, created_by, company_id,
                        publish=None) -> tuple[str, ...]:
        """Restitui itens inclusive inativos, sem usar o fluxo de ajuste manual.

        `publish` publica o cabeçalho no repositório Demo de vendas sob o MESMO
        lock. Se qualquer passo falhar, catálogo e movimentos são restaurados.
        """
        return_id, sale_id = return_identifier(return_id), return_identifier(sale_id)
        if (not isinstance(created_by, str) or not created_by.strip()
                or not isinstance(company_id, str) or not company_id.strip()
                or not isinstance(items, (list, tuple)) or not items):
            raise ValueError("Devolução exige responsável, empresa e itens.")
        quantities = {}
        seen = set()
        for item in items:
            key = return_identifier(item.sale_item_id)
            if key in seen or any(
                m.get("return_id") == return_id and m.get("sale_item_id") == key
                for m in self._movements
            ):
                raise ValueError("Movimentação de devolução repetida.")
            seen.add(key)
            return_quantity(item.quantity)
            quantities[item.product_code] = quantities.get(item.product_code, 0) + item.quantity
        for code, quantity in quantities.items():
            product = self._products.get(code)
            if product is None:
                raise LookupError("Produto da devolução não encontrado.")
            validate_return_stock(
                int(product.stock), quantity, getattr(product, "maximum_stock", None),
                self.company_max_stock_limit,
            )
        stock_before = {code: self._products[code] for code in quantities}
        movements_before = list(self._movements)
        committed = False
        try:
            ids = []
            for item in items:
                now = self._agora or datetime.now()
                row = {
                    "id": self._proximo_id(), "product_code": item.product_code,
                    "kind": MovementKind.ENTRADA.value, "quantity": item.quantity,
                    "status": MovementStatus.CONFIRMADA.value,
                    "note": f"DEVOLUCAO - devolução {return_id}",
                    "company_id": company_id, "created_by": created_by,
                    "sale_id": sale_id, "sale_item_id": return_identifier(item.sale_item_id),
                    "return_id": return_id, "supplier_id": None,
                    "created_on": now, "confirmed_on": now,
                }
                self._aplicar_no_saldo(row, sentido=1)
                self._movements.append(row)
                ids.append(row["id"])
            if publish is not None:
                publish()
            committed = True
            return tuple(ids)
        finally:
            if not committed:
                self._products.update(stock_before)
                self._movements[:] = movements_before

    @_sob_o_lock
    def register_supplier_return(self, return_id, supplier_id, purchase_id, items, *,
                                 created_by, company_id, created_on, publish):
        """Registra SAIDAs e publica a devolução no mesmo lock; desfaz tudo em falha."""
        return_id = return_identifier(return_id)
        if not isinstance(items, (list, tuple)) or not items or not supplier_id:
            raise ValueError("Devolução exige fornecedor e itens.")
        seen = set()
        quantities = {}
        for item in items:
            item_id = return_identifier(item.item_id)
            return_quantity(item.quantity)
            if not isinstance(item.reason, str) or not item.reason.strip() or len(item.reason) > 1000:
                raise ValueError("Cada item exige motivo de até 1000 caracteres.")
            if item_id in seen or any(m.get("supplier_return_item_id") == item_id for m in self._movements):
                raise ValueError("Movimentação de devolução ao fornecedor repetida.")
            seen.add(item_id)
            quantities[item.product_code] = quantities.get(item.product_code, 0) + item.quantity
        for code, quantity in quantities.items():
            product = self._products.get(code)
            if product is None:
                raise LookupError("Produto da devolução não encontrado nesta empresa.")
            if quantity > to_int(product.stock):
                raise ValueError("Saldo disponível insuficiente para a devolução ao fornecedor.")
        if not created_by or not company_id:
            raise ValueError("Devolução exige responsável e empresa.")
        stock_before = {code: self._products[code] for code in quantities}
        movements_before = list(self._movements)
        committed = False
        try:
            ids = []
            for item in items:
                row = {"id": self._proximo_id(), "product_code": item.product_code,
                       "kind": "SAIDA", "quantity": item.quantity, "status": "CONFIRMADA",
                       "supplier_id": supplier_id, "purchase_id": purchase_id,
                       "supplier_return_id": return_id, "supplier_return_item_id": item.item_id,
                       "company_id": company_id, "created_by": created_by,
                       "created_on": created_on, "confirmed_on": created_on,
                       "note": f"DEVOLUCAO_FORNECEDOR - {return_id} - {item.reason}"}
                self._aplicar_no_saldo(row, sentido=1)
                self._movements.append(row)
                ids.append(row["id"])
            publish(tuple(ids))
            committed = True
            return tuple(ids)
        finally:
            if not committed:
                self._products.update(stock_before)
                self._movements[:] = movements_before

    # ======================================================
    # SALDO
    # ======================================================

    def _aplicar_no_saldo(self, linha, sentido: int) -> None:
        """Soma (ou desfaz) a diferença da movimentação no produto do catálogo.

        `sentido` é `+1` ao confirmar e `-1` ao cancelar uma confirmada. O
        sinal da ESPÉCIE vem de `MovementKind.sinal`, que espelha o `CASE` de
        `fn_confirmed_balance` — reescrever "entrada soma, saída subtrai" aqui
        criaria a segunda cópia que esse `.sinal` existe para evitar.

        Saldo negativo é recusado antes de modificar catálogo ou histórico,
        espelhando a constraint products.stock >= 0 do PostgreSQL.
        """
        produto = self._products.get(linha["product_code"])
        if produto is None:
            return

        especie = MovementKind.from_value(linha["kind"])
        novo = to_int(produto.stock) + sentido * especie.sinal * to_int(linha["quantity"])
        if novo < 0:
            raise ValueError("Saldo insuficiente para esta movimentação.")
        # `Product` é frozen: `replace` em vez de atribuição. E a situação é
        # RECALCULADA por `derive_stock_status`, nunca copiada — é a mesma
        # regra de `fn_stock_state`, e um saldo novo com o status velho faria
        # a tabela de Estoque alertar (ou deixar de alertar) pelo valor
        # anterior.
        self._products[linha["product_code"]] = dataclasses.replace(
            produto,
            stock=str(novo),
            stock_status=derive_stock_status(novo, produto.minimum_stock),
        )

    def _linha(self, movement_id: str) -> dict:
        for linha in self._movements:
            if linha["id"] == movement_id:
                return linha
        raise LookupError(f"Movimentação {movement_id} não encontrada.")

    def _proximo_id(self) -> str:
        """Continua a numeração em vez de preencher buracos.

        Mesma razão de `next_product_code`: um id reaproveitado faria duas
        movimentações diferentes dividirem a mesma identidade, e confirmar
        uma confirmaria a outra.
        """
        maior = 0
        for linha in self._movements:
            sufixo = str(linha.get("id", ""))[len(ID_PREFIX):]
            if str(linha.get("id", "")).startswith(ID_PREFIX) and sufixo.isdigit():
                maior = max(maior, int(sufixo))
        return f"{ID_PREFIX}{maior + 1:0{ID_DIGITS}d}"
