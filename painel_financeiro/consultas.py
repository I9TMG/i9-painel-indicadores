"""
Consultas SQL dos painéis Financeiros.

- Somente leitura. Mesma lógica de `Financeiro/consultas_indicadores_financeiro.sql`.
- Contas a pagar: financeiro_contapagar + baixas (tabelas tipadas do sistema).
- Contas a receber: "Omie".contas_receber (texto, convertido por paineis.omie).

REGRAS (diagnóstico do banco real, 27/11/2026):
- Pagar: saldo = valor_pagar do Omie (bate com documento − baixas em 98% dos títulos); se vazio,
  documento − baixas. Status PAGO/LIQUIDADO zeram o saldo; cancelados ficam de fora.
  As baixas (pagamentos) só existem a partir de 03/08/2026: o gráfico de pagamentos começa aí.
- Receber: em aberto = status diferente de RECEBIDO, LIQUIDADO e CANCELADO (status vistos: RECEBIDO,
  A VENCER, CANCELADO).
- Datas e valores do Omie vêm como texto dd/mm/aaaa e 1234.56 (confirmado).
"""
from paineis import omie
from paineis.base import consultar

from .conf import config

RECEBER_ENCERRADO = ("RECEBIDO", "LIQUIDADO", "CANCELADO")
PAGAR_ENCERRADO = ("PAGO", "LIQUIDADO")   # confirmar com o diagnóstico 0b (status do pagar)

_PAGAR = """
    SELECT c.*,
           CASE WHEN UPPER(TRIM(c.status_titulo)) IN ({encerrado}) THEN 0
                ELSE COALESCE(c.valor_pagar,
                              c.valor_documento - COALESCE((SELECT SUM(b.valor_movimento) FROM financeiro_baixacontapagar b
                                                            WHERE b.conta_pagar_id = c.id), 0)) END AS saldo
    FROM financeiro_contapagar c
    WHERE LEFT(UPPER(c.status_titulo), 8) <> 'CANCELAD'
""".format(encerrado=", ".join(f"'{s}'" for s in PAGAR_ENCERRADO))

_RECEBER = f"""
    SELECT o.codigo_cliente_fornecedor, o.codigo_projeto, o.codigo_categoria,
           {omie.data('o.data_vencimento')} AS vencimento,
           {omie.data('o.data_emissao')} AS emissao,
           {omie.valor('o.valor_documento')} AS valor,
           {omie.status('o.status_titulo')} AS status
    FROM "Omie".contas_receber o
"""
_ABERTO_R = "status NOT IN (" + ", ".join(f"'{s}'" for s in RECEBER_ENCERRADO) + ")"

_FAIXAS_ATRASO = """
    CASE WHEN CURRENT_DATE - vencimento <= 30 THEN 'Até 30 dias'
         WHEN CURRENT_DATE - vencimento <= 60 THEN '31 a 60 dias'
         WHEN CURRENT_DATE - vencimento <= 90 THEN '61 a 90 dias'
         ELSE 'Mais de 90 dias' END
"""
_ORDEM_FAIXAS = ["Até 30 dias", "31 a 60 dias", "61 a 90 dias", "Mais de 90 dias"]


def _consultar(sql, params=None):
    return consultar(config("DB_ALIAS"), sql, params)


def _consultar_ou_vazio(sql):
    """Para consultas que leem JSON do Omie: se algum registro vier malformado, o cartão fica vazio
    em vez de derrubar a página inteira."""
    from django.db import DataError, OperationalError
    try:
        return _consultar(sql)
    except OperationalError:
        raise
    except DataError:
        return []


def _uma_linha(sql):
    linhas = _consultar(sql)
    return linhas[0] if linhas else {}


def _faixas(linhas):
    """Garante as 4 faixas na ordem, mesmo as vazias."""
    por_faixa = {l["faixa"]: l for l in linhas}
    return [por_faixa.get(f, {"faixa": f, "titulos": 0, "valor": 0}) for f in _ORDEM_FAIXAS]


# ---------------------------------------------------------------------------
# PAINEL: CONTAS A PAGAR
# ---------------------------------------------------------------------------
def painel_pagar():
    resumo = _uma_linha(f"""
        WITH t AS ({_PAGAR})
        SELECT
          COUNT(*) FILTER (WHERE saldo > 0)                                                        AS titulos_em_aberto,
          ROUND(COALESCE(SUM(saldo) FILTER (WHERE saldo > 0), 0), 2)                               AS valor_em_aberto,
          COUNT(*) FILTER (WHERE saldo > 0 AND data_vencimento < CURRENT_DATE)                     AS titulos_vencidos,
          ROUND(COALESCE(SUM(saldo) FILTER (WHERE saldo > 0 AND data_vencimento < CURRENT_DATE), 0), 2) AS valor_vencido,
          ROUND(COALESCE(SUM(saldo) FILTER (WHERE saldo > 0 AND data_vencimento BETWEEN CURRENT_DATE AND CURRENT_DATE + 7), 0), 2)  AS a_vencer_7_dias,
          ROUND(COALESCE(SUM(saldo) FILTER (WHERE saldo > 0 AND data_vencimento BETWEEN CURRENT_DATE AND CURRENT_DATE + 30), 0), 2) AS a_vencer_30_dias,
          (SELECT ROUND(COALESCE(SUM(valor_movimento), 0), 2) FROM financeiro_baixacontapagar
            WHERE data_pagamento >= date_trunc('month', CURRENT_DATE))                              AS pago_no_mes,
          (SELECT MAX(sincronizado_em) FROM financeiro_contapagar)                                  AS sincronizado_em,
          (SELECT COUNT(*) FROM financeiro_contapagar WHERE historico_tem_lacunas)                  AS com_lacunas,
          (SELECT MIN(data_pagamento) FROM financeiro_baixacontapagar)                              AS pagamentos_desde,
          COUNT(*) FILTER (WHERE saldo > 0 AND data_vencimento > CURRENT_DATE + 1095)              AS vencem_apos_3_anos
        FROM t
    """)

    atraso = _faixas(_consultar(f"""
        WITH t AS ({_PAGAR})
        SELECT {_FAIXAS_ATRASO.replace('vencimento', 'data_vencimento')} AS faixa,
               COUNT(*) AS titulos, ROUND(SUM(saldo), 2) AS valor
        FROM t WHERE saldo > 0 AND data_vencimento < CURRENT_DATE
        GROUP BY 1
    """))

    agenda = _consultar(f"""
        WITH t AS ({_PAGAR})
        SELECT s.semana::date AS semana, COUNT(t.id) AS titulos, ROUND(COALESCE(SUM(t.saldo), 0), 2) AS valor
        FROM generate_series(date_trunc('week', CURRENT_DATE), date_trunc('week', CURRENT_DATE) + INTERVAL '7 weeks',
                             INTERVAL '1 week') AS s (semana)
        LEFT JOIN t ON t.saldo > 0 AND t.data_vencimento >= s.semana AND t.data_vencimento < s.semana + INTERVAL '1 week'
        GROUP BY s.semana ORDER BY s.semana
    """)

    pagamentos = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          ROUND(COALESCE(SUM(b.valor_movimento), 0), 2) AS valor_pago,
          COUNT(b.id) AS baixas,
          ROUND(100.0 * COUNT(b.id) FILTER (WHERE b.data_pagamento <= c.data_vencimento) / NULLIF(COUNT(b.id), 0), 1) AS pct_em_dia
        FROM generate_series(GREATEST(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months',
                                      COALESCE(date_trunc('month', (SELECT MIN(data_pagamento) FROM financeiro_baixacontapagar)),
                                               date_trunc('month', CURRENT_DATE))),
                             date_trunc('month', CURRENT_DATE), INTERVAL '1 month') AS m (mes)
        LEFT JOIN financeiro_baixacontapagar b ON b.data_pagamento >= m.mes AND b.data_pagamento < m.mes + INTERVAL '1 month'
        LEFT JOIN financeiro_contapagar c ON c.id = b.conta_pagar_id
        GROUP BY m.mes ORDER BY m.mes
    """)

    fornecedores = _consultar(f"""
        WITH t AS ({_PAGAR})
        SELECT COALESCE(NULLIF(TRIM(f.nome_fantasia), ''), f.razao_social) AS fornecedor,
          ROUND(COALESCE(SUM(t.saldo) FILTER (WHERE t.saldo > 0), 0), 2) AS em_aberto,
          ROUND(COALESCE(SUM(t.saldo) FILTER (WHERE t.saldo > 0 AND t.data_vencimento < CURRENT_DATE), 0), 2) AS vencido,
          ROUND(COALESCE(SUM(t.saldo) FILTER (WHERE t.saldo > 0 AND t.data_vencimento >= CURRENT_DATE), 0), 2) AS a_vencer,
          (SELECT ROUND(COALESCE(SUM(b.valor_movimento), 0), 2) FROM financeiro_baixacontapagar b
             JOIN financeiro_contapagar c2 ON c2.id = b.conta_pagar_id
            WHERE c2.fornecedor_id = f.id AND b.data_pagamento >= CURRENT_DATE - 365) AS pago_12m
        FROM financeiro_fornecedor f JOIN t ON t.fornecedor_id = f.id
        GROUP BY f.id, f.nome_fantasia, f.razao_social
        ORDER BY em_aberto DESC, pago_12m DESC
        LIMIT 15
    """)

    prazo = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(c.id) AS titulos,
          ROUND(AVG(c.data_vencimento - c.data_emissao)::numeric, 1) AS prazo_medio_dias,
          COUNT(c.id) FILTER (WHERE c.pago_com_cartao) AS com_cartao
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN financeiro_contapagar c
          ON c.data_emissao >= m.mes AND c.data_emissao < m.mes + INTERVAL '1 month' AND c.data_vencimento >= c.data_emissao
        GROUP BY m.mes ORDER BY m.mes
    """)

    categorias = _consultar(f"""
        WITH t AS ({_PAGAR})
        SELECT COALESCE(NULLIF(TRIM(o.codigo_categoria), ''), 'Sem categoria') AS categoria,
          COUNT(*) AS titulos, ROUND(SUM(t.valor_documento), 2) AS valor
        FROM t JOIN "Omie".contas_pagar o ON o.codigo_lancamento_omie = t.codigo_lancamento_omie::text
        WHERE t.data_vencimento >= CURRENT_DATE - 365 AND t.data_vencimento <= CURRENT_DATE
        GROUP BY 1 ORDER BY valor DESC LIMIT 15
    """)

    # Rateio por departamento: "Omie".contas_pagar.distribuicao é um JSON (texto) com
    # cCodDep, cDesDep, nValDep e nPerDep por departamento.
    departamentos = _consultar_ou_vazio(f"""
        WITH t AS ({_PAGAR}),
        o AS (
          SELECT t.valor_documento, o.distribuicao::jsonb AS dist
          FROM t JOIN "Omie".contas_pagar o ON o.codigo_lancamento_omie = t.codigo_lancamento_omie::text
          WHERE t.data_vencimento >= CURRENT_DATE - 365 AND t.data_vencimento <= CURRENT_DATE
            AND o.distribuicao LIKE '[{{%'
        )
        SELECT COALESCE(NULLIF(TRIM(e->>'cDesDep'), ''), 'Departamento ' || (e->>'cCodDep')) AS departamento,
          COUNT(*) AS titulos,
          ROUND(SUM(CASE WHEN (e->>'nValDep') ~ '^-?[0-9.]+$' THEN (e->>'nValDep')::numeric
                         WHEN (e->>'nPerDep') ~ '^-?[0-9.]+$' THEN o.valor_documento * (e->>'nPerDep')::numeric / 100 END), 2) AS valor
        FROM o CROSS JOIN LATERAL jsonb_array_elements(o.dist) AS e
        GROUP BY 1 ORDER BY valor DESC NULLS LAST LIMIT 15
    """)

    return {"resumo": resumo, "atraso": atraso, "agenda": agenda, "pagamentos": pagamentos,
            "fornecedores": fornecedores, "prazo": prazo, "categorias": categorias, "departamentos": departamentos}


# ---------------------------------------------------------------------------
# PAINEL: CONTAS A RECEBER
# ---------------------------------------------------------------------------
def painel_receber():
    resumo = _uma_linha(f"""
        WITH r AS ({_RECEBER})
        SELECT
          COUNT(*) FILTER (WHERE {_ABERTO_R})                                                         AS titulos_em_aberto,
          ROUND(COALESCE(SUM(valor) FILTER (WHERE {_ABERTO_R}), 0), 2)                                AS valor_em_aberto,
          COUNT(*) FILTER (WHERE {_ABERTO_R} AND vencimento < CURRENT_DATE)                           AS titulos_vencidos,
          ROUND(COALESCE(SUM(valor) FILTER (WHERE {_ABERTO_R} AND vencimento < CURRENT_DATE), 0), 2)  AS valor_vencido,
          ROUND(COALESCE(SUM(valor) FILTER (WHERE {_ABERTO_R} AND vencimento BETWEEN CURRENT_DATE AND CURRENT_DATE + 30), 0), 2) AS a_receber_30_dias,
          ROUND(100.0 * SUM(valor) FILTER (WHERE {_ABERTO_R} AND vencimento < CURRENT_DATE)
                / NULLIF(SUM(valor) FILTER (WHERE {_ABERTO_R}), 0), 1)                                AS pct_vencido,
          COUNT(*) FILTER (WHERE vencimento IS NULL)                                                  AS datas_nao_reconhecidas,
          COUNT(*) FILTER (WHERE valor IS NULL)                                                       AS valores_nao_reconhecidos,
          (SELECT MAX(atualizado_em) FROM "Omie".contas_receber)                                      AS atualizado_em
        FROM r
    """)

    atraso = _faixas(_consultar(f"""
        WITH r AS ({_RECEBER})
        SELECT {_FAIXAS_ATRASO} AS faixa, COUNT(*) AS titulos, ROUND(SUM(valor), 2) AS valor
        FROM r WHERE {_ABERTO_R} AND vencimento < CURRENT_DATE
        GROUP BY 1
    """))

    agenda = _consultar(f"""
        WITH r AS ({_RECEBER})
        SELECT s.semana::date AS semana, COUNT(r.valor) AS titulos, ROUND(COALESCE(SUM(r.valor), 0), 2) AS valor
        FROM generate_series(date_trunc('week', CURRENT_DATE), date_trunc('week', CURRENT_DATE) + INTERVAL '7 weeks',
                             INTERVAL '1 week') AS s (semana)
        LEFT JOIN r ON r.{_ABERTO_R} AND r.vencimento >= s.semana AND r.vencimento < s.semana + INTERVAL '1 week'
        GROUP BY s.semana ORDER BY s.semana
    """)

    clientes = _consultar(f"""
        WITH r AS ({_RECEBER})
        SELECT COALESCE(NULLIF(TRIM(c.nome_fantasia), ''), c.razao_social, 'Cliente ' || r.codigo_cliente_fornecedor) AS cliente,
          COUNT(*) AS titulos, ROUND(COALESCE(SUM(r.valor), 0), 2) AS em_aberto,
          ROUND(COALESCE(SUM(r.valor) FILTER (WHERE r.vencimento < CURRENT_DATE), 0), 2) AS vencido
        FROM r LEFT JOIN "Omie".clientes c ON c.codigo_cliente_omie = r.codigo_cliente_fornecedor
        WHERE r.{_ABERTO_R}
        GROUP BY 1 ORDER BY em_aberto DESC LIMIT 15
    """)

    faturamento = _consultar(f"""
        WITH r AS ({_RECEBER})
        SELECT to_char(m.mes, 'YYYY-MM') AS mes, COUNT(r.valor) AS titulos, ROUND(COALESCE(SUM(r.valor), 0), 2) AS valor
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN r ON r.status <> 'CANCELADO' AND r.emissao >= m.mes AND r.emissao < m.mes + INTERVAL '1 month'
        GROUP BY m.mes ORDER BY m.mes
    """)

    projetos = _consultar(f"""
        WITH r AS ({_RECEBER})
        SELECT COALESCE(p.nome, NULLIF(NULLIF(TRIM(r.codigo_projeto), ''), '0'), 'Sem projeto') AS projeto,
          COUNT(*) AS titulos, ROUND(COALESCE(SUM(r.valor), 0), 2) AS valor,
          ROUND(COALESCE(SUM(r.valor) FILTER (WHERE r.{_ABERTO_R}), 0), 2) AS em_aberto
        FROM r LEFT JOIN "Omie".projetos p ON p.codigo = r.codigo_projeto
        WHERE r.status <> 'CANCELADO' AND r.vencimento >= CURRENT_DATE - 365
        GROUP BY 1 ORDER BY valor DESC LIMIT 15
    """)

    return {"resumo": resumo, "atraso": atraso, "agenda": agenda, "clientes": clientes,
            "faturamento": faturamento, "projetos": projetos}


# ---------------------------------------------------------------------------
# PAINEL: FLUXO DE CAIXA PREVISTO
# ---------------------------------------------------------------------------
def painel_fluxo():
    semanas = _consultar(f"""
        WITH pagar AS ({_PAGAR}),
             receber AS ({_RECEBER})
        SELECT s.semana::date AS semana,
          (SELECT ROUND(COALESCE(SUM(valor), 0), 2) FROM receber
            WHERE {_ABERTO_R} AND vencimento >= s.semana AND vencimento < s.semana + INTERVAL '1 week')        AS entradas,
          (SELECT ROUND(COALESCE(SUM(saldo), 0), 2) FROM pagar
            WHERE saldo > 0 AND data_vencimento >= s.semana AND data_vencimento < s.semana + INTERVAL '1 week') AS saidas
        FROM generate_series(date_trunc('week', CURRENT_DATE), date_trunc('week', CURRENT_DATE) + INTERVAL '11 weeks',
                             INTERVAL '1 week') AS s (semana)
        ORDER BY s.semana
    """)
    acumulado = 0
    for s in semanas:
        s["saldo"] = round((s["entradas"] or 0) - (s["saidas"] or 0), 2)
        acumulado += s["saldo"]
        s["saldo_acumulado"] = round(acumulado, 2)

    vencidos = _uma_linha(f"""
        WITH pagar AS ({_PAGAR}),
             receber AS ({_RECEBER})
        SELECT
          (SELECT ROUND(COALESCE(SUM(valor), 0), 2) FROM receber
            WHERE {_ABERTO_R} AND vencimento < date_trunc('week', CURRENT_DATE)) AS receber_vencido,
          (SELECT ROUND(COALESCE(SUM(saldo), 0), 2) FROM pagar
            WHERE saldo > 0 AND data_vencimento < date_trunc('week', CURRENT_DATE)) AS pagar_vencido
    """)

    return {"semanas": semanas, "vencidos": vencidos}


PAINEIS = {"pagar": painel_pagar, "receber": painel_receber, "fluxo": painel_fluxo}
