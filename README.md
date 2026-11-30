# Painéis de indicadores (Django)

Painéis por setor que leem direto das tabelas do sistema e se atualizam sozinhos.
A tela inicial (`/painel/`) mostra um botão para cada setor que o usuário pode ver.

- **RH** (tabelas `rh_*`): Pessoas e retenção, Desempenho, Ponto (RHID) e Recrutamento.
- **Qualidade** (tabelas `qualidade_*`): RNC situação e prazos, RNC onde e por quê, Riscos e melhorias.
- **Financeiro** (`financeiro_*` e `"Omie".contas_*`): Contas a pagar, Contas a receber, Fluxo de caixa previsto.
- **Compras** (`compras_*`): Solicitações e entregas, Notas de compra, Avaliação de fornecedores.
- **Projetos** (`compras_pms*` e `engenharia_estruturaproduto`): Custos dos projetos, Produção.
- **TI** (`ti_*`): Chamados, Desenvolvimento, Sprints.

## Estrutura

```
painel/
├── paineis/           ← COMUM: tela inicial, acesso, cache, gráficos, CSS e Chart.js (sem CDN)
│   ├── base.py         ← classe Setor (acesso, páginas, API, cache, banco fora do ar)
│   ├── registro.py     ← lista de setores mostrados na tela inicial
│   ├── templates/paineis/     ← layout, cabeçalho com abas, tela inicial
│   └── static/paineis/        ← painel.css, painel.js, vendor/chart.umd.min.js
├── painel_rh/          ← setor RH
│   ├── consultas.py    ← consultas SQL (somente leitura)
│   ├── setor.py        ← nome, grupos e páginas do setor
│   ├── views.py, urls.py, conf.py
│   └── templates/painel_rh/   ← uma página por painel
├── painel_qualidade/   ← setor Qualidade (mesma estrutura do RH)
├── config/             ← projeto Django só para rodar localmente
├── dev_tools/          ← banco de teste com dados fictícios e testes automatizados (só local)
├── manage.py
└── requirements.txt
```

## Como funciona

- Cada página carrega vazia e busca os números em `/painel/<setor>/api/<painel>/`.
- **Atualização:** a página busca dados novos a cada 5 minutos, e também ao voltar para a aba. O resultado fica em cache por 5 minutos, para não sobrecarregar o banco. Os dois tempos são configuráveis.
- **Acesso:** exige login e que o usuário esteja em um dos grupos do setor (RH: `RH` e `Diretoria`; Qualidade: `Qualidade` e `Diretoria`). A tela inicial só mostra os setores permitidos. Superusuários veem tudo.
- **Privacidade (LGPD):** recortes com menos de 3 pessoas são ocultados (nota por setor, pendência de ponto por setor, notas da pesquisa demissional). Nenhum painel mostra salário, CPF ou dado individual de colaborador. Aparecem apenas nomes de gestores e avaliadores, nas tabelas de equipes e pendências.
- Todo gráfico tem **"Ver tabela"** com os números exatos e funciona no modo claro, no escuro e no celular.

## Rodar na sua máquina

Pré-requisitos: Python 3.10+ e PostgreSQL local (você já tem o 16 e o 18 instalados).

1. **Crie um banco vazio de teste.** No DBeaver, conecte no PostgreSQL **local** (localhost), clique com o botão direito em *Databases* → *Create New Database* → nome `painel_rh_teste`.
2. **Configure a senha.** Copie `.env.exemplo` para `.env` e preencha `PAINEL_DB_PASSWORD` com a senha do usuário `postgres` local.
3. **No PowerShell, dentro da pasta `painel`:**

```powershell
.venv\Scripts\activate                     # o ambiente já foi criado; se não existir: python -m venv .venv
pip install -r requirements.txt
python manage.py migrate                   # tabelas de login do Django
python manage.py preparar_banco_teste      # estrutura real do RH e da Qualidade (DDLs) + dados FICTÍCIOS
python manage.py createsuperuser           # seu usuário para entrar
python manage.py runserver
```

4. Abra **http://127.0.0.1:8000/** e entre com o usuário criado.

O comando `preparar_banco_teste` **se recusa a rodar** se o nome do banco não contiver "teste". Assim não há como apagar ou sujar o banco de produção por engano. Use `--recriar` para montar de novo.

**Testes automatizados:** `python manage.py test`. São 32 testes, que verificam as APIs, a tela inicial, o controle de acesso por setor, a ocultação de grupos pequenos, o cache e a coerência dos números.

## Ver com os dados reais (antes de integrar)

O painel roda na sua máquina e lê o banco real numa conexão **somente leitura**:

- O PostgreSQL recusa qualquer gravação vinda do painel, mesmo que o usuário tenha permissão para gravar.
- O login do painel fica num arquivo local (`dev_local.sqlite3`). Nada é criado no banco real.
- Os dados aparecem só no seu navegador, em `127.0.0.1`.

1. **Descubra os dados de conexão.** No DBeaver: botão direito na conexão do banco real → *Edit Connection*.
   - Aba **Main**: host, porta, banco, usuário e senha.
   - Aba **SSH**: se estiver ativada, a conexão passa por um túnel (comum no PythonAnywhere). Veja o passo 2.
2. **Só se usar SSH: abra o túnel** num PowerShell separado e deixe essa janela aberta enquanto usa o painel:
   ```powershell
   ssh -N -L 15433:<host do Main>:<porta do Main> <usuário SSH>@<host SSH>
   ```
   Exemplo PythonAnywhere: `ssh -N -L 15433:fulano-1234.postgres.pythonanywhere-services.com:11234 fulano@ssh.pythonanywhere.com`.
   O comando pede a senha do PythonAnywhere. Depois use `localhost` e `15433` no `.env`.
3. **No `.env`**, troque para o modo real e preencha:
   ```
   PAINEL_FONTE=real
   PAINEL_REAL_DB_NAME=...
   PAINEL_REAL_DB_USER=...
   PAINEL_REAL_DB_PASSWORD=...
   PAINEL_REAL_DB_HOST=localhost      # ou o host direto, se não usar túnel
   PAINEL_REAL_DB_PORT=15433           # porta local do túnel (ou a porta direta)
   ```
4. **No PowerShell, na pasta `painel`:**
   ```powershell
   .venv\Scripts\activate
   python manage.py testar_conexao     # deve dizer "Somente leitura: SIM" e achar as 52 tabelas
   python manage.py migrate            # cria SÓ o arquivo local de login
   python manage.py createsuperuser    # usuário local para entrar no painel
   python manage.py runserver
   ```
5. Abra **http://127.0.0.1:8000/** e entre.

Para voltar aos dados fictícios, troque para `PAINEL_FONTE=teste`.

**Recomendado:** crie um usuário do PostgreSQL só para o painel, que só pode ler. Ele vai ser útil também na integração:
```sql
CREATE ROLE painel_leitura LOGIN PASSWORD 'troque-esta-senha';
GRANT CONNECT ON DATABASE <nome_do_banco> TO painel_leitura;
GRANT USAGE ON SCHEMA public TO painel_leitura;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO painel_leitura;
```

## Integração no sistema da empresa

1. Copie as pastas `paineis/` e `painel_<setor>/` (rh, qualidade, financeiro, compras, projetos, ti) para a raiz do projeto Django do sistema (ao lado dos outros apps).
2. No `settings.py` do sistema:
   ```python
   INSTALLED_APPS += ["paineis", "painel_rh", "painel_qualidade", "painel_financeiro", "painel_compras", "painel_projetos", "painel_ti"]

   PAINEL_RH = {
       "DB_ALIAS": "default",                     # mesma conexão onde estão as tabelas rh_*
       "GRUPOS_PERMITIDOS": ["RH", "Diretoria"],  # ajustar aos grupos reais do sistema
       "CACHE_SEGUNDOS": 300,
       "ATUALIZAR_A_CADA_SEGUNDOS": 300,
       "MIN_GRUPO": 3,
       "TEMPLATE_BASE": "base.html",              # o template base do sistema (com menu, login etc.)
   }

   PAINEL_QUALIDADE = {
       "DB_ALIAS": "default",
       "GRUPOS_PERMITIDOS": ["Qualidade", "Diretoria"],
       "CACHE_SEGUNDOS": 300,
       "ATUALIZAR_A_CADA_SEGUNDOS": 300,
       "TEMPLATE_BASE": "base.html",
   }
   ```
3. No `urls.py` principal:
   ```python
   path("painel/", include("paineis.urls")),
   path("painel/rh/", include("painel_rh.urls")),
   path("painel/qualidade/", include("painel_qualidade.urls")),
   path("painel/financeiro/", include("painel_financeiro.urls")),
   path("painel/compras/", include("painel_compras.urls")),
   path("painel/projetos/", include("painel_projetos.urls")),
   path("painel/ti/", include("painel_ti.urls")),
   ```
4. **Template base:** o template indicado em `TEMPLATE_BASE` precisa ter os blocos `head_extra`, `conteudo` e `scripts`. Se os blocos do sistema tiverem outros nomes, ajuste os três nomes em `paineis/templates/paineis/base_painel.html` e `inicio.html`.
5. No admin do Django, crie os grupos (ou use os que já existem) e coloque neles as pessoas autorizadas.
6. No PythonAnywhere: `python manage.py collectstatic` e *Reload* do web app.

O app **não cria tabelas nem migrations**. Ele só lê as tabelas que o sistema já mantém. Não depende de nenhuma biblioteca nova: Django 4.2+ e psycopg2, que o sistema já usa.

**Cache em produção:** o cache padrão do Django é por processo. Com vários workers no PythonAnywhere, cada um mantém o seu cache, o que funciona bem. Se o sistema já usa um cache compartilhado (banco ou Redis), o painel passa a usar esse automaticamente.

Os dicionários `PAINEL_FINANCEIRO`, `PAINEL_COMPRAS`, `PAINEL_PROJETOS` e `PAINEL_TI` seguem o mesmo modelo de `PAINEL_QUALIDADE` (veja `config/settings.py`).

## Novo setor

Copie `painel_qualidade/` como modelo: troque as consultas, o `setor.py` (nome, grupos, páginas) e os templates, e registre o app em `INSTALLED_APPS`, nas URLs e no `settings` (`PAINEL_<SETOR>`). Ele aparece sozinho na tela inicial.

## Pendências para confirmar com a Qualidade

- Significado das siglas de **categoria** (PE, SG, FA, RN, PJ, RH, MC, MO, CO, PC, SU, PR, QU, EX, SI) e **origem** (PE, FA, GR, SG, RH, CO, SU, MC, FO) das RNCs, e do status `AE`. Preencher `CATEGORIA_RNC`, `ORIGEM_RNC` e `STATUS_RNC` em `painel_qualidade/consultas.py`.
- Confirmar os nomes deduzidos para o **detector** (IN Interno, AI Auditoria interna, AE Auditoria externa, CL Cliente, FO Fornecedor).

## Pendências para confirmar com o RH

- Significado dos códigos de status de candidatura `NO`, `EA`, `ET`, `LG`. Quando confirmados, preencher `ROTULOS_CANDIDATURA` em `consultas.py`.
- Escala das notas da pesquisa demissional (1–5 ou 0–10?).
- Os indicadores que dependem de dados ainda não registrados (treinamentos, absenteísmo, desligamentos pelo sistema, fechamento de vagas, salários) estão listados no rodapé de cada painel. As consultas estão prontas em `../RH/consultas_indicadores_rh.sql` e podem entrar nos painéis quando houver dados.
