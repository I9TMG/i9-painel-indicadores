"""
Consultas SQL dos painéis de Compras.

- Somente leitura. Mesma lógica de `Compras/consultas_indicadores_compras.sql`.

DIAGNÓSTICO DO BANCO REAL (27/11/2026): 5.908 itens de SC (11/2024 a 08/2026, a importação parou em
agosto), 28 notas do Omie (desde 03/11/2026), 5 avaliações com notas de 0 a 10.

REGRAS:
- Situação do item de SC calculada pelas quantidades:
    aguardando pedido  = nada pedido e ainda há saldo a comprar
    aguardando entrega = pedido feito e recebido < pedido
    atrasado           = aguardando entrega com previsão já vencida
- Nota válida = não cancelada e não denegada.
"""
from paineis.base import consultar

from .conf import config

_AGUARDA_PEDIDO = "(o.qtd_pedida = 0 AND o.saldo_a_comprar > 0)"
_AGUARDA_ENTREGA = "(o.qtd_pedida > 0 AND o.qtd_recebida < o.qtd_pedida)"
_ATRASADO = f"({_AGUARDA_ENTREGA} AND o.previsao_entrega < CURRENT_DATE)"
_NOTA_VALIDA = "NOT COALESCE(d.cancelado, FALSE) AND NOT COALESCE(d.denegado, FALSE)"
_ITEM_VALIDO = "NOT COALESCE(i.ignorado, FALSE)"
_TEM_PENDENCIA = "i.pendencias NOT IN ('[]'::jsonb, '{}'::jsonb, 'null'::jsonb)"

ESCALA_NOTAS = (0, 10)
PENDENCIAS = {
    "SEM_PEDIDO_CODIGO_OMIE": "Sem pedido de compra vinculado",
    "SEM_PEDIDO_LINHA_CODIGO_OMIE": "Sem item do pedido vinculado",
    "SEM_PRODUTO_CODIGO_OMIE": "Produto não cadastrado no Omie",
}


def _consultar(sql, params=None):
    return consultar(config("DB_ALIAS"), sql, params)


def _uma_linha(sql):
    linhas = _consultar(sql)
    return linhas[0] if linhas else {}


def atualidade():
    """Última importação de cada fonte (aparece em todas as páginas de Compras)."""
    return _consultar("""
        SELECT nome, MAX(finalizado_em) FILTER (WHERE erro = '') AS ultima_ok,
          (ARRAY_AGG(status ORDER BY iniciado_em DESC))[1] AS status_ultima,
          (ARRAY_AGG(erro <> '' ORDER BY iniciado_em DESC))[1] AS ultima_com_erro
        FROM compras_comprassynclog GROUP BY nome ORDER BY nome
    """)


# ---------------------------------------------------------------------------
# PAINEL: SOLICITAÇÕES, PEDIDOS E ENTREGAS
# ---------------------------------------------------------------------------
def painel_entregas():
    resumo = _uma_linha(f"""
        SELECT
          COUNT(*) FILTER (WHERE {_AGUARDA_PEDIDO})  AS aguardando_pedido,
          COUNT(*) FILTER (WHERE {_AGUARDA_ENTREGA}) AS aguardando_entrega,
          COUNT(*) FILTER (WHERE {_ATRASADO})        AS atrasados,
          ROUND(100.0 * COUNT(*) FILTER (WHERE o.ultima_entrega_real <= o.previsao_entrega AND o.ultima_entrega_real >= CURRENT_DATE - 365)
                / NULLIF(COUNT(*) FILTER (WHERE o.ultima_entrega_real IS NOT NULL AND o.previsao_entrega IS NOT NULL
                                            AND o.ultima_entrega_real >= CURRENT_DATE - 365), 0), 1) AS pct_no_prazo_12m,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY o.emissao_ultimo_pedido - o.emissao_sc)
                 FILTER (WHERE o.emissao_ultimo_pedido >= o.emissao_sc AND o.emissao_sc >= CURRENT_DATE - 365))::numeric, 0) AS dias_sc_pedido,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY o.ultima_entrega_real - o.emissao_ultimo_pedido)
                 FILTER (WHERE o.ultima_entrega_real >= o.emissao_ultimo_pedido AND o.emissao_ultimo_pedido >= CURRENT_DATE - 365))::numeric, 0) AS dias_pedido_entrega,
          GREATEST(MAX(o.emissao_sc), MAX(o.emissao_ultimo_pedido), MAX(o.ultima_entrega_real)) AS dados_ate
        FROM compras_operacaocompras o
    """)

    mensal = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(o.id) AS solicitados,
          COUNT(o.id) FILTER (WHERE o.qtd_pedida > 0) AS pedidos,
          ROUND(AVG(o.emissao_ultimo_pedido - o.emissao_sc) FILTER (WHERE o.emissao_ultimo_pedido >= o.emissao_sc)::numeric, 1) AS dias_ate_pedido
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN compras_operacaocompras o ON o.emissao_sc >= m.mes AND o.emissao_sc < m.mes + INTERVAL '1 month'
        GROUP BY m.mes ORDER BY m.mes
    """)

    pontualidade = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(o.id) FILTER (WHERE o.ultima_entrega_real <= o.previsao_entrega) AS no_prazo,
          COUNT(o.id) FILTER (WHERE o.ultima_entrega_real >  o.previsao_entrega) AS atrasadas,
          COUNT(o.id) FILTER (WHERE o.previsao_entrega IS NULL)                  AS sem_previsao
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN compras_operacaocompras o ON o.ultima_entrega_real >= m.mes AND o.ultima_entrega_real < m.mes + INTERVAL '1 month'
        GROUP BY m.mes ORDER BY m.mes
    """)

    fornecedores = _consultar(f"""
        SELECT COALESCE(NULLIF(TRIM(o.nome_fornecedor), ''), 'Sem fornecedor') AS fornecedor,
          COUNT(*) FILTER (WHERE {_AGUARDA_ENTREGA}) AS aguardando_entrega,
          COUNT(*) FILTER (WHERE {_ATRASADO})        AS atrasados,
          COUNT(*) FILTER (WHERE o.ultima_entrega_real >= CURRENT_DATE - 365 AND o.previsao_entrega IS NOT NULL) AS entregas_12m,
          ROUND(100.0 * COUNT(*) FILTER (WHERE o.ultima_entrega_real >= CURRENT_DATE - 365 AND o.ultima_entrega_real <= o.previsao_entrega)
                / NULLIF(COUNT(*) FILTER (WHERE o.ultima_entrega_real >= CURRENT_DATE - 365 AND o.previsao_entrega IS NOT NULL), 0), 1) AS pct_no_prazo
        FROM compras_operacaocompras o
        GROUP BY 1
        HAVING COUNT(*) FILTER (WHERE {_AGUARDA_ENTREGA}) > 0 OR COUNT(*) FILTER (WHERE o.ultima_entrega_real >= CURRENT_DATE - 365) > 0
        ORDER BY atrasados DESC, aguardando_entrega DESC, fornecedor
        LIMIT 15
    """)

    def pendencias_por(expr):
        return _consultar(f"""
            SELECT {expr} AS nome,
              COUNT(*) FILTER (WHERE {_AGUARDA_PEDIDO})  AS aguardando_pedido,
              COUNT(*) FILTER (WHERE {_AGUARDA_ENTREGA} AND NOT {_ATRASADO}) AS aguardando_entrega_no_prazo,
              COUNT(*) FILTER (WHERE {_ATRASADO})        AS atrasados
            FROM compras_operacaocompras o
            GROUP BY 1
            HAVING COUNT(*) FILTER (WHERE {_AGUARDA_PEDIDO} OR {_AGUARDA_ENTREGA}) > 0
            ORDER BY atrasados DESC, aguardando_pedido DESC, nome
            LIMIT 15
        """)

    atrasados = _consultar(f"""
        SELECT o.num_sc, o.item_sc, o.descricao, COALESCE(NULLIF(TRIM(o.nome_fornecedor), ''), '—') AS fornecedor,
          COALESCE(NULLIF(TRIM(o.projeto_cod), ''), '—') AS projeto, o.previsao_entrega,
          CURRENT_DATE - o.previsao_entrega AS dias_atraso, o.qtd_pedida, o.qtd_recebida
        FROM compras_operacaocompras o
        WHERE {_ATRASADO}
        ORDER BY dias_atraso DESC
        LIMIT 50
    """)

    return {
        "resumo": resumo, "mensal": mensal, "pontualidade": pontualidade, "fornecedores": fornecedores,
        "por_tipo": pendencias_por("COALESCE(NULLIF(TRIM(o.tipo_produto), ''), 'Não informado')"),
        "por_projeto": pendencias_por("COALESCE(NULLIF(TRIM(o.projeto_cod), ''), 'Sem projeto')"),
        "atrasados": atrasados, "atualidade": atualidade(),
    }


# ---------------------------------------------------------------------------
# PAINEL: NOTAS DE COMPRA (Omie)
# ---------------------------------------------------------------------------
def painel_notas():
    mensal = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(DISTINCT d.id) AS notas, ROUND(COALESCE(SUM(i.valor_total), 0), 2) AS valor,
          COUNT(DISTINCT d.fornecedor_nome) AS fornecedores
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN compras_documentocompraomie d
          ON d.data_emissao_nfe >= m.mes AND d.data_emissao_nfe < m.mes + INTERVAL '1 month' AND {_NOTA_VALIDA}
        LEFT JOIN compras_itemcompraomie i ON i.documento_id = d.id AND {_ITEM_VALIDO}
        GROUP BY m.mes ORDER BY m.mes
    """)

    fornecedores = _consultar(f"""
        SELECT d.fornecedor_nome AS fornecedor, COUNT(DISTINCT d.id) AS notas, ROUND(SUM(i.valor_total), 2) AS valor,
          ROUND(100.0 * SUM(i.valor_total) / NULLIF(SUM(SUM(i.valor_total)) OVER (), 0), 1) AS pct
        FROM compras_documentocompraomie d JOIN compras_itemcompraomie i ON i.documento_id = d.id AND {_ITEM_VALIDO}
        WHERE d.data_emissao_nfe >= CURRENT_DATE - 365 AND {_NOTA_VALIDA}
        GROUP BY d.fornecedor_nome ORDER BY valor DESC NULLS LAST LIMIT 15
    """)

    produtos = _consultar(f"""
        SELECT COALESCE(p.descricao, i.descricao) AS produto, ROUND(SUM(i.quantidade), 2) AS quantidade, MAX(i.unidade) AS unidade,
          ROUND(SUM(i.valor_total), 2) AS valor, COUNT(DISTINCT d.fornecedor_nome) AS fornecedores
        FROM compras_itemcompraomie i
        JOIN compras_documentocompraomie d ON d.id = i.documento_id
        LEFT JOIN compras_produtoomie p ON p.codigo_omie = i.produto_codigo_omie
        WHERE d.data_emissao_nfe >= CURRENT_DATE - 365 AND {_NOTA_VALIDA} AND {_ITEM_VALIDO}
        GROUP BY 1 ORDER BY valor DESC NULLS LAST LIMIT 15
    """)

    situacao = _uma_linha(f"""
        SELECT
          COUNT(*) FILTER (WHERE NOT COALESCE(d.recebido, FALSE) AND {_NOTA_VALIDA})       AS nao_recebidas,
          COUNT(*) FILTER (WHERE d.devolvido OR d.devolvido_parcialmente)                   AS com_devolucao,
          COUNT(*) FILTER (WHERE d.cancelado OR d.denegado)                                 AS canceladas,
          (SELECT COUNT(DISTINCT i.documento_id) FROM compras_itemcompraomie i WHERE {_TEM_PENDENCIA}) AS com_pendencia,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY d.data_recebimento - d.data_emissao_nfe)
                 FILTER (WHERE d.data_recebimento >= d.data_emissao_nfe AND d.data_emissao_nfe >= CURRENT_DATE - 365))::numeric, 0) AS dias_ate_receber,
          (SELECT MAX(sincronizado_em) FROM compras_documentocompraomie) AS sincronizado_em
        FROM compras_documentocompraomie d
    """)

    tipos_pendencia = _consultar(f"""
        SELECT p.tipo, COUNT(DISTINCT i.id) AS itens, COUNT(DISTINCT i.documento_id) AS notas
        FROM compras_itemcompraomie i
        CROSS JOIN LATERAL jsonb_array_elements_text(CASE WHEN jsonb_typeof(i.pendencias) = 'array' THEN i.pendencias
                                                          ELSE '[]'::jsonb END) AS p (tipo)
        GROUP BY p.tipo ORDER BY itens DESC
    """)
    for t in tipos_pendencia:
        t["tipo"] = PENDENCIAS.get(t["tipo"], t["tipo"].replace("_", " ").capitalize())

    etapas = _consultar("""
        SELECT etapa_codigo AS etapa, COUNT(*) AS notas FROM compras_documentocompraomie
        WHERE data_emissao_nfe >= CURRENT_DATE - 365 GROUP BY 1 ORDER BY notas DESC
    """)

    return {"mensal": mensal, "fornecedores": fornecedores, "produtos": produtos, "situacao": situacao,
            "etapas": etapas, "tipos_pendencia": tipos_pendencia, "atualidade": atualidade()}


# ---------------------------------------------------------------------------
# PAINEL: AVALIAÇÃO DE FORNECEDORES
# ---------------------------------------------------------------------------
def painel_fornecedores():
    resumo = _uma_linha("""
        SELECT COUNT(DISTINCT a.id) AS avaliacoes, COUNT(DISTINCT a.cnpj) AS fornecedores,
          ROUND(AVG(r.nota)::numeric, 2) AS nota_media
        FROM compras_avaliacaofornecedor a JOIN compras_respostaavaliacao r ON r.avaliacao_id = a.id
        WHERE a.data_avaliacao >= CURRENT_DATE - 365
    """)

    resumo["escala_min"], resumo["escala_max"] = ESCALA_NOTAS

    perguntas = _consultar("""
        SELECT p.texto AS pergunta, COUNT(r.id) AS respostas, ROUND(AVG(r.nota)::numeric, 2) AS nota_media
        FROM compras_perguntaavaliacao p
        LEFT JOIN (compras_respostaavaliacao r
                   JOIN compras_avaliacaofornecedor a ON a.id = r.avaliacao_id AND a.data_avaliacao >= CURRENT_DATE - 365)
               ON r.pergunta_id = p.id
        WHERE p.ativa
        GROUP BY p.id, p.ordem, p.texto ORDER BY p.ordem
    """)

    ranking = _consultar("""
        SELECT a.nome_fornecedor AS fornecedor, COUNT(DISTINCT a.id) AS avaliacoes,
          ROUND(AVG(r.nota)::numeric, 2) AS nota_media, MIN(r.nota) AS pior_nota, MAX(a.data_avaliacao)::date AS ultima
        FROM compras_avaliacaofornecedor a JOIN compras_respostaavaliacao r ON r.avaliacao_id = a.id
        WHERE a.data_avaliacao >= CURRENT_DATE - 365
        GROUP BY a.cnpj, a.nome_fornecedor ORDER BY nota_media ASC, avaliacoes DESC
    """)

    mensal = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes, COUNT(DISTINCT a.id) AS avaliacoes, ROUND(AVG(r.nota)::numeric, 2) AS nota_media
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        LEFT JOIN compras_avaliacaofornecedor a ON a.data_avaliacao >= m.mes AND a.data_avaliacao < m.mes + INTERVAL '1 month'
        LEFT JOIN compras_respostaavaliacao r ON r.avaliacao_id = a.id
        GROUP BY m.mes ORDER BY m.mes
    """)

    tipos = _consultar("""
        SELECT COALESCE(NULLIF(TRIM(a.tipo_produto), ''), 'Não informado') AS tipo, COUNT(DISTINCT a.id) AS avaliacoes,
          ROUND(AVG(r.nota)::numeric, 2) AS nota_media
        FROM compras_avaliacaofornecedor a JOIN compras_respostaavaliacao r ON r.avaliacao_id = a.id
        WHERE a.data_avaliacao >= CURRENT_DATE - 365
        GROUP BY 1 ORDER BY avaliacoes DESC
    """)

    return {"resumo": resumo, "perguntas": perguntas, "ranking": ranking, "mensal": mensal, "tipos": tipos}


PAINEIS = {"entregas": painel_entregas, "notas": painel_notas, "fornecedores": painel_fornecedores}
