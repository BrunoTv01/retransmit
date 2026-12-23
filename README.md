# Gestão da Rede RF

Sistema em Django para estações, mapa, cobertura, manutenções, inventário, dados regulatórios e processos SEI. Foi escrito do zero a partir das telas do Retransmit; não contém o código nem os dados dele.

## Instalar com um comando

Precisa de Git e de Python 3.10 ou mais novo.

Linux e macOS:

```bash
git clone https://github.com/BrunoTv01/retransmit.git && cd retransmit && python3 iniciar.py
```

Windows (Prompt de Comando):

```bat
git clone https://github.com/BrunoTv01/retransmit.git && cd retransmit && python iniciar.py
```

O comando prepara tudo, pede para você criar o usuário administrador e abre em http://127.0.0.1:8000, com dados fictícios. Para abrir de novo, rode só `python3 iniciar.py` (ou `python iniciar.py`) na pasta `retransmit`. Para atualizar, rode `git pull` antes.

## Começar com dados reais

1. Pare o sistema, apague `db.sqlite3` e coloque `DEMONSTRACAO=0` no `.env`.
2. Rode `python iniciar.py` de novo.
3. Pare o sistema e importe os CSVs nesta ordem: equipe, cidade, estacao e depois os outros. Use primeiro `--simular`, que confere sem gravar:

```bash
.venv/bin/python manage.py importar_csv estacao estacoes.csv --simular
```

No Windows, o Python fica em `.venv\Scripts\python`. O cabeçalho do CSV usa os nomes dos campos, por exemplo `nome;uf;servico;canal_fisico;equipe`. Coordenadas vão em graus decimais e datas em dia/mês/ano. Um cabeçalho errado mostra a lista de campos aceitos. Os registros são sempre novos: importar o mesmo arquivo duas vezes duplica.

## Quem pode fazer o quê

| Grupo | Pode |
|---|---|
| Consulta | Ver tudo |
| Técnico | Ver tudo e registrar manutenções, fotos e inventário |
| Gestor | Ver e alterar todos os cadastros |

Qualquer usuário com login vê os cadastros. Crie os usuários em **Admin Django > Usuários**. Marque "Membro da equipe" só para quem deve abrir a Administração.

## Colocar em um servidor

1. Copie `.env.example` para `.env`. Preencha `SECRET_KEY` (gere com `python -c "import secrets; print(secrets.token_urlsafe(50))"`), `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`, e mantenha `DEBUG=0`.
2. Para MySQL 8 ou MariaDB, crie um banco `utf8mb4` **novo e vazio**, preencha os campos `DB_` e use `DB_ENGINE=mysql`. Não aponte para o banco do Retransmit atual: as tabelas são diferentes.
3. Rode:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-mysql.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py criar_grupos
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/gunicorn config.wsgi -b 127.0.0.1:8000
```

4. Ponha o nginx na frente, com HTTPS e `X-Forwarded-Proto`, e use `ATRAS_DE_PROXY=1`. Não publique a pasta `media`: o sistema entrega os arquivos só a quem fez login.

## Testes

```bash
.venv/bin/python manage.py test
```

O mapa usa o OpenStreetMap e precisa de internet.

`scripts/backup_retransmit.sh PASTA_DO_PROJETO` faz o backup criptografado de um projeto Django no Linux, este ou o Retransmit.
