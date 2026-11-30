"""
Testes dos painéis (RH e Qualidade) contra a estrutura REAL das tabelas (DDL) com dados fictícios.

Rodar:  python manage.py test
"""
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from dev_tools import banco_teste
from painel_qualidade import consultas as consultas_q
from painel_rh import consultas

PAINEIS = ["pessoas", "desempenho", "ponto", "recrutamento"]


class PainelRhTestes(TestCase):
    @classmethod
    def setUpTestData(cls):
        banco_teste.criar_estrutura()
        banco_teste.gerar_dados()
        banco_teste.gerar_dados_qualidade()
        cls.rh = User.objects.create_user("rh", password="x")
        cls.rh.groups.add(Group.objects.create(name="RH"))
        cls.comum = User.objects.create_user("comum", password="x")

    def setUp(self):
        cache.clear()

    # ------------------------------------------------------------ acesso
    def test_anonimo_vai_para_login(self):
        for painel in PAINEIS:
            resp = self.client.get(reverse("painel_rh:api", args=[painel]))
            self.assertEqual(resp.status_code, 302)
            self.assertIn("login", resp["Location"])

    def test_usuario_fora_do_grupo_recebe_403(self):
        self.client.force_login(self.comum)
        self.assertEqual(self.client.get(reverse("painel_rh:pagina", args=["pessoas"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("painel_rh:api", args=["pessoas"])).status_code, 403)

    def test_painel_inexistente_404(self):
        self.client.force_login(self.rh)
        self.assertEqual(self.client.get(reverse("painel_rh:api", args=["folha"])).status_code, 404)

    # ------------------------------------------------------------ páginas e APIs
    def test_paginas_e_apis_respondem(self):
        self.client.force_login(self.rh)
        for painel in PAINEIS:
            with self.subTest(painel=painel):
                self.assertEqual(self.client.get(reverse("painel_rh:pagina", args=[painel])).status_code, 200)
                resp = self.client.get(reverse("painel_rh:api", args=[painel]))
                self.assertEqual(resp.status_code, 200)
                self.assertIn("gerado_em", resp.json())

    def test_pessoas_numeros_coerentes(self):
        d = consultas.painel_pessoas()
        r = d["resumo"]
        self.assertGreater(r["headcount"], 0)
        self.assertEqual(sum(s["pessoas"] for s in d["por_setor"]), r["headcount"])
        self.assertEqual(sum(f["pessoas"] for f in d["faixa_etaria"]), r["headcount"])
        self.assertEqual(len(d["evolucao"]), 24)
        self.assertEqual(d["evolucao"][-1]["headcount"], r["headcount"])
        # rh_vinculogestao vazia → usa o vínculo de avaliação (como em produção)
        self.assertEqual(d["fonte_gestores"], "vínculo de avaliação de desempenho")
        self.assertTrue(d["gestores"])

    def test_desempenho_filtra_ciclo(self):
        d = consultas.painel_desempenho()
        self.assertEqual(len(d["ciclos"]), 2)
        self.assertIsNotNone(d["resumo"]["cobertura_pct"])        # ciclo mais recente
        antigo = d["ciclos"][1]["codigo"]
        d2 = consultas.painel_desempenho(antigo)
        self.assertEqual(d2["ciclo"]["codigo"], antigo)
        self.assertIsNone(d2["resumo"]["cobertura_pct"])          # não calcula para ciclos antigos
        self.assertEqual(d2["resumo"]["pct_concluido"], 100.0)
        self.assertEqual(len(d2["status"]), 5)

    def test_ponto_percentuais(self):
        r = consultas.painel_ponto()["resumo"]
        self.assertGreater(r["dias_analisados"], 0)
        self.assertTrue(0 <= r["pct_pendencia"] <= 100)

    def test_recrutamento_quantidade_cai_para_solicitacao(self):
        d = consultas.painel_recrutamento()
        self.assertEqual(d["resumo"]["vagas_abertas"], 6)
        self.assertTrue(all(v["posicoes"] for v in d["vagas"]))   # quantidade_posicoes nula → usa a solicitação

    # ------------------------------------------------------------ privacidade
    @override_settings(PAINEL_RH={"MIN_GRUPO": 1000})
    def test_grupos_pequenos_sao_ocultados(self):
        d = consultas.painel_desempenho()
        self.assertEqual(d["setores"], [])
        self.assertGreater(d["setores_ocultos"], 0)
        p = consultas.painel_pessoas()["pesquisa"]
        self.assertTrue(p.get("oculta_por_privacidade"))
        self.assertIsNone(p["clima"])
        self.assertEqual(consultas.painel_ponto()["setores"], [])

    def test_banco_fora_do_ar_retorna_503_com_mensagem(self):
        from unittest import mock
        from django.db import OperationalError

        self.client.force_login(self.rh)
        falha = mock.Mock(side_effect=OperationalError("timeout expired"))
        with mock.patch.dict(consultas.PAINEIS, {"ponto": falha}):
            resp = self.client.get(reverse("painel_rh:api", args=["ponto"]))
        self.assertEqual(resp.status_code, 503)
        self.assertIn("Sem conexão", resp.json()["erro"])

    def test_cache_evita_nova_consulta(self):
        self.client.force_login(self.rh)
        url = reverse("painel_rh:api", args=["ponto"])
        primeiro = self.client.get(url).json()["gerado_em"]
        self.assertEqual(self.client.get(url).json()["gerado_em"], primeiro)


PAINEIS_Q = ["rnc", "causas", "riscos"]


class PainelQualidadeTestes(TestCase):
    @classmethod
    def setUpTestData(cls):
        banco_teste.criar_estrutura()
        banco_teste.gerar_dados_qualidade()
        cls.qualidade = User.objects.create_user("qualidade", password="x")
        cls.qualidade.groups.add(Group.objects.create(name="Qualidade"))
        cls.rh = User.objects.create_user("rh", password="x")
        cls.rh.groups.add(Group.objects.create(name="RH"))
        cls.diretoria = User.objects.create_user("diretoria", password="x")
        cls.diretoria.groups.add(Group.objects.create(name="Diretoria"))
        cls.comum = User.objects.create_user("comum", password="x")

    def setUp(self):
        cache.clear()

    def contar(self, sql):
        from django.db import connection
        with connection.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    # ------------------------------------------------------------ tela inicial e acesso
    def test_tela_inicial_mostra_so_setores_permitidos(self):
        inicio = reverse("paineis:inicio")
        self.assertEqual(self.client.get(inicio).status_code, 302)          # anônimo → login
        self.client.force_login(self.comum)
        self.assertEqual(self.client.get(inicio).status_code, 403)
        self.client.force_login(self.rh)
        html = self.client.get(inicio).content.decode()
        self.assertIn("/painel/rh/", html)
        self.assertNotIn("/painel/qualidade/", html)
        self.client.force_login(self.diretoria)
        html = self.client.get(inicio).content.decode()
        self.assertIn("/painel/rh/", html)
        self.assertIn("/painel/qualidade/", html)

    def test_cada_setor_so_para_seu_grupo(self):
        self.client.force_login(self.rh)
        self.assertEqual(self.client.get(reverse("painel_qualidade:api", args=["rnc"])).status_code, 403)
        self.client.force_login(self.qualidade)
        self.assertEqual(self.client.get(reverse("painel_rh:api", args=["pessoas"])).status_code, 403)

    def test_paginas_e_apis_respondem(self):
        self.client.force_login(self.qualidade)
        for painel in PAINEIS_Q:
            with self.subTest(painel=painel):
                pagina = self.client.get(reverse("painel_qualidade:pagina", args=[painel]))
                self.assertEqual(pagina.status_code, 200)
                self.assertContains(pagina, "Painel de Qualidade")
                resp = self.client.get(reverse("painel_qualidade:api", args=[painel]))
                self.assertEqual(resp.status_code, 200)
                self.assertIn("gerado_em", resp.json())

    # ------------------------------------------------------------ RNC
    def test_rnc_aberta_vem_do_status(self):
        d = consultas_q.painel_rnc()
        abertas = self.contar("SELECT COUNT(*) FROM qualidade_rnc WHERE status NOT IN ('CO', 'CA')")
        self.assertEqual(d["resumo"]["em_aberto"], abertas)
        self.assertEqual(len(d["evolucao"]), 24)
        self.assertEqual(d["evolucao"][-1]["em_aberto_fim_mes"], abertas)
        self.assertEqual(sum(i["total"] for i in d["idade"]), abertas)
        self.assertEqual(len(d["prazo_mes"]), 12)
        self.assertIn(d["idade"][0]["criticidade"], ["Alta", "Média", "Baixa"])

    def test_rnc_aponta_datas_incoerentes(self):
        q = consultas_q.painel_rnc()["qualidade_dados"]
        self.assertGreaterEqual(q["encerramento_antes_abertura"], 1)
        self.assertGreaterEqual(q["encerramento_no_futuro"], 1)
        self.assertGreaterEqual(q["concluidas_sem_data"], 1)

    def test_responsavel_sem_nome_mostra_usuario(self):
        nomes = [r["responsavel"] for r in consultas_q.painel_rnc()["responsaveis"]]
        self.assertTrue(any(n.startswith("user") for n in nomes))
        self.assertTrue(any(n.startswith("Pessoa") for n in nomes))

    def test_causas_periodo_e_pareto(self):
        tudo = consultas_q.painel_causas("tudo")
        self.assertEqual(tudo["total"], self.contar("SELECT COUNT(*) FROM qualidade_rnc WHERE status <> 'CA'"))
        doze = consultas_q.painel_causas("12m")
        self.assertLessEqual(doze["total"], consultas_q.painel_causas("24m")["total"])
        self.assertLessEqual(consultas_q.painel_causas("24m")["total"], tudo["total"])
        self.assertEqual(consultas_q.painel_causas("xyz")["periodo"]["codigo"], "12m")
        self.assertEqual(tudo["categorias"][-1]["pct_acumulado"], 100.0)
        self.assertIn("Não informado", [c["categoria"] for c in tudo["categorias"]])
        self.assertEqual(sum(m["rncs"] for m in tudo["registro"]), tudo["total"])

    def test_api_causas_aceita_periodo(self):
        self.client.force_login(self.qualidade)
        resp = self.client.get(reverse("painel_qualidade:api", args=["causas"]) + "?periodo=tudo")
        self.assertEqual(resp.json()["periodo"]["codigo"], "tudo")

    # ------------------------------------------------------------ riscos e melhorias
    def test_riscos_resumo(self):
        d = consultas_q.painel_riscos()
        self.assertEqual(sum(r["total"] for r in d["resumo"]), 90)
        self.assertEqual({r["tipo"] for r in d["resumo"]}, {"Risco", "Melhoria"})
        abertos = self.contar("SELECT COUNT(*) FROM qualidade_riscomelhoria WHERE status IN ('NI', 'EA')")
        self.assertEqual(sum(r["em_aberto"] for r in d["resumo"]), abertos)
        self.assertEqual(sum(s["em_aberto"] for s in d["setores"]), abertos)
        self.assertEqual(d["preenchimento"]["legados"], 90)
        self.assertEqual(d["preenchimento"]["com_indice_risco"], 0)


SETORES_NOVOS = {
    "financeiro": ("Financeiro", ["pagar", "receber", "fluxo"]),
    "compras": ("Compras", ["entregas", "notas", "fornecedores"]),
    "projetos": ("Projetos", ["custos", "producao"]),
    "ti": ("TI", ["chamados", "desenvolvimento", "sprints"]),
}


class PainelSetoresTestes(TestCase):
    """Financeiro, Compras, Projetos e TI."""

    @classmethod
    def setUpTestData(cls):
        banco_teste.criar_estrutura()
        banco_teste.gerar_dados_setores()
        cls.usuarios = {}
        for codigo, (grupo, _) in SETORES_NOVOS.items():
            u = User.objects.create_user(f"u_{codigo}", password="x")
            u.groups.add(Group.objects.create(name=grupo))
            cls.usuarios[codigo] = u
        cls.diretoria = User.objects.create_user("diretoria", password="x")
        cls.diretoria.groups.add(Group.objects.create(name="Diretoria"))

    def setUp(self):
        cache.clear()

    def contar(self, sql):
        from django.db import connection
        with connection.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    # ------------------------------------------------------------ acesso e páginas
    def test_paginas_e_apis_de_cada_setor(self):
        for codigo, (grupo, paginas) in SETORES_NOVOS.items():
            self.client.force_login(self.usuarios[codigo])
            for painel in paginas:
                with self.subTest(setor=codigo, painel=painel):
                    pagina = self.client.get(reverse(f"painel_{codigo}:pagina", args=[painel]))
                    self.assertEqual(pagina.status_code, 200)
                    self.assertContains(pagina, f"Painel de {grupo}")
                    resp = self.client.get(reverse(f"painel_{codigo}:api", args=[painel]))
                    self.assertEqual(resp.status_code, 200, resp.content[:300])
                    self.assertIn("gerado_em", resp.json())

    def test_cada_grupo_so_ve_seu_setor(self):
        self.client.force_login(self.usuarios["compras"])
        self.assertEqual(self.client.get(reverse("painel_financeiro:api", args=["pagar"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("painel_ti:pagina", args=["chamados"])).status_code, 403)
        html = self.client.get(reverse("paineis:inicio")).content.decode()
        self.assertIn("/painel/compras/", html)
        self.assertNotIn("/painel/financeiro/", html)

    def test_diretoria_ve_todos_os_setores(self):
        self.client.force_login(self.diretoria)
        html = self.client.get(reverse("paineis:inicio")).content.decode()
        for codigo in ["rh", "qualidade", *SETORES_NOVOS]:
            self.assertIn(f"/painel/{codigo}/", html)

    # ------------------------------------------------------------ Financeiro
    def test_financeiro_pagar(self):
        from painel_financeiro import consultas as fin
        d = fin.painel_pagar()
        r = d["resumo"]
        self.assertGreater(r["valor_em_aberto"], 0)
        self.assertLessEqual(r["valor_vencido"], r["valor_em_aberto"])
        self.assertEqual([f["faixa"] for f in d["atraso"]], ["Até 30 dias", "31 a 60 dias", "61 a 90 dias", "Mais de 90 dias"])
        self.assertEqual(sum(f["titulos"] for f in d["atraso"]), r["titulos_vencidos"])
        self.assertEqual(len(d["agenda"]), 8)
        # o gráfico começa no mês do primeiro pagamento registrado (no banco real, 08/2026)
        self.assertLessEqual(len(d["pagamentos"]), 12)
        self.assertEqual(d["pagamentos"][0]["mes"], r["pagamentos_desde"][:7])
        self.assertTrue(d["departamentos"])                   # rateio do Omie (JSON em texto)
        self.assertTrue(d["categorias"])                      # ligação com "Omie".contas_pagar

    def test_financeiro_receber_converte_texto_do_omie(self):
        from painel_financeiro import consultas as fin
        r = fin.painel_receber()["resumo"]
        self.assertEqual(r["datas_nao_reconhecidas"], 0)      # dd/mm/aaaa e aaaa-mm-dd
        self.assertEqual(r["valores_nao_reconhecidos"], 0)    # 1234.56 e 1.234,56
        abertos = self.contar("""SELECT COUNT(*) FROM "Omie".contas_receber
                                 WHERE UPPER(status_titulo) NOT IN ('RECEBIDO', 'LIQUIDADO', 'CANCELADO')""")
        self.assertEqual(r["titulos_em_aberto"], abertos)

    def test_financeiro_fluxo(self):
        from painel_financeiro import consultas as fin
        s = fin.painel_fluxo()["semanas"]
        self.assertEqual(len(s), 12)
        self.assertAlmostEqual(s[-1]["saldo_acumulado"], sum(x["entradas"] - x["saidas"] for x in s), places=1)

    # ------------------------------------------------------------ Compras
    def test_compras_entregas(self):
        from painel_compras import consultas as com
        d = com.painel_entregas()
        r = d["resumo"]
        self.assertLessEqual(r["atrasados"], r["aguardando_entrega"])
        self.assertEqual(len(d["atrasados"]), min(50, r["atrasados"]))
        self.assertEqual(len(d["mensal"]), 12)
        self.assertEqual({a["nome"] for a in d["atualidade"]}, {"operacao", "pms"})
        self.assertTrue(next(a for a in d["atualidade"] if a["nome"] == "pms")["ultima_com_erro"])

    def test_compras_notas_e_fornecedores(self):
        from painel_compras import consultas as com
        n = com.painel_notas()
        self.assertEqual(len(n["mensal"]), 12)
        self.assertGreater(n["situacao"]["com_pendencia"], 0)
        f = com.painel_fornecedores()
        notas = [l["nota_media"] for l in f["ranking"]]
        self.assertEqual(notas, sorted(notas))                # da pior para a melhor
        self.assertEqual((f["resumo"]["escala_min"], f["resumo"]["escala_max"]), (0, 10))
        self.assertIn("Sem pedido de compra vinculado", [t["tipo"] for t in n["tipos_pendencia"]])

    # ------------------------------------------------------------ Projetos
    def test_projetos_usa_revisao_mais_recente_e_filtra(self):
        from painel_projetos import consultas as pro
        d = pro.painel_custos()
        revisoes = {(p["projeto"], p["revisao"]) for p in d["por_projeto"]}
        self.assertEqual(revisoes, {("PRJ001", "0002"), ("PRJ002", "0001")})
        self.assertAlmostEqual(d["resumo"]["previsto"], sum(p["previsto"] for p in d["por_projeto"]), places=1)
        # custo previsto vem de compras_pmscustotarefa; a tarefa com data de 2050 fica fora da curva
        self.assertAlmostEqual(d["curva"][-1]["planejado_acumulado"], 396000, delta=1)
        self.assertEqual(d["fora_da_curva"]["tarefas"], 1)
        self.assertAlmostEqual(d["fora_da_curva"]["valor"], 5000, delta=0.01)
        self.assertTrue(all(c["mes"] < "2040" for c in d["curva"]))
        um = pro.painel_custos("01|PRJ002")
        self.assertEqual(um["projeto"], "01|PRJ002")
        self.assertEqual([p["projeto"] for p in um["por_projeto"]], ["PRJ002"])
        self.assertIsNone(pro.painel_custos("qualquer coisa")["projeto"])   # valor inválido é ignorado

    def test_projetos_producao_usa_ultima_importacao(self):
        from painel_projetos import consultas as pro
        d = pro.painel_producao()
        self.assertEqual(d["resumo"]["itens"], 40)
        self.assertEqual(len(d["historico"]), 2)
        self.assertTrue(0 <= d["resumo"]["pct_produzido"] <= 100)

    # ------------------------------------------------------------ TI
    def test_ti_chamados_e_desenvolvimento(self):
        from painel_ti import consultas as ti
        c = ti.painel_chamados()
        abertos = self.contar("SELECT COUNT(*) FROM ti_chamado WHERE status NOT IN ('CONCLUIDO', 'RESOLVIDO', 'CANCELADO')")
        self.assertEqual(c["resumo"]["em_aberto"], abertos)                     # cancelados não contam como abertos
        self.assertEqual(c["evolucao"][-1]["em_aberto_fim_mes"], abertos)
        self.assertGreater(c["resumo"]["cancelados_90d"], 0)
        self.assertIn("Financeiro", [s["nome"] for s in c["setores"]])         # nome do setor no chamado
        ids = [a["id"] for a in c["antigos"]]
        self.assertEqual(len(ids), len(set(ids)))                               # cada chamado aparece uma vez só
        validos = self.contar("""SELECT COUNT(*) FROM ti_chamado WHERE status <> 'CANCELADO'
                                 AND data_abertura >= CURRENT_DATE - 90""")
        self.assertEqual(sum(s["chamados"] for s in c["setores"]), validos)
        self.assertEqual([p["prioridade"] for p in c["prioridade"]][:1], ["Crítica"])
        self.assertEqual(len(c["evolucao"]), 12)
        self.assertIn("Operações", [s["nome"] for s in c["setores"]])   # código do setor → nome
        d = ti.painel_desenvolvimento()
        self.assertEqual(len(d["etapas"]), 7)
        self.assertEqual(sum(e["projetos"] for e in d["etapas"]), self.contar("SELECT COUNT(*) FROM ti_projetodesenvolvimento"))
        self.assertTrue(all(p["status"] in ti.STATUS_PROJETO.values() for p in d["projetos"]))

    def test_ti_sprints(self):
        from painel_ti import consultas as ti
        d = ti.painel_sprints()
        self.assertLessEqual(len(d["sprints"]), 12)
        self.assertTrue(all(s["status"] != "FUTURA" for s in d["sprints"]))
        self.assertTrue(all(s["pct_concluido"] is None or 0 <= s["pct_concluido"] <= 100 for s in d["sprints"]))
