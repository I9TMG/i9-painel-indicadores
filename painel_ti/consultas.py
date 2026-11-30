"""
Consultas SQL dos painéis de TI.

- Somente leitura. Mesma lógica de `TI/consultas_indicadores_ti.sql`.
- Os status do fluxo de desenvolvimento são fixos no banco (CHECK), então os rótulos abaixo são definitivos.

DIAGNÓSTICO DO BANCO REAL (27/11/2026): 213 chamados desde 16/03/2026; status NOVO, RESOLVIDO,
CONCLUIDO e CANCELADO (cancelados NÃO têm data de fechamento). Desenvolvimento: só 1 solicitação e
1 projeto (módulo começou em 10/2026); nenhuma sprint ainda.

REGRAS:
- Chamado em aberto = status diferente de CONCLUIDO, RESOLVIDO e CANCELADO.
- Cancelados ficam fora de abertos, fechados, estoque e tempos.
- Tempo de resolução = abertura → data de resolução (ou de fechamento, se não houver resolução).
- O campo setor do chamado guarda o NOME do setor (ex.: COMPRAS); alguns antigos têm siglas (PR, FA, CO).
"""
from paineis.base import consultar, rotular

from .conf import config

STATUS_PROJETO = {
    "PENDENTE_KICKOFF": "Aguardando kickoff", "EM_PLANEJAMENTO": "Em planejamento", "EM_DESENVOLVIMENTO": "Em desenvolvimento",
    "PENDENTE_USUARIO": "Aguardando a área usuária", "AGUARDANDO_HOMOLOGACAO": "Aguardando homologação",
    "FINALIZADO": "Finalizado", "CANCELADO": "Cancelado",
}
ORDEM_PROJETO = list(STATUS_PROJETO)
STATUS_REQUISITO = {
    "BACKLOG": "Backlog", "PLANEJADO_EM_SPRINT": "Planejado em sprint", "EM_DESENVOLVIMENTO": "Em desenvolvimento",
    "BLOQUEADO": "Bloqueado", "CONCLUIDO": "Concluído", "CANCELADO": "Cancelado",
}
ORIGEM_REQUISITO = {
    "FUNCIONALIDADE_SOLICITADA": "Pedido na solicitação", "ANALISE_TI": "Análise da TI", "ALTERACAO_ESCOPO": "Alteração de escopo",
}
STATUS_SOLICITACAO = {"PENDENTE": "Aguardando decisão", "APROVADA": "Aprovada", "RECUSADA": "Recusada"}

CHAMADO_ENCERRADO = ("CONCLUIDO", "RESOLVIDO", "CANCELADO")
STATUS_CHAMADO = {"NOVO": "Novo", "RESOLVIDO": "Resolvido", "CONCLUIDO": "Concluído", "CANCELADO": "Cancelado"}
PRIORIDADE = {"CRITICA": "Crítica", "ALTA": "Alta", "MEDIA": "Média", "BAIXA": "Baixa"}
CATEGORIA = {
    "SOFTWARE_CORPORATIVO": "Software corporativo", "SOFTWARE_BASICO": "Software básico", "IMPRESSAO": "Impressão",
    "SEGURANCA": "Segurança", "BANCO_DADOS": "Banco de dados", "EMAIL": "E-mail",
}


def _nome_codigo(codigo, rotulos):
    """Rótulo conhecido ou o próprio código em texto legível (SOFTWARE_X → Software x)."""
    if not codigo:
        return "Não informado"
    return rotulos.get(codigo, codigo.replace("_", " ").capitalize())

_HORAS = "EXTRACT(EPOCH FROM COALESCE(c.data_resolucao, c.data_fechamento) - c.data_abertura) / 3600"
_RESOLVIDO_OK = "COALESCE(c.data_resolucao, c.data_fechamento) >= c.data_abertura"
_NOME = "COALESCE(NULLIF(TRIM(CONCAT(u.first_name, ' ', u.last_name)), ''), u.username)"
_ATIVO = "p.status NOT IN ('FINALIZADO', 'CANCELADO')"
_ABERTO = "c.status NOT IN (" + ", ".join(f"'{s}'" for s in CHAMADO_ENCERRADO) + ")"
_NAO_CANCELADO = "c.status <> 'CANCELADO'"
_SETOR = "COALESCE(s.nome, INITCAP(NULLIF(TRIM(c.setor), '')), 'Não informado')"
# No máximo UM setor por chamado (prioridade: nome igual; depois código igual) — evita contar o chamado duas vezes
_JOIN_SETOR = """LEFT JOIN LATERAL (
    SELECT s0.nome FROM core_setororganizacional s0
    WHERE UPPER(s0.nome) = UPPER(TRIM(c.setor)) OR s0.codigo = c.setor
    ORDER BY (UPPER(s0.nome) = UPPER(TRIM(c.setor))) DESC, s0.id LIMIT 1) s ON TRUE"""


def _consultar(sql, params=None):
    return consultar(config("DB_ALIAS"), sql, params)


def _uma_linha(sql):
    linhas = _consultar(sql)
    return linhas[0] if linhas else {}


# ---------------------------------------------------------------------------
# PAINEL: CHAMADOS
# ---------------------------------------------------------------------------
def painel_chamados():
    resumo = _uma_linha(f"""
        SELECT
          COUNT(*) FILTER (WHERE {_ABERTO})                                              AS em_aberto,
          COUNT(*) FILTER (WHERE {_ABERTO} AND c.tecnico_id IS NULL)                     AS sem_tecnico,
          COUNT(*) FILTER (WHERE c.status = 'CANCELADO' AND c.data_abertura >= CURRENT_DATE - 90) AS cancelados_90d,
          COUNT(*) FILTER (WHERE {_NAO_CANCELADO} AND c.data_abertura >= date_trunc('month', CURRENT_DATE)) AS abertos_no_mes,
          COUNT(*) FILTER (WHERE c.data_fechamento >= date_trunc('month', CURRENT_DATE)) AS fechados_no_mes,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY {_HORAS})
                 FILTER (WHERE {_RESOLVIDO_OK} AND c.data_abertura >= CURRENT_DATE - 90))::numeric, 1) AS horas_mediana,
          ROUND(100.0 * COUNT(*) FILTER (WHERE c.validado_pelo_solicitante AND c.data_fechamento >= CURRENT_DATE - 90)
                / NULLIF(COUNT(*) FILTER (WHERE c.data_fechamento >= CURRENT_DATE - 90), 0), 1) AS pct_validados,
          ROUND(100.0 * COUNT(*) FILTER (WHERE c.encerrado_automaticamente AND c.data_fechamento >= CURRENT_DATE - 90)
                / NULLIF(COUNT(*) FILTER (WHERE c.data_fechamento >= CURRENT_DATE - 90), 0), 1) AS pct_automaticos
        FROM ti_chamado c
    """)

    evolucao = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          (SELECT COUNT(*) FROM ti_chamado c WHERE {_NAO_CANCELADO}
              AND c.data_abertura >= m.mes AND c.data_abertura < m.mes + INTERVAL '1 month') AS abertos,
          (SELECT COUNT(*) FROM ti_chamado c WHERE {_NAO_CANCELADO}
              AND c.data_fechamento >= m.mes AND c.data_fechamento < m.mes + INTERVAL '1 month') AS fechados,
          (SELECT COUNT(*) FROM ti_chamado c WHERE {_NAO_CANCELADO} AND c.data_abertura < m.mes + INTERVAL '1 month'
              AND (c.data_fechamento IS NULL OR c.data_fechamento >= m.mes + INTERVAL '1 month')) AS em_aberto_fim_mes
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        ORDER BY m.mes
    """)

    def por(expr, join=""):
        return _consultar(f"""
            SELECT {expr} AS nome, COUNT(*) AS chamados, COUNT(*) FILTER (WHERE {_ABERTO}) AS em_aberto
            FROM ti_chamado c {join}
            WHERE c.data_abertura >= CURRENT_DATE - 90 AND {_NAO_CANCELADO}
            GROUP BY 1 ORDER BY chamados DESC, 1 LIMIT 15
        """)

    prioridade = _consultar(f"""
        SELECT COALESCE(NULLIF(TRIM(c.prioridade), ''), 'Não informada') AS prioridade, COUNT(*) AS resolvidos,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY {_HORAS}))::numeric, 1) AS horas_mediana,
          ROUND((percentile_cont(0.9) WITHIN GROUP (ORDER BY {_HORAS}))::numeric, 1) AS horas_p90
        FROM ti_chamado c
        WHERE {_RESOLVIDO_OK} AND c.data_abertura >= CURRENT_DATE - 90 AND {_NAO_CANCELADO}
        GROUP BY 1 ORDER BY horas_mediana
    """)

    tecnicos = _consultar(f"""
        SELECT COALESCE({_NOME}, 'Sem técnico') AS tecnico,
          COUNT(*) FILTER (WHERE {_ABERTO})                              AS em_aberto,
          COUNT(*) FILTER (WHERE c.data_fechamento >= CURRENT_DATE - 30 AND {_NAO_CANCELADO}) AS fechados_30d,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY {_HORAS})
                 FILTER (WHERE {_RESOLVIDO_OK} AND c.data_abertura >= CURRENT_DATE - 90))::numeric, 1) AS horas_mediana
        FROM ti_chamado c LEFT JOIN usuarios_customuser u ON u.id = c.tecnico_id
        GROUP BY 1
        HAVING COUNT(*) FILTER (WHERE {_ABERTO}) > 0 OR COUNT(*) FILTER (WHERE c.data_fechamento >= CURRENT_DATE - 90) > 0
        ORDER BY em_aberto DESC, fechados_30d DESC
    """)

    antigos = _consultar(f"""
        SELECT c.id, c.titulo, c.categoria, c.prioridade, {_SETOR} AS setor, c.status,
          CURRENT_DATE - c.data_abertura::date AS dias, COALESCE({_NOME}, 'Sem técnico') AS tecnico
        FROM ti_chamado c
        LEFT JOIN usuarios_customuser u ON u.id = c.tecnico_id
        {_JOIN_SETOR}
        WHERE {_ABERTO}
        ORDER BY c.data_abertura LIMIT 20
    """)

    categorias = por("NULLIF(TRIM(c.categoria), '')")
    for l in categorias:
        l["nome"] = _nome_codigo(l["nome"], CATEGORIA)
    ordem = list(PRIORIDADE)
    prioridade.sort(key=lambda l: ordem.index(l["prioridade"]) if l["prioridade"] in ordem else 99)
    for l in prioridade:
        l["prioridade"] = _nome_codigo(l["prioridade"], PRIORIDADE)
    for l in antigos:
        l["categoria"] = _nome_codigo(l["categoria"], CATEGORIA)
        l["prioridade"] = _nome_codigo(l["prioridade"], PRIORIDADE)
        l["status"] = _nome_codigo(l["status"], STATUS_CHAMADO)

    return {
        "resumo": resumo, "evolucao": evolucao, "categorias": categorias,
        "setores": por(_SETOR, _JOIN_SETOR),
        "prioridade": prioridade, "tecnicos": tecnicos, "antigos": antigos,
    }


# ---------------------------------------------------------------------------
# PAINEL: DESENVOLVIMENTO DE SISTEMAS
# ---------------------------------------------------------------------------
def painel_desenvolvimento():
    funil = _uma_linha("""
        SELECT
          (SELECT COUNT(*) FROM ti_solicitacaodesenvolvimento WHERE status = 'PENDENTE') AS sol_pendentes,
          (SELECT COUNT(*) FROM ti_solicitacaodesenvolvimento WHERE status = 'APROVADA') AS sol_aprovadas,
          (SELECT COUNT(*) FROM ti_solicitacaodesenvolvimento WHERE status = 'RECUSADA') AS sol_recusadas,
          (SELECT ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM decidida_em - criada_em) / 86400))::numeric, 1)
             FROM ti_solicitacaodesenvolvimento WHERE decidida_em IS NOT NULL) AS dias_decisao,
          (SELECT MAX(CURRENT_DATE - criada_em::date) FROM ti_solicitacaodesenvolvimento WHERE status = 'PENDENTE') AS pendente_mais_antiga,
          (SELECT COUNT(*) FROM ti_projetodesenvolvimento p WHERE p.status NOT IN ('FINALIZADO', 'CANCELADO')) AS projetos_ativos,
          (SELECT COUNT(*) FROM ti_projetodesenvolvimento WHERE status = 'FINALIZADO') AS projetos_finalizados,
          (SELECT ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM encerrado_em - COALESCE(kickoff_em, criado_em)) / 86400))::numeric, 0)
             FROM ti_projetodesenvolvimento WHERE status = 'FINALIZADO') AS dias_entrega
    """)

    etapas = _consultar("""
        SELECT status, COUNT(*) AS projetos,
          ROUND(AVG(CURRENT_DATE - criado_em::date)::numeric, 0) AS idade_media
        FROM ti_projetodesenvolvimento GROUP BY status
    """)
    por_status = {e["status"]: e for e in etapas}
    etapas = [{"etapa": STATUS_PROJETO[s], "codigo": s, "projetos": por_status.get(s, {}).get("projetos", 0),
               "idade_media": por_status.get(s, {}).get("idade_media") if s not in ("FINALIZADO", "CANCELADO") else None}
              for s in ORDEM_PROJETO]

    projetos = _consultar(f"""
        SELECT p.id, p.titulo, p.status, COALESCE(s.nome, '—') AS setor, CURRENT_DATE - p.criado_em::date AS idade,
          COUNT(r.id) FILTER (WHERE r.status <> 'CANCELADO')          AS requisitos,
          COUNT(r.id) FILTER (WHERE r.status = 'CONCLUIDO')           AS concluidos,
          COUNT(r.id) FILTER (WHERE r.status = 'EM_DESENVOLVIMENTO')  AS em_desenvolvimento,
          COUNT(r.id) FILTER (WHERE r.status = 'BLOQUEADO')           AS bloqueados,
          ROUND(100.0 * COUNT(r.id) FILTER (WHERE r.status = 'CONCLUIDO')
                / NULLIF(COUNT(r.id) FILTER (WHERE r.status <> 'CANCELADO'), 0), 0) AS pct_concluido,
          (SELECT COUNT(*) FROM ti_solicitacaoalteracaoescopo a WHERE a.projeto_id = p.id) AS alteracoes_escopo,
          (SELECT MAX(h.rodada) FROM ti_homologacaoprojeto h WHERE h.projeto_id = p.id)    AS rodadas,
          (SELECT CURRENT_DATE - pu.iniciada_em::date FROM ti_pendenciausuarioprojeto pu
            WHERE pu.projeto_id = p.id AND pu.encerrada_em IS NULL)                        AS dias_esperando_usuario
        FROM ti_projetodesenvolvimento p
        LEFT JOIN core_setororganizacional s ON s.id = p.setor_responsavel_id
        LEFT JOIN ti_requisito r ON r.projeto_id = p.id
        WHERE {_ATIVO}
        GROUP BY p.id, p.titulo, p.status, s.nome
        ORDER BY p.criado_em
    """)
    rotular(projetos, "status", STATUS_PROJETO)

    homologacao = _uma_linha("""
        SELECT COUNT(DISTINCT projeto_id) FILTER (WHERE status = 'APROVADA') AS aprovados,
          COUNT(DISTINCT projeto_id) FILTER (WHERE rodada = 1 AND status = 'APROVADA') AS aprovados_1a,
          ROUND(100.0 * COUNT(DISTINCT projeto_id) FILTER (WHERE rodada = 1 AND status = 'APROVADA')
                / NULLIF(COUNT(DISTINCT projeto_id) FILTER (WHERE status = 'APROVADA'), 0), 1) AS pct_1a,
          ROUND(AVG(rodada) FILTER (WHERE status = 'APROVADA')::numeric, 1) AS rodadas_media,
          COUNT(*) FILTER (WHERE status = 'PENDENTE') AS pendentes
        FROM ti_homologacaoprojeto
    """)

    pendencias = _uma_linha("""
        SELECT COUNT(*) FILTER (WHERE encerrada_em IS NULL) AS abertas,
          MAX(CURRENT_DATE - iniciada_em::date) FILTER (WHERE encerrada_em IS NULL) AS mais_antiga,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM encerrada_em - iniciada_em) / 86400)
                 FILTER (WHERE encerrada_em IS NOT NULL))::numeric, 1) AS dias_mediana
        FROM ti_pendenciausuarioprojeto
    """)

    demanda = _consultar("""
        SELECT COALESCE(s.nome, 'Sem setor') AS setor, COUNT(*) AS solicitacoes,
          COUNT(*) FILTER (WHERE sd.status = 'APROVADA') AS aprovadas,
          COUNT(*) FILTER (WHERE sd.status = 'RECUSADA') AS recusadas,
          COUNT(*) FILTER (WHERE sd.status = 'PENDENTE') AS pendentes
        FROM ti_solicitacaodesenvolvimento sd
        LEFT JOIN core_perfilorganizacional po ON po.usuario_id = sd.solicitante_id
        LEFT JOIN core_setororganizacional s ON s.id = po.setor_id
        WHERE sd.criada_em >= CURRENT_DATE - 365
        GROUP BY 1 ORDER BY solicitacoes DESC
    """)

    uso = _uma_linha("""
        SELECT (SELECT COUNT(*) FROM ti_solicitacaodesenvolvimento) AS solicitacoes,
               (SELECT COUNT(*) FROM ti_projetodesenvolvimento) AS projetos,
               (SELECT COUNT(*) FROM ti_requisito) AS requisitos,
               (SELECT MIN(criada_em) FROM ti_solicitacaodesenvolvimento) AS desde
    """)

    return {"funil": funil, "etapas": etapas, "projetos": projetos, "homologacao": homologacao,
            "pendencias": pendencias, "demanda": demanda, "uso": uso}


# ---------------------------------------------------------------------------
# PAINEL: SPRINTS
# ---------------------------------------------------------------------------
def painel_sprints():
    sprints = _consultar("""
        SELECT s.data_inicio, s.status,
          COUNT(sr.id) AS requisitos,
          COUNT(sr.id) FILTER (WHERE sr.origem = 'PLANEJAMENTO') AS planejados,
          COUNT(sr.id) FILTER (WHERE sr.origem = 'MOVIMENTACAO') AS entraram_durante,
          COUNT(sr.id) FILTER (WHERE sr.origem = 'CARRY_OVER')   AS vieram_da_anterior,
          COUNT(sr.id) FILTER (WHERE sr.motivo_saida = 'ENCERRAMENTO' OR (sr.ativo AND r.status = 'CONCLUIDO')) AS concluidos,
          COUNT(sr.id) FILTER (WHERE sr.motivo_saida = 'CARRY_OVER') AS passaram,
          COUNT(sr.id) FILTER (WHERE sr.motivo_saida IN ('REMOCAO', 'MOVIMENTACAO')) AS removidos,
          COUNT(sr.id) FILTER (WHERE sr.ativo AND r.status <> 'CONCLUIDO') AS em_andamento
        FROM ti_sprintti s
        LEFT JOIN ti_sprintrequisito sr ON sr.sprint_id = s.id
        LEFT JOIN ti_requisito r ON r.id = sr.requisito_id
        WHERE s.status <> 'FUTURA'
          AND s.data_inicio >= COALESCE((SELECT MIN(data_inicio) FROM (SELECT data_inicio FROM ti_sprintti WHERE status <> 'FUTURA'
                                                                       ORDER BY data_inicio DESC LIMIT 12) x), '1900-01-01')
        GROUP BY s.id, s.data_inicio, s.status
        ORDER BY s.data_inicio
    """)
    for s in sprints:
        base = (s["requisitos"] or 0) - (s["removidos"] or 0)
        s["pct_concluido"] = round(100 * s["concluidos"] / base, 1) if base else None

    situacao = rotular(_consultar(f"""
        SELECT r.status, COUNT(*) AS requisitos
        FROM ti_requisito r JOIN ti_projetodesenvolvimento p ON p.id = r.projeto_id
        WHERE {_ATIVO} AND r.status <> 'CANCELADO'
        GROUP BY r.status
    """), "status", STATUS_REQUISITO)
    ordem = list(STATUS_REQUISITO.values())
    situacao.sort(key=lambda l: ordem.index(l["status"]) if l["status"] in ordem else 99)

    origem = rotular(_consultar("""
        SELECT origem, COUNT(*) AS requisitos, COUNT(*) FILTER (WHERE status = 'CONCLUIDO') AS concluidos
        FROM ti_requisito GROUP BY origem ORDER BY requisitos DESC
    """), "origem", ORIGEM_REQUISITO)

    bloqueados = _consultar("""
        SELECT p.titulo AS projeto, r.numero, r.titulo, CURRENT_DATE - r.atualizado_em::date AS dias_parado
        FROM ti_requisito r JOIN ti_projetodesenvolvimento p ON p.id = r.projeto_id
        WHERE r.status = 'BLOQUEADO' AND p.status NOT IN ('FINALIZADO', 'CANCELADO')
        ORDER BY r.atualizado_em LIMIT 30
    """)

    governanca = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          (SELECT COUNT(*) FROM ti_auditoriausuario a WHERE a.criado_em >= m.mes AND a.criado_em < m.mes + INTERVAL '1 month') AS usuarios,
          (SELECT COUNT(*) FROM ti_auditoriausuario a WHERE a.senha_redefinida
              AND a.criado_em >= m.mes AND a.criado_em < m.mes + INTERVAL '1 month') AS senhas,
          (SELECT COUNT(*) FROM ti_auditoriapapel a WHERE a.criado_em >= m.mes AND a.criado_em < m.mes + INTERVAL '1 month') AS papeis
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months', date_trunc('month', CURRENT_DATE),
                             INTERVAL '1 month') AS m (mes)
        ORDER BY m.mes
    """)

    uso = _uma_linha("SELECT (SELECT COUNT(*) FROM ti_sprintti) AS sprints, (SELECT COUNT(*) FROM ti_requisito) AS requisitos")

    return {"sprints": sprints, "situacao": situacao, "origem": origem, "bloqueados": bloqueados,
            "governanca": governanca, "uso": uso}


PAINEIS = {"chamados": painel_chamados, "desenvolvimento": painel_desenvolvimento, "sprints": painel_sprints}
