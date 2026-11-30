-- Dados FICTÍCIOS de Financeiro, Compras, Projetos e TI para o banco de teste e os testes automatizados.
-- Executado por dev_tools.banco_teste.gerar_dados_setores(). Respeita as CHECK constraints do DDL real.
SELECT setseed(0.3);

INSERT INTO usuarios_customuser (id, username, first_name, last_name)
SELECT g, 'user' || g, CASE WHEN g % 2 = 0 THEN 'Pessoa' || g END, 'Fictícia' FROM generate_series(1, 10) g
ON CONFLICT (id) DO NOTHING;
INSERT INTO core_setororganizacional (id, nome) VALUES (1, 'Operações'), (2, 'Financeiro'), (3, 'TI') ON CONFLICT (id) DO NOTHING;
UPDATE core_setororganizacional SET codigo = (ARRAY['OP', 'FI', 'TI'])[id] WHERE id <= 3 AND codigo IS NULL;
INSERT INTO core_perfilorganizacional (usuario_id, setor_id, ativo)
SELECT g, 1 + (g % 3), true FROM generate_series(1, 10) g ON CONFLICT (usuario_id) DO NOTHING;

-- ---------------- Financeiro
INSERT INTO financeiro_fornecedor (codigo_cliente_omie, razao_social, nome_fantasia, cnpj_cpf)
SELECT 1000 + g, 'Fornecedor ' || g || ' LTDA', CASE WHEN g % 3 = 0 THEN '' ELSE 'Forn ' || g END, '00' FROM generate_series(1, 8) g;
INSERT INTO financeiro_contapagar (codigo_lancamento_omie, data_vencimento, valor_documento, valor_pagar, status_titulo, data_emissao,
  fornecedor_id, historico_revisao, historico_tem_lacunas, numero_documento, numero_documento_fiscal, numero_parcela, pago_com_cartao)
SELECT 5000 + g, CURRENT_DATE - 200 + (g * 3), round((random() * 5000 + 100)::numeric, 2), NULL,
  (ARRAY['PAGO','A VENCER','ATRASADO','CANCELADO'])[1 + g % 4], CURRENT_DATE - 230 + (g * 3),
  1 + g % 8, '', g % 17 = 0, 'D' || g, '', '001/001', g % 9 = 0
FROM generate_series(1, 120) g;
INSERT INTO financeiro_baixacontapagar (codigo_baixa_omie, data_pagamento, valor_movimento, conta_pagar_id, presente_na_ultima_coleta)
SELECT 9000 + id, data_vencimento + (id % 7)::int - 3, valor_documento, id, true
FROM financeiro_contapagar WHERE status_titulo = 'PAGO' AND data_vencimento < CURRENT_DATE;

INSERT INTO "Omie".contas_pagar (id, codigo_lancamento_omie, codigo_categoria, codigo_projeto, status_titulo, data_vencimento, valor_documento, categorias, distribuicao, operacao, codigo_tipo_documento)
SELECT 'p' || g, (5000 + g)::text, (ARRAY['2.01.01','2.03.04','2.05.01'])[1 + g % 3], CASE WHEN g % 2 = 0 THEN '77' ELSE '0' END, 'PAGO',
  to_char(CURRENT_DATE - 200 + g * 3, 'DD/MM/YYYY'), '123.45',
  '[{"codigo_categoria": "2.01.01", "valor": 123.45}]', '[{"cCodDep": "1", "nPerDep": 100}]', 'CP', 'NF'
FROM generate_series(1, 100) g;
INSERT INTO "Omie".clientes (id, codigo_cliente_omie, razao_social, nome_fantasia) VALUES ('c1','2001','Cliente A SA','Cliente A'),('c2','2002','Cliente B SA','');
INSERT INTO "Omie".projetos (id, codigo, nome, inativo) VALUES ('77','77','Projeto Alfa','N'),('78','78','Projeto Beta','N');
INSERT INTO "Omie".contas_receber (id, codigo_cliente_fornecedor, codigo_projeto, status_titulo, data_vencimento, data_emissao, valor_documento, tipo_agrupamento, codigo_categoria)
SELECT 'r' || g, (ARRAY['2001','2002','2999'])[1 + g % 3], (ARRAY['77','78','0'])[1 + g % 3],
  (ARRAY['RECEBIDO','A VENCER','ATRASADO','CANCELADO'])[1 + g % 4],
  CASE WHEN g % 5 = 0 THEN to_char(CURRENT_DATE - 150 + g * 4, 'YYYY-MM-DD') ELSE to_char(CURRENT_DATE - 150 + g * 4, 'DD/MM/YYYY') END,
  to_char(CURRENT_DATE - 180 + g * 4, 'DD/MM/YYYY'),
  CASE WHEN g % 6 = 0 THEN '1.234,56' ELSE (round((random() * 9000)::numeric, 2))::text END, 'X', '1.01.01'
FROM generate_series(1, 80) g;
INSERT INTO "Omie".departamentos (id, codigo, descricao) VALUES ('1','1','Administrativo');

-- ---------------- Compras
INSERT INTO compras_sincronizacaocomprasomie (id) VALUES (1);
INSERT INTO compras_sincronizacaoprodutosomie (id) VALUES (1);
INSERT INTO compras_operacaocompras (filial, num_sc, item_sc, cod_produto, descricao, projeto_cod, nome_fornecedor, status_operacional,
  emissao_sc, emissao_ultimo_pedido, previsao_entrega, ultima_entrega_real, qtd_solicitada, qtd_pedida, qtd_recebida, saldo_a_comprar, residuo, tipo_produto)
SELECT '01', 'SC' || (g / 3), (g % 3)::text, 'P' || g, 'Item fictício ' || g, (ARRAY['PRJ001','PRJ002',''])[1 + g % 3],
  (ARRAY['Fornecedor X','Fornecedor Y','Fornecedor Z'])[1 + g % 3], (ARRAY['ATENDIDO','PEDIDO','AGUARDANDO'])[1 + g % 3],
  CURRENT_DATE - 300 + g * 2,
  CASE WHEN g % 3 = 2 THEN NULL ELSE CURRENT_DATE - 290 + g * 2 END,
  CASE WHEN g % 3 = 2 THEN NULL ELSE CURRENT_DATE - 270 + g * 2 END,
  CASE WHEN g % 3 = 0 THEN CURRENT_DATE - 268 + g * 2 + (g % 5) - 2 END,
  10, CASE WHEN g % 3 = 2 THEN 0 ELSE 10 END, CASE WHEN g % 3 = 0 THEN 10 ELSE 0 END, CASE WHEN g % 3 = 2 THEN 10 ELSE 0 END, 0,
  (ARRAY['MATERIAL','SERVICO'])[1 + g % 2]
FROM generate_series(1, 140) g;
UPDATE compras_operacaocompras SET ultima_entrega_real = NULL WHERE ultima_entrega_real > CURRENT_DATE;
INSERT INTO compras_documentocompraomie (codigo_omie, fornecedor_nome, numero_nfe, etapa_codigo, ambiente_nfe, data_emissao_nfe, data_recebimento,
  faturado, recebido, cancelado, denegado, devolvido, devolvido_parcialmente, sincronizado_em, fornecedor_id, ultima_sincronizacao_id)
SELECT 700 + g, 'Fornecedor ' || (1 + g % 5), g::text, (ARRAY['10','20','50'])[1 + g % 3], '1', CURRENT_DATE - 360 + g * 6,
  CASE WHEN g % 4 <> 0 THEN CURRENT_DATE - 355 + g * 6 END, true, g % 4 <> 0, g % 25 = 0, false, g % 30 = 0, false, now(), 1 + g % 8, 1
FROM generate_series(1, 58) g;
INSERT INTO compras_produtoomie (codigo_omie, codigo, descricao, unidade, marca, modelo, inativo, sincronizado_em, ultima_sincronizacao_id)
SELECT 300 + g, 'PR' || g, 'Produto fictício ' || g, 'UN', '', '', false, now(), 1 FROM generate_series(1, 10) g;
INSERT INTO compras_itemcompraomie (sequencia, produto_codigo_omie, codigo_no_documento, descricao, unidade, quantidade, preco_unitario, valor_total,
  ignorado, presente_na_origem, pendencias, sincronizado_em, documento_id)
SELECT s, 300 + (d.id + s) % 10, 'X', 'Produto fictício', 'UN', 2, 50, round((random() * 2000)::numeric, 2), false, true,
  CASE WHEN (d.id + s) % 9 = 0 THEN '["SEM_PEDIDO_CODIGO_OMIE", "SEM_PEDIDO_LINHA_CODIGO_OMIE"]'::jsonb ELSE '[]'::jsonb END, now(), d.id
FROM compras_documentocompraomie d CROSS JOIN generate_series(1, 3) s;
INSERT INTO compras_perguntaavaliacao (texto, ativa, ordem) VALUES ('Prazo de entrega', true, 1), ('Qualidade do produto', true, 2), ('Atendimento', true, 3);
INSERT INTO compras_avaliacaofornecedor (num_pedido, cod_fornecedor, nome_fornecedor, cnpj, projeto, tipo_produto, data_avaliacao, avaliador_id)
SELECT 'PED' || g, 'F' || (g % 4), 'Fornecedor ' || (g % 4), '0' || (g % 4), 'PRJ001', (ARRAY['MATERIAL','SERVICO'])[1 + g % 2], now() - (g * 9 || ' days')::interval, 1
FROM generate_series(1, 30) g;
INSERT INTO compras_respostaavaliacao (nota, avaliacao_id, pergunta_id)
SELECT 1 + ((a.id + p.id) % 5), a.id, p.id FROM compras_avaliacaofornecedor a CROSS JOIN compras_perguntaavaliacao p;
INSERT INTO compras_comprassynclog (nome, status, iniciado_em, finalizado_em, arquivos_processados, linhas_lidas, linhas_gravadas, mensagem, erro, executado_por)
VALUES ('operacao', 'SUCESSO', now() - interval '2 hours', now() - interval '1 hour', '[]', 10, 10, '', '', 'agendador'),
       ('pms', 'ERRO', now() - interval '30 min', now() - interval '29 min', '[]', 0, 0, '', 'falhou', 'agendador');

-- ---------------- PMS (Projetos)
INSERT INTO compras_pmsprojeto (filial, projeto, revisao, descricao, data_base, calendario, mascara, delimitador, atualizado_em)
VALUES ('01','PRJ001','0001','Projeto fictício 1 (rev antiga)', CURRENT_DATE - 400, '', '', '.', now()),
       ('01','PRJ001','0002','Projeto fictício 1', CURRENT_DATE - 300, '', '', '.', now()),
       ('01','PRJ002','0001','Projeto fictício 2', CURRENT_DATE - 200, '', '', '.', now());
INSERT INTO compras_pmsedt (filial, projeto, revisao, edt, edt_pai, descricao, nivel, ordem, unidade, quantidade, custo_previsto, atualizado_em)
SELECT '01', p, r, '01', '', 'Pacote 01', 1, '1', 'UN', 1, 0, now() FROM (VALUES ('PRJ001','0002'),('PRJ002','0001'),('PRJ001','0001')) v(p, r);
INSERT INTO compras_pmstarefa (filial, projeto, revisao, tarefa, edt, descricao, nivel, ordem, unidade, quantidade, data_inicio_prevista, data_fim_prevista, custo_previsto, atualizado_em)
SELECT '01', p, r, 'T' || g, '01', 'Tarefa ' || g, 2, g::text, 'UN', 1, CURRENT_DATE - 300 + g * 20, CURRENT_DATE - 250 + g * 25, 10000 + g * 1000, now()
FROM (VALUES ('PRJ001','0002'),('PRJ002','0001')) v(p, r) CROSS JOIN generate_series(1, 12) g;
INSERT INTO compras_pmscustotarefa (filial, projeto, revisao, edt, tarefa, custo_previsto, custo_previsto_produtos, custo_previsto_despesas, custo_previsto_detalhado,
  custo_realizado, custo_empenhado, saldo_previsto_realizado, variacao_percentual, atualizado_em)
SELECT filial, projeto, revisao, edt, tarefa, custo_previsto, 0, 0, 0, custo_previsto * (0.3 + random()), custo_previsto * random() * 0.2, 0, 0, now()
FROM compras_pmstarefa;
INSERT INTO compras_pmscustotemporalmensal (filial, projeto, revisao, edt, tarefa, competencia, custo_empenhado, custo_realizado, atualizado_em)
SELECT t.filial, t.projeto, t.revisao, t.edt, t.tarefa, m::date, 100, 2000 * random(), now()
FROM compras_pmstarefa t CROSS JOIN generate_series(date_trunc('month', CURRENT_DATE) - interval '9 months', date_trunc('month', CURRENT_DATE), interval '1 month') m;
INSERT INTO compras_pmstarefa (filial, projeto, revisao, tarefa, edt, descricao, nivel, ordem, unidade, quantidade, data_inicio_prevista, data_fim_prevista, custo_previsto, atualizado_em)
VALUES ('01', 'PRJ002', '0001', 'T99', '01', 'Tarefa com data fictícia', 2, '99', 'UN', 1, CURRENT_DATE, DATE '2050-12-31', 0, now());
INSERT INTO compras_pmscustotarefa (filial, projeto, revisao, edt, tarefa, custo_previsto, custo_previsto_produtos, custo_previsto_despesas, custo_previsto_detalhado,
  custo_realizado, custo_empenhado, saldo_previsto_realizado, variacao_percentual, atualizado_em)
VALUES ('01', 'PRJ002', '0001', '01', 'T99', 5000, 0, 0, 0, 0, 0, 0, 0, now());
UPDATE compras_pmstarefa SET custo_previsto = 0;

INSERT INTO engenharia_estruturaproduto (codigo_pai, descricao_pai, data_importacao, codigo_filho, codigo_vo, descricao_filho, descricao_vo, falta_produzir, quantidade_em_op, quantidade_necessaria_filho)
SELECT 'PAI' || (g % 4), 'Conjunto ' || (g % 4), d, 'F' || g, 'VO' || (g % 2), 'Item ' || g, 'Produto final ' || (g % 2),
  CASE WHEN g % 3 = 0 THEN 0 ELSE g % 5 END, CASE WHEN g % 4 = 0 THEN 2 ELSE 0 END, 5
FROM generate_series(1, 40) g CROSS JOIN (VALUES (now() - interval '7 days'), (date_trunc('day', now()))) v(d);
UPDATE engenharia_estruturaproduto SET data_importacao = data_importacao + (id || ' seconds')::interval;

-- ---------------- TI
INSERT INTO ti_chamado (titulo, descricao, categoria, prioridade, setor, data_abertura, data_fechamento, status, solucao, validado_pelo_solicitante,
  solicitante_id, tecnico_id, data_resolucao, encerrado_automaticamente, atualizado_em)
SELECT 'Chamado ' || g, 'x', (ARRAY['HARDWARE','SOFTWARE','ACESSO','REDE'])[1 + g % 4], (ARRAY['BAIXA','MEDIA','ALTA','CRITICA'])[1 + g % 4],
  (ARRAY['OP','FINANCEIRO','TI'])[1 + g % 3], now() - (g * 2 || ' days')::interval,
  CASE WHEN g % 5 <> 0 THEN now() - (g * 2 || ' days')::interval + ((g % 48) || ' hours')::interval END,
  CASE WHEN g % 10 = 0 THEN 'CANCELADO' WHEN g % 5 = 0 THEN 'NOVO' WHEN g % 7 = 0 THEN 'RESOLVIDO' ELSE 'CONCLUIDO' END, '', g % 3 = 0, 1 + g % 10, CASE WHEN g % 7 <> 0 THEN 1 + g % 3 END,
  CASE WHEN g % 5 <> 0 THEN now() - (g * 2 || ' days')::interval + ((g % 40) || ' hours')::interval END, g % 11 = 0, now()
FROM generate_series(1, 150) g;

INSERT INTO ti_solicitacaodesenvolvimento (titulo, problema_atual, objetivo, descricao, status, criada_em, atualizada_em, decidida_em, motivo_recusa, decidida_por_id, solicitante_id)
SELECT 'Sol ' || g, 'x', 'x', 'x', s, now() - (g * 10 || ' days')::interval, now(),
  CASE WHEN s <> 'PENDENTE' THEN now() - (g * 10 - 3 || ' days')::interval END, CASE WHEN s = 'RECUSADA' THEN 'motivo' ELSE '' END,
  CASE WHEN s <> 'PENDENTE' THEN 1 END, 1 + g % 10
FROM (SELECT g, (ARRAY['APROVADA','APROVADA','RECUSADA','PENDENTE'])[1 + g % 4] AS s FROM generate_series(1, 20) g) x;
INSERT INTO ti_projetodesenvolvimento (titulo, status, criado_em, atualizado_em, solicitacao_origem_id, setor_responsavel_id, kickoff_em, kickoff_por_id, encerrado_em, encerrado_por_id, motivo_cancelamento)
SELECT 'Projeto ' || sd.id, st, sd.decidida_em, now(), sd.id, 1 + sd.id % 3, sd.decidida_em + interval '2 days', 1,
  CASE WHEN st IN ('FINALIZADO','CANCELADO') THEN sd.decidida_em + interval '40 days' END,
  CASE WHEN st IN ('FINALIZADO','CANCELADO') THEN 1 END, CASE WHEN st = 'CANCELADO' THEN 'mudou' ELSE '' END
FROM (SELECT s.*, (ARRAY['FINALIZADO','EM_DESENVOLVIMENTO','AGUARDANDO_HOMOLOGACAO','PENDENTE_USUARIO','CANCELADO','EM_PLANEJAMENTO'])[1 + (row_number() OVER (ORDER BY id))::int % 6] AS st
      FROM ti_solicitacaodesenvolvimento s WHERE status = 'APROVADA') sd;
INSERT INTO ti_requisito (numero, titulo, descricao, status, origem, justificativa_origem, criado_em, atualizado_em, criado_por_id, projeto_id)
SELECT n, 'Req', 'x', (ARRAY['BACKLOG','PLANEJADO_EM_SPRINT','EM_DESENVOLVIMENTO','BLOQUEADO','CONCLUIDO','CONCLUIDO'])[1 + (p.id + n) % 6],
  'ANALISE_TI', 'análise', now(), now(), 1, p.id
FROM ti_projetodesenvolvimento p CROSS JOIN generate_series(1, 8) n;
INSERT INTO ti_homologacaoprojeto (rodada, status, enviada_em, decidida_em, observacao_decisao, decidida_por_id, enviada_por_id, projeto_id)
SELECT 1, CASE WHEN id % 2 = 0 THEN 'APROVADA' ELSE 'REPROVADA' END, now() - interval '20 days', now() - interval '18 days',
  CASE WHEN id % 2 = 0 THEN '' ELSE 'ajustar' END, 1, 1, id FROM ti_projetodesenvolvimento;
INSERT INTO ti_homologacaoprojeto (rodada, status, enviada_em, decidida_em, observacao_decisao, decidida_por_id, enviada_por_id, projeto_id)
SELECT 2, 'APROVADA', now() - interval '10 days', now() - interval '9 days', '', 1, 1, id FROM ti_projetodesenvolvimento WHERE id % 2 = 1;
INSERT INTO ti_pendenciausuarioprojeto (motivo, iniciada_em, encerrada_em, observacao_encerramento, encerrada_por_id, iniciada_por_id, projeto_id)
SELECT 'aguardando dados', now() - interval '12 days', CASE WHEN id % 2 = 0 THEN now() - interval '5 days' END, '', CASE WHEN id % 2 = 0 THEN 1 END, 1, id
FROM ti_projetodesenvolvimento;
INSERT INTO ti_solicitacaoalteracaoescopo (titulo, descricao, justificativa, status, criada_em, atualizada_em, decidida_em, motivo_recusa, decidida_por_id, projeto_id, solicitante_id)
SELECT 'Alt', 'x', 'x', 'APROVADA', now(), now(), now(), '', 1, id, 1 FROM ti_projetodesenvolvimento WHERE id % 3 = 0;
INSERT INTO ti_sprintti (data_inicio, status, criado_em, atualizado_em, criado_por_id)
SELECT d::date, CASE WHEN d::date + 7 <= CURRENT_DATE THEN 'ENCERRADA' WHEN d::date <= CURRENT_DATE THEN 'ATIVA' ELSE 'FUTURA' END, now(), now(), 1
FROM generate_series(date_trunc('week', CURRENT_DATE) - interval '13 weeks', date_trunc('week', CURRENT_DATE), interval '1 week') d;
INSERT INTO ti_sprintrequisito (origem, criado_em, ativo, encerrado_em, motivo_saida, criado_por_id, encerrado_por_id, requisito_id, sprint_id, sprint_destino_id)
SELECT 'PLANEJAMENTO', now(), s.status = 'ATIVA', CASE WHEN s.status <> 'ATIVA' THEN now() END,
  CASE WHEN s.status = 'ATIVA' THEN '' ELSE 'ENCERRAMENTO' END, 1, CASE WHEN s.status <> 'ATIVA' THEN 1 END, r.id, s.id, NULL
FROM ti_sprintti s JOIN ti_requisito r ON r.id % 14 = s.id % 14;
INSERT INTO ti_auditoriausuario (operacao, criado_em, antes, depois, senha_redefinida, ator_id, usuario_id)
SELECT 'ATUALIZACAO', now() - (g * 11 || ' days')::interval, '{}', '{}', g % 4 = 0, 1, 1 + g % 10 FROM generate_series(1, 25) g;
