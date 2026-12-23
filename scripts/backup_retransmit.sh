#!/usr/bin/env bash
# Backup completo do Retransmit (Django): banco, codigo, uploads e dependencias.
#
# Uso:  bash scripts/backup_retransmit.sh [PASTA_DO_PROJETO]
#
# Variaveis opcionais:
#   DESTINO         pasta onde salvar            (padrao: ~/backups-retransmit)
#   PYTHON          python do ambiente virtual   (padrao: detecta venv/.venv)
#   EXTRAS          arquivos fora do projeto, separados por ":" (.env, nginx...)
#   SENHA_ARQUIVO   arquivo com a senha do backup, para rodar sem perguntar
#
# Nenhuma senha fica neste script: os dados do banco vem do settings do Django.
set -euo pipefail
umask 077

erro() { echo "ERRO: $*" >&2; exit 1; }
precisa() { command -v "$1" >/dev/null 2>&1 || erro "instale '$1' e rode de novo."; }

PROJETO="$(cd "${1:-$PWD}" && pwd -P)"
[ -f "$PROJETO/manage.py" ] || erro "manage.py nao encontrado em $PROJETO"
precisa gpg; precisa tar; precisa sha256sum

if [ -z "${PYTHON:-}" ]; then
  PYTHON=python3
  for v in "$PROJETO/.venv" "$PROJETO/venv" "${VIRTUAL_ENV:-}"; do
    if [ -n "$v" ] && [ -x "$v/bin/python" ]; then PYTHON="$v/bin/python"; break; fi
  done
fi

DESTINO="${DESTINO:-$HOME/backups-retransmit}"
mkdir -p "$DESTINO"; DESTINO="$(cd "$DESTINO" && pwd -P)"
case "$DESTINO/" in "$PROJETO"/*) erro "DESTINO deve ficar fora do projeto, para nao ir parar no Git.";; esac

NOME="retransmit-$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp -d "$DESTINO/.tmp-XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
B="$TMP/$NOME"; mkdir "$B"

echo "1/5 Lendo as configuracoes do Django"
(cd "$PROJETO" && SAIDA_CFG="$TMP/cfg" "$PYTHON" manage.py shell -c '
import os, shlex
from django.conf import settings as s
d = s.DATABASES["default"]
v = {"DB_ENGINE": d["ENGINE"], "DB_NAME": d["NAME"], "DB_USER": d.get("USER"),
     "DB_PASS": d.get("PASSWORD"), "DB_HOST": d.get("HOST"), "DB_PORT": d.get("PORT"),
     "MEDIA": os.path.realpath(s.MEDIA_ROOT) if s.MEDIA_ROOT else "",
     "OUTROS": " ".join(k for k in s.DATABASES if k != "default")}
with open(os.environ["SAIDA_CFG"], "w") as f:
    f.writelines("%s=%s\n" % (k, shlex.quote(str(x or ""))) for k, x in v.items())
' >/dev/null) || erro "nao consegui ler o settings do Django."
# shellcheck disable=SC1091
. "$TMP/cfg"; rm -f "$TMP/cfg"
[ -z "$OUTROS" ] || erro "ha outros bancos alem do 'default' ($OUTROS); o script precisa ser adaptado."

echo "2/5 Copiando o banco"
case "$DB_ENGINE" in
  *postg*)
    precisa pg_dump
    a=(-Fc -f "$B/banco.dump")
    [ -z "$DB_HOST" ] || a+=(-h "$DB_HOST")
    [ -z "$DB_PORT" ] || a+=(-p "$DB_PORT")
    [ -z "$DB_USER" ] || a+=(-U "$DB_USER")
    if [ -n "$DB_PASS" ]; then export PGPASSWORD="$DB_PASS"; fi
    pg_dump "${a[@]}" "$DB_NAME"; unset PGPASSWORD ;;
  *mysql*)
    precisa mysqldump
    a=(--single-transaction --routines)
    case "$DB_HOST" in "") ;; /*) a+=(--socket="$DB_HOST");; *) a+=(-h "$DB_HOST");; esac
    [ -z "$DB_PORT" ] || a+=(-P "$DB_PORT")
    [ -z "$DB_USER" ] || a+=(-u "$DB_USER")
    if [ -n "$DB_PASS" ]; then export MYSQL_PWD="$DB_PASS"; fi
    mysqldump "${a[@]}" "$DB_NAME" > "$B/banco.sql"; unset MYSQL_PWD ;;
  *sqlite*|*spatialite*)
    (cd "$PROJETO" && "$PYTHON" - "$DB_NAME" "$B/banco.sqlite3" <<'PY'
import os, sqlite3, sys
if not os.path.isfile(sys.argv[1]):
    sys.exit("banco SQLite nao encontrado: " + sys.argv[1])
o, d = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
with d:
    o.backup(d)
if d.execute("pragma integrity_check").fetchone()[0] != "ok":
    sys.exit("a copia do SQLite falhou na verificacao")
PY
    ) ;;
  *) erro "banco nao suportado: $DB_ENGINE" ;;
esac

# tar devolve 1 quando um arquivo muda durante a leitura: avisa e continua.
empacotar() {
  local rc=0; tar "$@" || rc=$?
  [ "$rc" -le 1 ] || erro "tar falhou (codigo $rc)."
  [ "$rc" -eq 0 ] || echo "AVISO: algum arquivo mudou durante a copia." >&2
}

echo "3/5 Copiando codigo e uploads"
empacotar -czf "$B/codigo.tar.gz" --exclude=.venv --exclude=venv \
  --exclude=node_modules --exclude=__pycache__ -C "$(dirname "$PROJETO")" "$(basename "$PROJETO")"
case "$MEDIA/" in
  /) echo "AVISO: MEDIA_ROOT vazio; nenhum upload copiado em separado." >&2 ;;
  "$PROJETO"/*) echo "    Uploads ja incluidos em codigo.tar.gz" ;;
  *) [ -d "$MEDIA" ] || erro "MEDIA_ROOT nao existe: $MEDIA"
     empacotar -czf "$B/media.tar.gz" -C "$MEDIA" . ;;
esac
if [ -n "${EXTRAS:-}" ]; then
  IFS=: read -r -a lista <<< "$EXTRAS"
  empacotar -czPf "$B/extras.tar.gz" -- "${lista[@]}"
fi
"$PYTHON" -m pip freeze > "$B/requirements-instalado.txt" 2>/dev/null \
  || echo "AVISO: nao consegui listar os pacotes Python." >&2

echo "4/5 Gerando a verificacao de integridade"
(cd "$B" && sha256sum -- * > "$TMP/SHA256SUMS" && mv "$TMP/SHA256SUMS" .)

echo "5/5 Criptografando em um arquivo unico"
g=(--symmetric --cipher-algo AES256)
if [ -n "${SENHA_ARQUIVO:-}" ]; then
  g+=(--batch --pinentry-mode loopback --passphrase-file "$SENHA_ARQUIVO")
fi
tar -cf - -C "$TMP" "$NOME" | gpg "${g[@]}" -o "$TMP/final.gpg"
mv "$TMP/final.gpg" "$DESTINO/$NOME.tar.gpg"

echo
echo "Pronto: $DESTINO/$NOME.tar.gpg ($(du -h "$DESTINO/$NOME.tar.gpg" | cut -f1))"
echo "Para abrir: gpg -d $NOME.tar.gpg | tar -xf -"
