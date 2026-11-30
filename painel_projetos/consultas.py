"""
Consultas SQL dos painéis de Projetos.

- Somente leitura. Mesma lógica de `Projetos/consultas_indicadores_projetos.sql`.
- Custos: tabelas compras_pms* (PMS), sempre na MAIOR revisão de cada (filial, projeto).
- Produção: engenharia_estruturaproduto, na importação mais recente.

DIAGNÓSTICO DO BANCO REAL (27/11/2026):
- 41 projetos no PMS, todos com uma só revisão (a "maior revisão" é a única). PMS atualizado em 08/07/2026.
- O custo previsto está em compras_pmscustotarefa (em compras_pmstarefa ele não serve para a curva).
- Há tarefas com datas fictícias (até 31/12/2050): ficam fora da curva planejada (fim > hoje + 10 anos
  ou início antes de 2000) e o painel informa quanto ficou de fora.
- Estrutura de produto: cada linha tem um horário de importação diferente; a "importação mais recente"
  é o DIA mais recente. "VO" = produto final.
- Códigos de projeto do PMS = os das compras (37 de 41); o Omie usa outros códigos.
"""
from paineis.base import consultar

from .conf import config

_ULT = "SELECT filial, projeto, MAX(revisao) AS revisao FROM compras_pmsprojeto GROUP BY filial, projeto"
_ESTRUTURA = """
    SELECT * FROM engenharia_estruturaproduto
    WHERE data_importacao::date = (SELECT MAX(data_importacao)::date FROM engenharia_estruturaproduto)
"""
# Datas de tarefa usadas na curva planejada (descarta datas fictícias)
_DATAS_VALIDAS = "c.data_inicio_prevista >= DATE '2000-01-01' AND c.data_fim_prevista <= CURRENT_DATE + 3650"
_PCT_PRODUZIDO = """ROUND(100 * SUM(e.quantidade_necessaria_filho - LEAST(e.falta_produzir, e.quantidade_necessaria_filho))
                    / NULLIF(SUM(e.quantidade_necessaria_filho), 0), 1)"""


def _consultar(sql, params=None):
    return consultar(config("DB_ALIAS"), sql, params)


def _uma_linha(sql, params=None):
    linhas = _consultar(sql, params)
    return linhas[0] if linhas else {}


def projetos_disponiveis():
    return _consultar(f"""
        SELECT p.filial || '|' || p.projeto AS chave, p.filial, p.projeto, p.revisao, p.descricao
        FROM compras_pmsprojeto p JOIN ({_ULT}) u USING (filial, projeto, revisao)
        ORDER BY p.projeto, p.filial
    """)


# ---------------------------------------------------------------------------
# PAINEL: CUSTOS DOS PROJETOS
# ---------------------------------------------------------------------------
def painel_custos(projeto=None):
    lista = projetos_disponiveis()
    escolhido = next((p for p in lista if p["chave"] == projeto), None)
    # filtro opcional por projeto (parâmetros, nunca texto do usuário no SQL)
    filtro = "AND c.filial = %(filial)s AND c.projeto = %(projeto)s" if escolhido else ""
    p = {"filial": escolhido["filial"], "projeto": escolhido["projeto"]} if escolhido else None

    por_projeto = _consultar(f"""
        SELECT c.filial || '|' || c.projeto AS chave, c.projeto, MAX(pr.descricao) AS descricao, c.revisao,
          ROUND(SUM(c.custo_previsto), 2) AS previsto, ROUND(SUM(c.custo_realizado), 2) AS realizado,
          ROUND(SUM(c.custo_empenhado), 2) AS empenhado,
          ROUND(SUM(c.custo_previsto - c.custo_realizado - c.custo_empenhado), 2) AS saldo,
          ROUND(100 * SUM(c.custo_realizado + c.custo_empenhado) / NULLIF(SUM(c.custo_previsto), 0), 1) AS pct_comprometido,
          COUNT(*) FILTER (WHERE c.custo_realizado + c.custo_empenhado > c.custo_previsto) AS tarefas_estouradas
        FROM compras_pmscustotarefa c
        JOIN ({_ULT}) u USING (filial, projeto, revisao)
        JOIN compras_pmsprojeto pr USING (filial, projeto, revisao)
        GROUP BY c.filial, c.projeto, c.revisao
        ORDER BY previsto DESC
    """)
    linhas = [l for l in por_projeto if not escolhido or l["chave"] == escolhido["chave"]]
    soma = lambda campo: round(sum(l[campo] or 0 for l in linhas), 2)
    resumo = {
        "projetos": len(linhas), "previsto": soma("previsto"), "realizado": soma("realizado"), "empenhado": soma("empenhado"),
        "acima_do_previsto": sum(1 for l in linhas if (l["realizado"] or 0) + (l["empenhado"] or 0) > (l["previsto"] or 0)),
    }
    resumo["pct_comprometido"] = (round(100 * (resumo["realizado"] + resumo["empenhado"]) / resumo["previsto"], 1)
                                  if resumo["previsto"] else None)

    curva = _consultar(f"""
        WITH ult AS ({_ULT}),
        tarefas AS (
          SELECT c.data_inicio_prevista AS ini, c.data_fim_prevista AS fim, ct.custo_previsto
          FROM compras_pmstarefa c JOIN ult USING (filial, projeto, revisao)
          JOIN compras_pmscustotarefa ct USING (filial, projeto, revisao, tarefa)
          WHERE c.data_fim_prevista >= c.data_inicio_prevista AND ct.custo_previsto > 0 AND {_DATAS_VALIDAS} {filtro}
        ),
        realizado AS (
          SELECT date_trunc('month', c.competencia)::date AS mes, SUM(c.custo_realizado) AS realizado, SUM(c.custo_empenhado) AS empenhado
          FROM compras_pmscustotemporalmensal c JOIN ult USING (filial, projeto, revisao)
          WHERE TRUE {filtro}
          GROUP BY 1
        ),
        limites AS (
          SELECT LEAST((SELECT MIN(ini) FROM tarefas), (SELECT MIN(mes) FROM realizado)) AS ini,
                 GREATEST((SELECT MAX(fim) FROM tarefas), (SELECT MAX(mes) FROM realizado)) AS fim
        ),
        meses AS (
          SELECT generate_series(date_trunc('month', l.ini), date_trunc('month', l.fim), INTERVAL '1 month')::date AS mes
          FROM limites l WHERE l.ini IS NOT NULL
        ),
        planejado AS (
          SELECT m.mes, SUM(t.custo_previsto
                 * (LEAST(t.fim, (m.mes + INTERVAL '1 month - 1 day')::date) - GREATEST(t.ini, m.mes) + 1)
                 / (t.fim - t.ini + 1)) AS valor
          FROM meses m JOIN tarefas t ON t.ini <= (m.mes + INTERVAL '1 month - 1 day')::date AND t.fim >= m.mes
          GROUP BY m.mes
        )
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          ROUND(COALESCE(p.valor, 0), 2) AS planejado, ROUND(COALESCE(r.realizado, 0), 2) AS realizado,
          ROUND(COALESCE(r.empenhado, 0), 2) AS empenhado,
          ROUND(SUM(COALESCE(p.valor, 0)) OVER (ORDER BY m.mes), 2) AS planejado_acumulado,
          CASE WHEN m.mes <= CURRENT_DATE THEN ROUND(SUM(COALESCE(r.realizado, 0)) OVER (ORDER BY m.mes), 2) END AS realizado_acumulado
        FROM meses m LEFT JOIN planejado p ON p.mes = m.mes LEFT JOIN realizado r ON r.mes = m.mes
        ORDER BY m.mes
    """, p)

    fora_da_curva = _uma_linha(f"""
        SELECT COUNT(*) AS tarefas, ROUND(COALESCE(SUM(ct.custo_previsto), 0), 2) AS valor
        FROM compras_pmscustotarefa ct JOIN ({_ULT}) u USING (filial, projeto, revisao)
        LEFT JOIN compras_pmstarefa c USING (filial, projeto, revisao, tarefa)
        WHERE ct.custo_previsto > 0
          AND NOT COALESCE(c.data_fim_prevista >= c.data_inicio_prevista AND {_DATAS_VALIDAS}, FALSE)
          {filtro.replace("c.", "ct.")}
    """, p)

    estouros = _consultar(f"""
        SELECT c.projeto, c.tarefa, t.descricao, e.descricao AS pacote,
          ROUND(c.custo_previsto, 2) AS previsto, ROUND(c.custo_realizado + c.custo_empenhado, 2) AS comprometido,
          ROUND(c.custo_realizado + c.custo_empenhado - c.custo_previsto, 2) AS estouro
        FROM compras_pmscustotarefa c
        JOIN ({_ULT}) u USING (filial, projeto, revisao)
        LEFT JOIN compras_pmstarefa t USING (filial, projeto, revisao, tarefa)
        LEFT JOIN compras_pmsedt e ON (e.filial, e.projeto, e.revisao, e.edt) = (c.filial, c.projeto, c.revisao, c.edt)
        WHERE c.custo_realizado + c.custo_empenhado > c.custo_previsto {filtro}
        ORDER BY estouro DESC LIMIT 20
    """, p)

    filtro_compras = "AND TRIM(o.projeto_cod) = %(projeto)s" if escolhido else ""
    compras = _consultar(f"""
        SELECT COALESCE(NULLIF(TRIM(o.projeto_cod), ''), 'Sem projeto') AS projeto,
          COUNT(*) FILTER (WHERE o.qtd_pedida = 0 AND o.saldo_a_comprar > 0) AS aguardando_pedido,
          COUNT(*) FILTER (WHERE o.qtd_pedida > 0 AND o.qtd_recebida < o.qtd_pedida
                             AND NOT COALESCE(o.previsao_entrega < CURRENT_DATE, FALSE)) AS aguardando_entrega,
          COUNT(*) FILTER (WHERE o.qtd_pedida > 0 AND o.qtd_recebida < o.qtd_pedida AND o.previsao_entrega < CURRENT_DATE) AS atrasados
        FROM compras_operacaocompras o
        WHERE TRIM(o.projeto_cod) IN (SELECT TRIM(projeto) FROM compras_pmsprojeto) {filtro_compras}
        GROUP BY 1
        HAVING COUNT(*) FILTER (WHERE (o.qtd_pedida = 0 AND o.saldo_a_comprar > 0) OR (o.qtd_pedida > 0 AND o.qtd_recebida < o.qtd_pedida)) > 0
        ORDER BY atrasados DESC, aguardando_entrega DESC, projeto
        LIMIT 15
    """, p)

    return {
        "projetos": [{"chave": l["chave"], "nome": f'{l["projeto"]} · {l["descricao"]}'} for l in lista],
        "projeto": escolhido["chave"] if escolhido else None,
        "resumo": resumo, "por_projeto": linhas, "curva": curva, "estouros": estouros, "compras": compras,
        "fora_da_curva": fora_da_curva,
        "compras_ate": _uma_linha("""SELECT GREATEST(MAX(emissao_sc), MAX(emissao_ultimo_pedido), MAX(ultima_entrega_real)) AS ate
                                     FROM compras_operacaocompras""").get("ate"),
        "atualizado_em": _uma_linha("SELECT MAX(atualizado_em) AS em FROM compras_pmscustotarefa").get("em"),
    }


# ---------------------------------------------------------------------------
# PAINEL: PRODUÇÃO
# ---------------------------------------------------------------------------
def painel_producao():
    resumo = _uma_linha(f"""
        SELECT MAX(e.data_importacao) AS importado_em, COUNT(DISTINCT e.codigo_vo) AS produtos_finais, COUNT(*) AS itens,
          {_PCT_PRODUZIDO} AS pct_produzido,
          COUNT(*) FILTER (WHERE e.falta_produzir > 0) AS itens_com_falta,
          COUNT(*) FILTER (WHERE e.falta_produzir > 0 AND e.quantidade_em_op = 0) AS sem_op
        FROM ({_ESTRUTURA}) e
    """)

    produtos = _consultar(f"""
        SELECT e.codigo_vo, MAX(e.descricao_vo) AS produto, COUNT(*) AS itens, {_PCT_PRODUZIDO} AS pct_produzido,
          COUNT(*) FILTER (WHERE e.falta_produzir > 0) AS itens_com_falta,
          COUNT(*) FILTER (WHERE e.falta_produzir > 0 AND e.quantidade_em_op = 0) AS sem_op
        FROM ({_ESTRUTURA}) e
        GROUP BY e.codigo_vo ORDER BY pct_produzido ASC, itens DESC
    """)

    sem_op = _consultar(f"""
        SELECT e.descricao_vo AS produto, e.descricao_pai AS conjunto, e.codigo_filho AS codigo, e.descricao_filho AS item,
          e.quantidade_necessaria_filho AS necessario, e.falta_produzir AS falta
        FROM ({_ESTRUTURA}) e
        WHERE e.falta_produzir > 0 AND e.quantidade_em_op = 0
        ORDER BY e.falta_produzir DESC, e.descricao_vo LIMIT 50
    """)

    historico = _consultar(f"""
        SELECT e.data_importacao::date AS importacao, COUNT(*) AS itens, {_PCT_PRODUZIDO} AS pct_produzido
        FROM engenharia_estruturaproduto e
        GROUP BY 1 ORDER BY 1 DESC LIMIT 30
    """)
    historico.reverse()

    return {"resumo": resumo, "produtos": produtos, "sem_op": sem_op, "historico": historico}


PAINEIS = {"custos": painel_custos, "producao": painel_producao}
