"""
Consultas SQL dos painéis de RH.

- Somente leitura (SELECT) sobre as tabelas rh_* que o sistema já mantém.
- Mesma lógica de `RH/consultas_indicadores_rh.sql`, validada no DBeaver.
- Compatível com PostgreSQL 12+ (EXTRACT sempre convertido para numeric).
- Recortes com menos de MIN_GRUPO pessoas são ocultados (LGPD).

Cada função `painel_*` devolve um dicionário pronto para virar JSON.
"""
from paineis.base import consultar

from .conf import config

# Rótulos de códigos do banco. Códigos sem rótulo confirmado aparecem como estão.
ROTULOS_CANDIDATURA = {
    "AP": "Aprovado",
    "RE": "Reprovado",
    # "NO": "?", "EA": "?", "ET": "?", "LG": "?"   ← confirmar com o RH / sistema
}
ROTULOS_STATUS_AVALIACAO = {
    "RASCUNHO": "Rascunho",
    "FINALIZADA": "Finalizada",
    "CIENCIA_PENDENTE": "Ciência pendente",
    "CIENCIA_PARCIAL": "Ciência parcial",
    "CIENCIA_CONCLUIDA": "Ciência concluída",
}

# Vínculo ativo na data de hoje (usado em vários painéis)
_ATIVO = "(v.data_demissao IS NULL OR v.data_demissao > CURRENT_DATE)"

# Avaliação válida para cálculo de notas
_AVALIACAO_VALIDA = """
    a.estado_reatribuicao <> 'SUBSTITUIDA'
    AND a.status IN ('FINALIZADA', 'CIENCIA_PENDENTE', 'CIENCIA_PARCIAL', 'CIENCIA_CONCLUIDA')
"""


# ---------------------------------------------------------------------------
# utilitários
# ---------------------------------------------------------------------------
def _consultar(sql, params=None):
    """Executa um SELECT na conexão do painel de RH e devolve lista de dicionários."""
    return consultar(config("DB_ALIAS"), sql, params)


def _uma_linha(sql, params=None):
    linhas = _consultar(sql, params)
    return linhas[0] if linhas else {}


def _ocultar_pequenos(linhas, campo_n, campo_rotulo):
    """Remove recortes com menos de MIN_GRUPO pessoas e informa quantos foram ocultados."""
    minimo = config("MIN_GRUPO")
    visiveis = [l for l in linhas if (l.get(campo_n) or 0) >= minimo]
    ocultos = [l[campo_rotulo] for l in linhas if (l.get(campo_n) or 0) < minimo]
    return visiveis, len(ocultos)


# ---------------------------------------------------------------------------
# PAINEL: PESSOAS E RETENÇÃO
# ---------------------------------------------------------------------------
def painel_pessoas():
    resumo = _uma_linha(f"""
        SELECT
            (SELECT COUNT(DISTINCT v.funcionario_id) FROM rh_vinculoempregaticio v WHERE {_ATIVO}) AS headcount,
            (SELECT ROUND(AVG((CURRENT_DATE - v.data_admissao) / 365.25)::numeric, 1)
               FROM rh_vinculoempregaticio v WHERE {_ATIVO}) AS tempo_casa_medio_anos,
            (SELECT COUNT(*) FROM rh_vinculoempregaticio
              WHERE data_admissao > CURRENT_DATE - INTERVAL '12 months' AND data_admissao <= CURRENT_DATE) AS admissoes_12m,
            (SELECT COUNT(*) FROM rh_vinculoempregaticio
              WHERE data_demissao > CURRENT_DATE - INTERVAL '12 months' AND data_demissao <= CURRENT_DATE) AS desligamentos_12m,
            (SELECT COUNT(*) FROM rh_vinculoempregaticio
              WHERE data_demissao > CURRENT_DATE - INTERVAL '12 months' AND data_demissao <= CURRENT_DATE
                AND data_demissao - data_admissao < 90) AS desligamentos_precoces_12m
    """)

    evolucao = _consultar("""
        WITH meses AS (
            SELECT m::date AS inicio, (m + INTERVAL '1 month' - INTERVAL '1 day')::date AS fim
            FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '23 months',
                                 date_trunc('month', CURRENT_DATE), INTERVAL '1 month') m
        ),
        mov AS (
            SELECT
                m.inicio AS mes,
                COUNT(*) FILTER (WHERE v.data_admissao <  m.inicio AND (v.data_demissao IS NULL OR v.data_demissao >= m.inicio)) AS hc_inicio,
                COUNT(*) FILTER (WHERE v.data_admissao <= m.fim    AND (v.data_demissao IS NULL OR v.data_demissao >  m.fim))    AS hc_fim,
                COUNT(*) FILTER (WHERE v.data_admissao BETWEEN m.inicio AND m.fim) AS admissoes,
                COUNT(*) FILTER (WHERE v.data_demissao BETWEEN m.inicio AND m.fim) AS desligamentos
            FROM meses m
            LEFT JOIN rh_vinculoempregaticio v ON TRUE
            GROUP BY m.inicio
        )
        SELECT mes, hc_fim AS headcount, admissoes, desligamentos,
               ROUND(100.0 * (admissoes + desligamentos) / 2 / NULLIF((hc_inicio + hc_fim) / 2.0, 0), 2) AS turnover_pct
        FROM mov ORDER BY mes
    """)
    ultimos12 = [m["turnover_pct"] for m in evolucao[-12:] if m["turnover_pct"] is not None]
    resumo["turnover_medio_mensal_12m"] = round(sum(ultimos12) / len(ultimos12), 2) if ultimos12 else None

    por_setor = _consultar(f"""
        SELECT COALESCE(s.nome, 'Sem lotação') AS setor, COUNT(DISTINCT v.funcionario_id) AS pessoas
        FROM rh_vinculoempregaticio v
        LEFT JOIN rh_lotacaoorganizacional l ON l.vinculo_id = v.id AND l.ativo
        LEFT JOIN core_setororganizacional s ON s.id = l.setor_id
        WHERE {_ATIVO}
        GROUP BY 1 ORDER BY pessoas DESC
    """)
    por_unidade = _consultar(f"""
        SELECT COALESCE(u.nome, 'Sem lotação') AS unidade, COUNT(DISTINCT v.funcionario_id) AS pessoas
        FROM rh_vinculoempregaticio v
        LEFT JOIN rh_lotacaoorganizacional l ON l.vinculo_id = v.id AND l.ativo
        LEFT JOIN rh_unidadeoperacional u ON u.id = l.unidade_operacional_id
        WHERE {_ATIVO}
        GROUP BY 1 ORDER BY pessoas DESC
    """)
    faixa_etaria = _consultar(f"""
        SELECT faixa, COUNT(*) AS pessoas FROM (
            SELECT CASE
                WHEN f.data_nascimento IS NULL THEN '6|Não informado'
                WHEN age(f.data_nascimento) < INTERVAL '25 years' THEN '1|Até 24'
                WHEN age(f.data_nascimento) < INTERVAL '35 years' THEN '2|25–34'
                WHEN age(f.data_nascimento) < INTERVAL '45 years' THEN '3|35–44'
                WHEN age(f.data_nascimento) < INTERVAL '55 years' THEN '4|45–54'
                ELSE '5|55+' END AS faixa
            FROM rh_vinculoempregaticio v JOIN rh_funcionario f ON f.id = v.funcionario_id
            WHERE {_ATIVO}
        ) x GROUP BY faixa ORDER BY faixa
    """)
    tempo_casa = _consultar(f"""
        SELECT faixa, COUNT(*) AS pessoas FROM (
            SELECT CASE
                WHEN age(v.data_admissao) < INTERVAL '6 months' THEN '1|< 6 meses'
                WHEN age(v.data_admissao) < INTERVAL '1 year'   THEN '2|6–12 meses'
                WHEN age(v.data_admissao) < INTERVAL '2 years'  THEN '3|1–2 anos'
                WHEN age(v.data_admissao) < INTERVAL '5 years'  THEN '4|2–5 anos'
                WHEN age(v.data_admissao) < INTERVAL '10 years' THEN '5|5–10 anos'
                ELSE '6|10+ anos' END AS faixa
            FROM rh_vinculoempregaticio v WHERE {_ATIVO}
        ) x GROUP BY faixa ORDER BY faixa
    """)
    for lista in (faixa_etaria, tempo_casa):
        for linha in lista:
            linha["faixa"] = linha["faixa"].split("|", 1)[1]

    # Gestores: usa rh_vinculogestao; se estiver vazia, o vínculo de avaliação
    gestores = _consultar("""
        SELECT g.nome_completo AS gestor, COUNT(*) AS subordinados
        FROM rh_vinculogestao vg JOIN rh_funcionario g ON g.id = vg.gestor_id
        WHERE vg.ativo GROUP BY 1 ORDER BY subordinados DESC, gestor
    """)
    fonte_gestores = "vínculo de gestão"
    if not gestores:
        gestores = _consultar("""
            SELECT g.nome_completo AS gestor, COUNT(*) AS subordinados
            FROM rh_vinculoavaliacaodesempenho va JOIN rh_funcionario g ON g.id = va.gestor_funcionario_id
            WHERE va.ativo GROUP BY 1 ORDER BY subordinados DESC, gestor
        """)
        fonte_gestores = "vínculo de avaliação de desempenho"

    deslig_mes = _consultar("""
        WITH meses AS (
            SELECT generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months',
                                   date_trunc('month', CURRENT_DATE), INTERVAL '1 month')::date AS mes
        )
        SELECT m.mes,
               COUNT(v.id) FILTER (WHERE v.data_demissao - v.data_admissao <  90) AS ate_90_dias,
               COUNT(v.id) FILTER (WHERE v.data_demissao - v.data_admissao >= 90) AS acima_90_dias
        FROM meses m
        LEFT JOIN rh_vinculoempregaticio v ON date_trunc('month', v.data_demissao) = m.mes
        GROUP BY m.mes ORDER BY m.mes
    """)
    deslig_setor = _consultar("""
        WITH ultima_lotacao AS (
            SELECT DISTINCT ON (l.vinculo_id) l.vinculo_id, l.setor_id
            FROM rh_lotacaoorganizacional l
            ORDER BY l.vinculo_id, l.ativo DESC, l.inicio_vigencia DESC NULLS LAST, l.id DESC
        )
        SELECT COALESCE(s.nome, 'Sem lotação') AS setor, COUNT(*) AS desligamentos
        FROM rh_vinculoempregaticio v
        LEFT JOIN ultima_lotacao ul ON ul.vinculo_id = v.id
        LEFT JOIN core_setororganizacional s ON s.id = ul.setor_id
        WHERE v.data_demissao > CURRENT_DATE - INTERVAL '12 months' AND v.data_demissao <= CURRENT_DATE
        GROUP BY 1 ORDER BY desligamentos DESC
    """)

    pesquisa = _uma_linha("""
        SELECT COUNT(*) AS geradas,
               COUNT(*) FILTER (WHERE respondida) AS respondidas,
               ROUND(AVG(nota_lideranca)      FILTER (WHERE respondida), 2) AS lideranca,
               ROUND(AVG(nota_oportunidade)   FILTER (WHERE respondida), 2) AS oportunidade,
               ROUND(AVG(nota_reconhecimento) FILTER (WHERE respondida), 2) AS reconhecimento,
               ROUND(AVG(nota_clima)          FILTER (WHERE respondida), 2) AS clima,
               ROUND(AVG(nota_recomendacao)   FILTER (WHERE respondida), 2) AS recomendacao
        FROM rh_pesquisademissional
        WHERE data_geracao >= CURRENT_DATE - INTERVAL '12 months' AND pesquisa_origem_id IS NULL
    """)
    motivos = []
    if (pesquisa.get("respondidas") or 0) >= config("MIN_GRUPO"):
        motivos = _consultar("""
            SELECT COALESCE(NULLIF(TRIM(motivo_saida), ''), 'Não informado') AS motivo, COUNT(*) AS respostas
            FROM rh_pesquisademissional
            WHERE respondida AND data_resposta >= CURRENT_DATE - INTERVAL '12 months'
            GROUP BY 1 ORDER BY respostas DESC LIMIT 8
        """)
    else:
        for campo in ("lideranca", "oportunidade", "reconhecimento", "clima", "recomendacao"):
            pesquisa[campo] = None
        pesquisa["oculta_por_privacidade"] = True

    return {
        "resumo": resumo,
        "evolucao": evolucao,
        "por_setor": por_setor,
        "por_unidade": por_unidade,
        "faixa_etaria": faixa_etaria,
        "tempo_casa": tempo_casa,
        "gestores": gestores,
        "fonte_gestores": fonte_gestores,
        "desligamentos_mes": deslig_mes,
        "desligamentos_setor": deslig_setor,
        "pesquisa": pesquisa,
        "motivos_saida": motivos,
    }


# ---------------------------------------------------------------------------
# PAINEL: AVALIAÇÃO DE DESEMPENHO
# ---------------------------------------------------------------------------
def ciclos_disponiveis():
    return _consultar("""
        SELECT DISTINCT ano, ciclo, ano::text || '-' || ciclo AS codigo
        FROM rh_avaliacaodesempenho
        WHERE tipo_avaliacao = 'DESEMPENHO' AND ciclo IS NOT NULL
        ORDER BY ano DESC, ciclo DESC
    """)


def painel_desempenho(codigo_ciclo=None):
    ciclos = ciclos_disponiveis()
    if not ciclos:
        return {"ciclos": [], "ciclo": None}
    selecionado = next((c for c in ciclos if c["codigo"] == codigo_ciclo), ciclos[0])
    ano, ciclo = selecionado["ano"], selecionado["ciclo"]
    params = [ano, ciclo]

    status = _consultar("""
        SELECT a.status, COUNT(*) AS avaliacoes
        FROM rh_avaliacaodesempenho a
        WHERE a.tipo_avaliacao = 'DESEMPENHO' AND a.ano = %s AND a.ciclo = %s
          AND a.estado_reatribuicao <> 'SUBSTITUIDA' AND a.status <> 'CANCELADA'
        GROUP BY a.status
    """, params)
    contagem = {s["status"]: s["avaliacoes"] for s in status}
    status_ordenado = [
        {"status": rotulo, "avaliacoes": contagem.get(codigo, 0)}
        for codigo, rotulo in ROTULOS_STATUS_AVALIACAO.items()
    ]
    total = sum(contagem.values())

    resumo = _uma_linha(f"""
        WITH medias AS (
            SELECT a.id, AVG(n.nota) AS media
            FROM rh_avaliacaodesempenho a
            JOIN rh_notacompetenciadesempenho n ON n.avaliacao_id = a.id
            WHERE a.tipo_avaliacao = 'DESEMPENHO' AND a.ano = %s AND a.ciclo = %s AND {_AVALIACAO_VALIDA}
            GROUP BY a.id
        )
        SELECT ROUND(AVG(media), 2) AS nota_media,
               COUNT(*) FILTER (WHERE media <  5) AS abaixo_5,
               COUNT(*) FILTER (WHERE media >= 5 AND media < 7) AS de_5_a_7,
               COUNT(*) FILTER (WHERE media >= 7 AND media < 9) AS de_7_a_9,
               COUNT(*) FILTER (WHERE media >= 9) AS acima_9
        FROM medias
    """, params)
    resumo["avaliacoes"] = total
    resumo["concluidas"] = contagem.get("CIENCIA_CONCLUIDA", 0)
    resumo["pct_concluido"] = round(100 * resumo["concluidas"] / total, 1) if total else None

    # Cobertura só faz sentido no ciclo mais recente (elegíveis = ativos hoje)
    resumo["cobertura_pct"] = None
    if selecionado is ciclos[0]:
        cob = _uma_linha(f"""
            WITH elegiveis AS (
                SELECT DISTINCT f.id FROM rh_funcionario f
                JOIN rh_vinculoempregaticio v ON v.funcionario_id = f.id
                WHERE f.pode_ser_avaliado AND {_ATIVO}
            )
            SELECT (SELECT COUNT(*) FROM elegiveis) AS elegiveis,
                   COUNT(DISTINCT a.avaliado_id) AS avaliados
            FROM rh_avaliacaodesempenho a
            WHERE a.tipo_avaliacao = 'DESEMPENHO' AND a.ano = %s AND a.ciclo = %s
              AND a.estado_reatribuicao <> 'SUBSTITUIDA' AND a.status <> 'CANCELADA'
              AND a.avaliado_id IN (SELECT id FROM elegiveis)
        """, params)
        if cob.get("elegiveis"):
            resumo["elegiveis"] = cob["elegiveis"]
            resumo["cobertura_pct"] = round(100 * cob["avaliados"] / cob["elegiveis"], 1)

    competencias = _consultar(f"""
        SELECT comp.nome AS competencia, ROUND(AVG(n.nota), 2) AS nota_media, COUNT(*) AS notas
        FROM rh_notacompetenciadesempenho n
        JOIN rh_avaliacaodesempenho a      ON a.id = n.avaliacao_id
        JOIN rh_competenciadesempenho comp ON comp.id = n.competencia_id
        WHERE a.tipo_avaliacao = 'DESEMPENHO' AND a.ano = %s AND a.ciclo = %s AND {_AVALIACAO_VALIDA}
        GROUP BY comp.nome, comp.ordem ORDER BY comp.ordem
    """, params)

    setores = _consultar(f"""
        WITH medias AS (
            SELECT a.id, COALESCE(NULLIF(TRIM(a.setor_avaliado), ''), 'Não informado') AS setor, AVG(n.nota) AS media
            FROM rh_avaliacaodesempenho a
            JOIN rh_notacompetenciadesempenho n ON n.avaliacao_id = a.id
            WHERE a.tipo_avaliacao = 'DESEMPENHO' AND a.ano = %s AND a.ciclo = %s AND {_AVALIACAO_VALIDA}
            GROUP BY a.id
        )
        SELECT setor, COUNT(*) AS avaliacoes, ROUND(AVG(media), 2) AS nota_media
        FROM medias GROUP BY setor ORDER BY nota_media DESC
    """, params)
    setores, setores_ocultos = _ocultar_pequenos(setores, "avaliacoes", "setor")

    experiencia = _consultar("""
        WITH exp AS (
            SELECT a.id, a.periodo_experiencia, a.avaliado_id, a.data_admissao_referencia, AVG(n.nota) AS media
            FROM rh_avaliacaodesempenho a
            LEFT JOIN rh_notacompetenciadesempenho n ON n.avaliacao_id = a.id
            WHERE a.tipo_avaliacao = 'EXPERIENCIA'
              AND a.estado_reatribuicao <> 'SUBSTITUIDA' AND a.status <> 'CANCELADA'
              AND a.data_admissao_referencia >= CURRENT_DATE - INTERVAL '12 months'
            GROUP BY a.id
        )
        SELECT REPLACE(e.periodo_experiencia, '_DIAS', ' dias') AS periodo,
               COUNT(*) AS avaliacoes,
               ROUND(AVG(e.media), 2) AS nota_media,
               COUNT(*) FILTER (WHERE v.data_demissao IS NOT NULL
                                  AND v.data_demissao - v.data_admissao <= 100) AS desligados_ate_100_dias
        FROM exp e
        LEFT JOIN rh_vinculoempregaticio v
               ON v.funcionario_id = e.avaliado_id AND v.data_admissao = e.data_admissao_referencia
        GROUP BY e.periodo_experiencia ORDER BY e.periodo_experiencia
    """)
    for linha in experiencia:
        if linha["avaliacoes"] < config("MIN_GRUPO"):
            linha["nota_media"] = None

    pendencias = _consultar("""
        SELECT COALESCE(f.nome_completo, 'Usuário ' || a.avaliada_por_id) AS avaliador,
               COUNT(*) FILTER (WHERE a.status = 'RASCUNHO') AS em_rascunho,
               COUNT(*) FILTER (WHERE a.status IN ('CIENCIA_PENDENTE', 'CIENCIA_PARCIAL')) AS aguardando_ciencia,
               MAX(CURRENT_DATE - a.data_avaliacao::date) AS dias_pendencia_mais_antiga
        FROM rh_avaliacaodesempenho a
        LEFT JOIN rh_funcionario f ON f.usuario_id = a.avaliada_por_id
        WHERE a.estado_reatribuicao = 'NORMAL'
          AND a.status IN ('RASCUNHO', 'CIENCIA_PENDENTE', 'CIENCIA_PARCIAL')
        GROUP BY 1 ORDER BY COUNT(*) DESC, 1
    """)

    return {
        "ciclos": ciclos,
        "ciclo": selecionado,
        "resumo": resumo,
        "status": status_ordenado,
        "competencias": competencias,
        "setores": setores,
        "setores_ocultos": setores_ocultos,
        "experiencia": experiencia,
        "pendencias": pendencias,
    }


# ---------------------------------------------------------------------------
# PAINEL: PONTO (RHID)
# ---------------------------------------------------------------------------
def painel_ponto():
    resumo = _uma_linha("""
        SELECT MAX(data_referencia) AS ultima_data,
               COUNT(*) FILTER (WHERE data_referencia > CURRENT_DATE - 30) AS dias_analisados,
               COUNT(*) FILTER (WHERE data_referencia > CURRENT_DATE - 30 AND classificacao <> 'DISPENSADO') AS dias_considerados,
               COUNT(*) FILTER (WHERE data_referencia > CURRENT_DATE - 30 AND classificacao = 'REGULAR')   AS regular,
               COUNT(*) FILTER (WHERE data_referencia > CURRENT_DATE - 30 AND classificacao = 'PENDENCIA') AS pendencia,
               COUNT(*) FILTER (WHERE data_referencia > CURRENT_DATE - 30 AND classificacao = 'REVISAO')   AS revisao
        FROM rh_resultadopontorhid
    """)
    base = resumo.get("dias_considerados") or 0
    for campo in ("regular", "pendencia", "revisao"):
        resumo[f"pct_{campo}"] = round(100 * resumo[campo] / base, 1) if base else None

    mensal = _consultar("""
        SELECT date_trunc('month', data_referencia)::date AS mes,
               COUNT(*) FILTER (WHERE classificacao = 'REGULAR')     AS regular,
               COUNT(*) FILTER (WHERE classificacao = 'PENDENCIA')   AS pendencia,
               COUNT(*) FILTER (WHERE classificacao = 'JUSTIFICADO') AS justificado,
               COUNT(*) FILTER (WHERE classificacao = 'REVISAO')     AS revisao,
               COUNT(*) FILTER (WHERE classificacao = 'DISPENSADO')  AS dispensado
        FROM rh_resultadopontorhid
        WHERE data_referencia >= date_trunc('month', CURRENT_DATE) - INTERVAL '11 months'
        GROUP BY 1 ORDER BY 1
    """)

    setores = _consultar("""
        SELECT COALESCE(NULLIF(TRIM(setor_nome), ''), 'Não informado') AS setor,
               COUNT(DISTINCT funcionario_rhid) AS pessoas,
               COUNT(*) FILTER (WHERE classificacao <> 'DISPENSADO') AS dias_considerados,
               ROUND(100.0 * COUNT(*) FILTER (WHERE classificacao = 'PENDENCIA')
                     / NULLIF(COUNT(*) FILTER (WHERE classificacao <> 'DISPENSADO'), 0), 1) AS pct_pendencia
        FROM rh_resultadopontorhid
        WHERE data_referencia >= CURRENT_DATE - INTERVAL '3 months'
        GROUP BY 1 ORDER BY pct_pendencia DESC NULLS LAST
    """)
    setores, setores_ocultos = _ocultar_pequenos(setores, "pessoas", "setor")

    motivos = _consultar("""
        SELECT COALESCE(NULLIF(TRIM(motivo), ''), NULLIF(TRIM(codigo_motivo), ''), 'Não informado') AS motivo,
               COUNT(*) FILTER (WHERE classificacao = 'PENDENCIA') AS pendencia,
               COUNT(*) FILTER (WHERE classificacao = 'REVISAO')   AS revisao,
               COUNT(*) AS ocorrencias
        FROM rh_resultadopontorhid
        WHERE classificacao IN ('PENDENCIA', 'REVISAO')
          AND data_referencia >= CURRENT_DATE - INTERVAL '3 months'
        GROUP BY 1 ORDER BY ocorrencias DESC LIMIT 10
    """)

    return {
        "resumo": resumo,
        "mensal": mensal,
        "setores": setores,
        "setores_ocultos": setores_ocultos,
        "motivos": motivos,
    }


# ---------------------------------------------------------------------------
# PAINEL: RECRUTAMENTO
# ---------------------------------------------------------------------------
def painel_recrutamento():
    resumo = _uma_linha("""
        SELECT
            (SELECT COUNT(*) FROM rh_vaga WHERE ativa AND excluida_em IS NULL) AS vagas_abertas,
            (SELECT COUNT(*) FROM rh_candidatura WHERE data_aplicacao >= CURRENT_DATE - INTERVAL '30 days') AS candidaturas_30d,
            (SELECT COUNT(*) FROM rh_solicitacaovaga WHERE status = 'PENDENTE') AS solicitacoes_pendentes,
            (SELECT COUNT(*) FROM rh_solicitacaovaga WHERE data_solicitacao >= CURRENT_DATE - INTERVAL '12 months') AS solicitacoes_12m
    """)

    vagas = _consultar("""
        SELECT va.titulo, va.setor, va.situacao,
               COALESCE(va.quantidade_posicoes, sv.quantidade_vagas) AS posicoes,
               (CURRENT_DATE - va.data_criacao::date) AS dias_em_aberto,
               COUNT(ca.id) AS candidaturas,
               COUNT(ca.id) FILTER (WHERE ca.data_aplicacao >= CURRENT_DATE - INTERVAL '7 days') AS candidaturas_7d
        FROM rh_vaga va
        LEFT JOIN rh_solicitacaovaga sv ON sv.id = va.solicitacao_origem_id
        LEFT JOIN rh_candidatura ca ON ca.vaga_id = va.id
        WHERE va.ativa AND va.excluida_em IS NULL
        GROUP BY va.id, sv.id
        ORDER BY dias_em_aberto DESC
    """)
    if vagas:
        resumo["candidaturas_por_vaga"] = round(sum(v["candidaturas"] for v in vagas) / len(vagas), 1)

    status_cand = _consultar("""
        SELECT status, COUNT(*) AS candidaturas
        FROM rh_candidatura
        WHERE data_aplicacao >= CURRENT_DATE - INTERVAL '12 months'
        GROUP BY status ORDER BY candidaturas DESC
    """)
    for linha in status_cand:
        linha["status"] = ROTULOS_CANDIDATURA.get(linha["status"], linha["status"])

    cand_mes = _consultar("""
        WITH meses AS (
            SELECT generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months',
                                   date_trunc('month', CURRENT_DATE), INTERVAL '1 month')::date AS mes
        )
        SELECT m.mes, COUNT(c.id) AS candidaturas
        FROM meses m
        LEFT JOIN rh_candidatura c ON date_trunc('month', c.data_aplicacao)::date = m.mes
        GROUP BY m.mes ORDER BY m.mes
    """)

    solicitacoes = _consultar("""
        SELECT COALESCE(NULLIF(TRIM(motivo), ''), 'Não informado') AS motivo,
               COUNT(*) AS solicitacoes, SUM(quantidade_vagas) AS posicoes
        FROM rh_solicitacaovaga
        WHERE data_solicitacao >= CURRENT_DATE - INTERVAL '12 months'
        GROUP BY 1 ORDER BY solicitacoes DESC
    """)

    for linha in solicitacoes:  # "AUMENTO_QUADRO" → "Aumento quadro"
        if linha["motivo"].isupper():
            linha["motivo"] = linha["motivo"].replace("_", " ").capitalize()

    return {
        "resumo": resumo,
        "vagas": vagas,
        "status_candidaturas": status_cand,
        "candidaturas_mes": cand_mes,
        "solicitacoes_motivo": solicitacoes,
    }


PAINEIS = {
    "pessoas": painel_pessoas,
    "desempenho": painel_desempenho,
    "ponto": painel_ponto,
    "recrutamento": painel_recrutamento,
}
