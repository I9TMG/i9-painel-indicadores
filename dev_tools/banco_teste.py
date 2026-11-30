"""
Monta um banco de TESTE com a estrutura real das tabelas de todos os setores e dados FICTÍCIOS.

Usado pelo comando `preparar_banco_teste` e pelos testes automatizados.
Nunca rode contra o banco de produção (o comando verifica o nome do banco).
"""
import datetime as dt
import json
import random
import uuid
from pathlib import Path

from django.conf import settings
from django.db import connection

# Tabelas de outros apps do sistema que as tabelas dos setores referenciam (versões simplificadas)
STUBS = """
CREATE SCHEMA IF NOT EXISTS "Omie";
CREATE TABLE IF NOT EXISTS public.usuarios_customuser (
    id int8 PRIMARY KEY, username varchar(150), first_name varchar(150), last_name varchar(150));
CREATE TABLE IF NOT EXISTS public.core_setororganizacional (id int8 PRIMARY KEY, nome varchar(150), codigo varchar(20));
CREATE TABLE IF NOT EXISTS public.core_perfilorganizacional (
    id serial PRIMARY KEY, usuario_id int8 UNIQUE, setor_id int8, ativo bool DEFAULT true);
CREATE TABLE IF NOT EXISTS public.compras_sincronizacaocomprasomie (id int8 PRIMARY KEY);
CREATE TABLE IF NOT EXISTS public.compras_sincronizacaoprodutosomie (id int8 PRIMARY KEY);
CREATE OR REPLACE FUNCTION rh_desligamento_proteger_historico() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RETURN NEW; END$$;
CREATE OR REPLACE FUNCTION rh_desligamento_proteger_solicitacao() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RETURN NEW; END$$;
CREATE OR REPLACE FUNCTION rh_bloquear_mutacao_historico_recrutamento() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RETURN NEW; END$$;
"""


def tabelas_existentes():
    """Tabelas dos setores (rh_, qualidade_, financeiro_, compras_, engenharia_, ti_) no banco de teste."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND (table_name LIKE 'rh\\_%%' OR table_name LIKE 'qualidade\\_%%' OR table_name LIKE 'financeiro\\_%%' "
            "OR table_name LIKE 'compras\\_%%' OR table_name LIKE 'engenharia\\_%%' OR table_name LIKE 'ti\\_%%')"
        )
        return [r[0] for r in cur.fetchall()]


def apagar_estrutura():
    with connection.cursor() as cur:
        for tabela in tabelas_existentes() + ["usuarios_customuser", "core_setororganizacional", "core_perfilorganizacional"]:
            cur.execute(f'DROP TABLE IF EXISTS public."{tabela}" CASCADE')
        cur.execute('DROP SCHEMA IF EXISTS "Omie" CASCADE')


def criar_estrutura(caminhos_ddl=None):
    with connection.cursor() as cur:
        cur.execute(STUBS)
        for caminho in caminhos_ddl or settings.PAINEL_DDLS_TESTE:
            cur.execute(Path(caminho).read_text(encoding="utf-8"))


def gerar_dados(semente=42, funcionarios=80):
    """Gera um conjunto coerente de dados fictícios (respeita as CHECK constraints do DDL)."""
    rnd = random.Random(semente)
    hoje = dt.date.today()
    agora = dt.datetime.now(dt.timezone.utc)

    with connection.cursor() as cur:
        def ins(tabela, linha):
            cols = ", ".join(linha)
            marcas = ", ".join(["%s"] * len(linha))
            valores = [json.dumps(v) if isinstance(v, (list, dict)) else v for v in linha.values()]
            cur.execute(f"INSERT INTO {tabela} ({cols}) VALUES ({marcas}) RETURNING *", valores)
            return cur.fetchone()[0]

        def dia(ini, fim):
            return ini + dt.timedelta(days=rnd.randint(0, max((fim - ini).days, 0)))

        # ---------------- cadastros base
        for i in range(1, funcionarios + 41):
            cur.execute("INSERT INTO usuarios_customuser (id) VALUES (%s)", [i])
        setores = ["Operações", "Comercial", "Financeiro", "RH", "TI", "Engenharia", "Logística"]
        pesos = [30, 12, 8, 3, 8, 15, 24]
        for i, nome in enumerate(setores, 1):
            cur.execute("INSERT INTO core_setororganizacional (id, nome) VALUES (%s, %s)", [i, nome])
        cargos = [ins("rh_cargo", dict(codigo=f"C{i}", nome=n, ativo=True, criado_em=agora, atualizado_em=agora))
                  for i, n in enumerate(["Analista", "Assistente", "Técnico", "Coordenador", "Gerente", "Operador", "Engenheiro"])]
        ccs = [ins("rh_centrocusto", dict(codigo=f"CC{i}", nome=f"Centro {i}", ativo=True, criado_em=agora, atualizado_em=agora)) for i in range(1, 5)]
        unidades = [ins("rh_unidadeoperacional", dict(codigo=f"U{i}", nome=n, descricao_origem_externa="", ativo=True, criado_em=agora, atualizado_em=agora))
                    for i, n in enumerate(["Matriz", "Filial Norte", "Filial Sul"])]

        # ---------------- funcionários, vínculos, lotações
        funcs = []
        for i in range(1, funcionarios + 1):
            adm = dia(hoje - dt.timedelta(days=365 * 8), hoje - dt.timedelta(days=10))
            dem = None
            if rnd.random() < 0.3:
                dem = adm + dt.timedelta(days=rnd.choice([rnd.randint(20, 95), rnd.randint(100, 1500)]))
                if dem >= hoje:
                    dem = None
            setor = rnd.choices(range(1, 8), pesos)[0]
            fid = ins("rh_funcionario", dict(
                nome_completo=f"Pessoa Fictícia {i:03d}", cpf=f"000.000.{i:03d}-00",
                data_nascimento=dia(dt.date(1965, 1, 1), dt.date(2004, 1, 1)), data_criacao=agora, data_atualizacao=agora,
                usuario_id=i, pode_ser_avaliado=True, salario=0))
            vid = ins("rh_vinculoempregaticio", dict(
                data_admissao=adm, data_demissao=dem, situacao="DESLIGADO" if dem else "ATIVO", categoria="", tipo_empregado="",
                jornada="", origem="TESTE", criado_em=agora, atualizado_em=agora, funcionario_id=fid))
            ins("rh_lotacaoorganizacional", dict(
                inicio_vigencia=adm, fim_vigencia=dem, ativo=dem is None, origem="TESTE", inicio_vigencia_desconhecido=False,
                criado_em=agora, atualizado_em=agora, cargo_id=rnd.choice(cargos), centro_custo_id=rnd.choice(ccs),
                setor_id=setor, unidade_operacional_id=rnd.choice(unidades), vinculo_id=vid))
            funcs.append(dict(id=fid, adm=adm, dem=dem, setor=setor))
        ativos = [f for f in funcs if f["dem"] is None]
        gestores = rnd.sample(ativos, 7)

        # vínculo avaliado → gestor (rh_vinculogestao fica vazia, como em produção)
        for f in ativos:
            g = rnd.choice(gestores)
            if g["id"] != f["id"]:
                ins("rh_vinculoavaliacaodesempenho", dict(ativo=True, origem="TESTE", criado_em=agora, atualizado_em=agora,
                                                          avaliado_id=f["id"], gestor_funcionario_id=g["id"]))

        # ---------------- avaliação de desempenho (2 ciclos) e experiência
        comps = [ins("rh_competenciadesempenho", dict(nome=n, descricao="", ativa=True, ordem=i))
                 for i, n in enumerate(["Entrega de resultados", "Trabalho em equipe", "Comunicação", "Proatividade", "Conhecimento técnico"])]

        def avaliacao(f, ano, ciclo, ciclo_id, status, tipo="DESEMPENHO", periodo=None):
            concl = status == "CIENCIA_CONCLUIDA"
            avaliador = rnd.choice(gestores)["id"]
            aid = ins("rh_avaliacaodesempenho", dict(
                ano=ano, ciclo=ciclo, data_avaliacao=agora - dt.timedelta(days=rnd.randint(1, 60)), status=status,
                avaliada_por_id=avaliador, nome_avaliado="(fictício)", setor_avaliado=setores[f["setor"] - 1],
                ciencia_gestor=concl, data_ciencia_gestor=agora if concl else None,
                usuario_ciencia_gestor_id=avaliador if concl else None, ciencia_colaborador=concl,
                data_ciencia_colaborador=agora if concl else None, usuario_ciencia_colaborador_id=None,
                atualizado_em=agora, bloqueada=concl, ciclo_avaliacao_id=ciclo_id, ciencia_colaborador_via_link_externo=False,
                tipo_avaliacao=tipo, periodo_experiencia=periodo,
                data_admissao_referencia=f["adm"] if tipo == "EXPERIENCIA" else None,
                avaliado_id=f["id"], estado_reatribuicao="NORMAL"))
            if status != "RASCUNHO":
                for c in comps:
                    ins("rh_notacompetenciadesempenho", dict(nota=rnd.choices(range(3, 11), [1, 2, 4, 8, 10, 8, 4, 2])[0],
                                                             avaliacao_id=aid, competencia_id=c))

        ciclos = [
            (hoje.year - 1, "B", ins("rh_cicloavaliacaodesempenho", dict(ano=hoje.year - 1, ciclo="B", data_inicio=dt.date(hoje.year - 1, 7, 1),
                                                                          data_fim=dt.date(hoje.year - 1, 12, 31), ativo=False, criado_em=agora, atualizado_em=agora)), 1.0),
            (hoje.year, "A", ins("rh_cicloavaliacaodesempenho", dict(ano=hoje.year, ciclo="A", data_inicio=dt.date(hoje.year, 1, 1),
                                                                      data_fim=dt.date(hoje.year, 12, 31), ativo=True, criado_em=agora, atualizado_em=agora)), 0.75),
        ]
        for ano, ciclo, ciclo_id, cobertura in ciclos:
            for f in rnd.sample(ativos, int(len(ativos) * cobertura)):
                st = "CIENCIA_CONCLUIDA" if cobertura == 1.0 else rnd.choice(
                    ["RASCUNHO", "FINALIZADA", "CIENCIA_PENDENTE", "CIENCIA_CONCLUIDA", "CIENCIA_CONCLUIDA"])
                avaliacao(f, ano, ciclo, ciclo_id, st)
        for f in funcs:
            if f["adm"] >= hoje - dt.timedelta(days=330) and f["adm"] <= hoje - dt.timedelta(days=50):
                avaliacao(f, f["adm"].year, None, None, "CIENCIA_CONCLUIDA", "EXPERIENCIA", "45_DIAS")
                if not f["dem"] or (f["dem"] - f["adm"]).days > 90:
                    avaliacao(f, f["adm"].year, None, None, "FINALIZADA", "EXPERIENCIA", "90_DIAS")

        # ---------------- pesquisa demissional
        motivos = ["Proposta salarial melhor", "Falta de crescimento", "Relação com a liderança", "Mudança de cidade", "Questões pessoais"]
        for f in funcs:
            if f["dem"] and f["dem"] >= hoje - dt.timedelta(days=365):
                resp = rnd.random() < 0.7
                ins("rh_pesquisademissional", dict(
                    id_pesquisa=str(uuid.uuid4()), data_geracao=dt.datetime.combine(f["dem"], dt.time(12), dt.timezone.utc),
                    respondida=resp, data_resposta=agora if resp else None, ex_funcionario_nome="(fictício)", setor="OP",
                    tipo_demissao=rnd.choice(["Pedido de demissão", "Dispensa sem justa causa"]), periodo_saida="", tempo_casa="",
                    motivo_saida=rnd.choice(motivos) if resp else None,
                    **{c: rnd.randint(4, 10) if resp else None for c in
                       ("nota_lideranca", "nota_oportunidade", "nota_reconhecimento", "nota_clima", "nota_recomendacao")},
                    gerada_por_id=1, status="RESPONDIDA" if resp else "PENDENTE"))

        # ---------------- ponto RHID: 90 dias
        motivos_ponto = [("SEM_SAIDA", "Marcação de saída ausente"), ("ATRASO", "Atraso acima da tolerância"),
                         ("INTERVALO", "Intervalo menor que o mínimo"), ("BATIDA_IMPAR", "Número ímpar de marcações")]
        for k in range(90, 0, -1):
            d = hoje - dt.timedelta(days=k)
            if d.weekday() >= 5:
                continue
            pessoas = [f for f in funcs if f["adm"] <= d and (f["dem"] is None or f["dem"] >= d)]
            classes = [rnd.choices(["REGULAR", "PENDENCIA", "JUSTIFICADO", "REVISAO", "DISPENSADO"], [82, 7, 5, 2, 4])[0] for _ in pessoas]
            exec_id = ins("rh_execucaopontorhid", dict(
                identificador=str(uuid.uuid4()), cliente_rhid="1", data_referencia=d, origem="AGENDADA", estado="SUCESSO",
                iniciado_em=agora, finalizado_em=agora, quantidade_esperada=len(pessoas), quantidade_processada=len(pessoas),
                regulares=classes.count("REGULAR"), justificados=classes.count("JUSTIFICADO"), pendencias=classes.count("PENDENCIA"),
                revisoes=classes.count("REVISAO"), dispensados=classes.count("DISPENSADO"), codigo_erro="", assinatura_lote="teste",
                alteracao_populacao_aceita=False, reprocessamento=False))
            for f, cl in zip(pessoas, classes):
                cod, mot = rnd.choice(motivos_ponto) if cl in ("PENDENCIA", "REVISAO") else ("", "")
                ins("rh_resultadopontorhid", dict(
                    cliente_rhid="1", funcionario_rhid=f["id"], data_referencia=d, nome="(fictício)",
                    setor_codigo=str(f["setor"]), setor_nome=setores[f["setor"] - 1], centro_custo_codigo="", centro_custo_nome="",
                    classificacao=cl, codigo_motivo=cod, motivo=mot, quantidade_batidas_reais=None if cl == "REVISAO" else 4,
                    batidas_reais=[], evidencias=[], versao_regra="v1", assinatura="teste", revisao=1, criado_em=agora,
                    analisado_em=agora, ultima_execucao_id=exec_id))

        # ---------------- recrutamento (solicitações legadas + vagas abertas + candidaturas)
        for i in range(18):
            legado = i < 16
            sid = ins("rh_solicitacaovaga", dict(
                cargo_solicitante="Gestor", data_solicitacao=agora - dt.timedelta(days=rnd.randint(5, 300)),
                departamento=rnd.choice(["OP", "CO", "TI", "LG"]), nome_vaga=f"Vaga fictícia {i + 1}",
                quantidade_vagas=rnd.randint(1, 3), motivo=rnd.choice(["SUBSTITUICAO", "AUMENTO_QUADRO"]),
                descricao_atividades="", sexo="INDIFERENTE", escolaridade="MEDIO", conhecimentos_desejaveis="",
                atitudes_desejaveis="", status="APROVADA" if legado else "PENDENTE", solicitante_id=1,
                banco_de_talentos=False, dados_legados_incompletos=legado))
            if i < 6:
                criada = agora - dt.timedelta(days=rnd.randint(5, 90))
                vid = ins("rh_vaga", dict(
                    titulo=f"Vaga fictícia {i + 1}", setor=rnd.choice(["OP", "CO", "TI"]), descricao="", requisitos="",
                    ativa=True, data_criacao=criada, criada_por_id=1, solicitacao_origem_id=sid, dados_legados_incompletos=False,
                    justificativa_sem_solicitacao="", quantidade_posicoes=None, situacao="ABERTA"))
                for _ in range(rnd.randint(2, 30)):
                    ins("rh_candidatura", dict(
                        nome_completo="(fictício)", email="ficticio@exemplo.invalid", telefone="0", curriculo="cv.pdf",
                        status=rnd.choice(["NO", "NO", "EA", "ET", "RE", "AP"]), observacoes_rh="",
                        data_aplicacao=criada + dt.timedelta(days=rnd.randint(0, max((agora - criada).days, 0))),
                        vaga_id=vid, lgpd_consentimento=True))
    return {"funcionarios": len(funcs), "ativos": len(ativos)}


def gerar_dados_qualidade(semente=7, rncs=160, riscos=90):
    """RNCs e riscos/melhorias fictícios, com as mesmas siglas e problemas de cadastro do banco real."""
    rnd = random.Random(semente)
    hoje = dt.date.today()
    agora = dt.datetime.now(dt.timezone.utc)

    with connection.cursor() as cur:
        def ins(tabela, linha):
            cols = ", ".join(linha)
            marcas = ", ".join(["%s"] * len(linha))
            cur.execute(f"INSERT INTO {tabela} ({cols}) VALUES ({marcas}) RETURNING id", list(linha.values()))
            return cur.fetchone()[0]

        cur.execute("SELECT id FROM usuarios_customuser ORDER BY id LIMIT 12")
        usuarios = [r[0] for r in cur.fetchall()]
        if not usuarios:
            for i in range(1, 13):
                cur.execute("INSERT INTO usuarios_customuser (id) VALUES (%s)", [i])
            usuarios = list(range(1, 13))
        for i, uid in enumerate(usuarios):
            # 1 em cada 4 sem nome cadastrado (o painel mostra o username)
            cur.execute("UPDATE usuarios_customuser SET username = %s, first_name = %s, last_name = %s WHERE id = %s",
                        [f"user{uid}", f"Pessoa{i + 1}" if i % 4 else "", "Fictícia" if i % 4 else "", uid])
        cur.execute("SELECT id FROM core_setororganizacional ORDER BY id")
        setores = [r[0] for r in cur.fetchall()]
        if not setores:
            for i, nome in enumerate(["Operações", "Engenharia", "Comercial"], 1):
                cur.execute("INSERT INTO core_setororganizacional (id, nome) VALUES (%s, %s)", [i, nome])
            setores = [1, 2, 3]

        locais = [ins("qualidade_local", dict(nome=f"Local fictício {i}", ativo=True)) for i in range(1, 9)]
        equipamentos = [ins("qualidade_equipamento", dict(nome=f"Equipamento fictício {i}", ativo=True)) for i in range(1, 9)]

        for i in range(rncs):
            abertura = hoje - dt.timedelta(days=rnd.randint(0, 1000))
            status = rnd.choices(["CO", "EA", "CA", "AE"], [80, 12, 6, 2])[0]
            if i < 3:
                status = "CO"
            prazo = abertura + dt.timedelta(days=rnd.randint(15, 60)) if rnd.random() < 0.45 else None
            encerramento = None
            if status == "CO" and rnd.random() < 0.92:
                encerramento = min(abertura + dt.timedelta(days=rnd.randint(3, 120)), hoje)
            # erros de cadastro como os do banco real
            if i == 0:
                encerramento = abertura - dt.timedelta(days=30)
            elif i == 1:
                encerramento = hoje + dt.timedelta(days=400)
            elif i == 2:
                encerramento = None
            concluida = status == "CO"
            rid = ins("qualidade_rnc", dict(
                data_abertura=abertura, projeto_cod=f"P{rnd.randint(1, 9)}" if rnd.random() < 0.85 else None,
                elemento_rastreador=None, detector=rnd.choice(["IN", "IN", "AI", "AI", "CL", "AE"]),
                categoria=rnd.choice(["PE", "PE", "PE", "PE", "SG", "SG", "FA", "RN", "PJ", "RH", "MC", ""]),
                criticidade=rnd.choice(["A", "A", "A", "M", "M", "B"]), status=status,
                origem=rnd.choice(["PE", "PE", "PE", "FA", "GR", "SG", "RH"]), descricao="(fictícia)",
                correcao="(fictícia)" if concluida and rnd.random() < 0.7 else None,
                ishikawa_link="https://exemplo.invalid" if rnd.random() < 0.9 else None,
                causas_principais="(fictícia)", acao_corretiva="(fictícia)",
                eficacia_texto="(fictícia)" if concluida and rnd.random() < 0.85 else None,
                data_prevista_conclusao=prazo, data_encerramento=encerramento, versao=1, criado_em=agora,
                atualizado_em=agora, equipamento_id=rnd.choice(equipamentos) if rnd.random() < 0.8 else None,
                local_id=rnd.choice(locais), registrador_id=rnd.choice(usuarios)))
            if rnd.random() < 0.95:
                for uid in rnd.sample(usuarios, rnd.choice([1, 1, 2])):
                    ins("qualidade_rnc_responsaveis", dict(rnc_id=rid, customuser_id=uid))
            if rnd.random() < 0.5:
                ins("qualidade_rncimagem", dict(imagem="ficticia.png", enviado_em=agora, rnc_id=rid))
            if concluida and rnd.random() < 0.5:
                ins("qualidade_rnceficaciapdf", dict(arquivo_pdf="ficticio.pdf", enviado_em=agora, rnc_id=rid))

        for i in range(riscos):
            registro = hoje - dt.timedelta(days=rnd.randint(90, 870))
            status = rnd.choices(["NI", "EA", "CO", "CA"], [33, 25, 25, 17])[0]
            conclusao = None
            if status == "CO" and rnd.random() < 0.9:
                conclusao = min(registro + dt.timedelta(days=rnd.randint(20, 300)), hoje)
            rid = ins("qualidade_riscomelhoria", dict(
                legacy_id=i + 1, tipo_relatorio="RI" if rnd.random() < 0.22 else "ME", status=status,
                data_registro=registro, origem=rnd.choice(["Interno", "Interno", "Auditor interno", "Auditor externo"]),
                descricao="(fictícia)", indice_risco=None, tratamento=None, plano_acao=None, historico_devolutiva=None,
                verificacao_eficacia="(fictícia)" if status == "CO" and rnd.random() < 0.2 else None,
                data_prevista_conclusao=registro + dt.timedelta(days=rnd.randint(30, 240)) if rnd.random() < 0.83 else None,
                data_conclusao=conclusao, documento_associado_url=None, versao=1, criado_em=agora, atualizado_em=agora,
                setor_responsavel_id=rnd.choice(setores), setor_responsavel_origem=None))
            for uid in rnd.sample(usuarios, rnd.choice([1, 1, 2])):
                ins("qualidade_riscomelhoria_responsaveis", dict(riscomelhoria_id=rid, customuser_id=uid))
    return {"rncs": rncs, "riscos": riscos}


def gerar_dados_setores():
    """Financeiro, Compras, Projetos e TI: executa dev_tools/dados_setores.sql (dados fictícios)."""
    sql = (Path(__file__).parent / "dados_setores.sql").read_text(encoding="utf-8")
    with connection.cursor() as cur:
        cur.execute(sql)
