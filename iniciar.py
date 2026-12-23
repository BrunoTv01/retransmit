#!/usr/bin/env python3
"""Instala e abre o sistema neste computador:  python iniciar.py

Cria o ambiente virtual, o .env com chave própria, o banco e os dados fictícios.
Pode ser rodado de novo: não apaga nada. É para uso local; no servidor, veja o README.
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
if sys.version_info < (3, 10):
    sys.exit("É preciso Python 3.10 ou mais novo.")

venv = RAIZ / ".venv"
python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def rodar(*args):
    codigo = subprocess.call([str(python), *args], cwd=RAIZ)
    if codigo:
        sys.exit(f"Parou em: {' '.join(args)}")


try:
    if not python.exists():
        print("Criando o ambiente virtual...")
        if subprocess.call([sys.executable, "-m", "venv", str(venv)]):
            sys.exit("Não consegui criar o ambiente virtual. No Ubuntu/Debian: sudo apt install python3-venv")
    env = RAIZ / ".env"
    if not env.exists():
        env.write_text(f"SECRET_KEY={secrets.token_urlsafe(50)}\nDEBUG=1\nDEMONSTRACAO=1\nDB_ENGINE=sqlite\n",
                       encoding="utf-8")
        if os.name != "nt":
            env.chmod(0o600)
    texto_env = env.read_text(encoding="utf-8")
    print("Instalando as dependências...")
    rodar("-m", "pip", "install", "-q", "--disable-pip-version-check", "-r",
          "requirements-mysql.txt" if "DB_ENGINE=mysql" in texto_env else "requirements.txt")
    rodar("manage.py", "migrate", "-v", "0")
    rodar("manage.py", "criar_grupos")
    if "DEMONSTRACAO=1" in texto_env:
        rodar("manage.py", "carregar_demo")
    tem_admin = subprocess.run(
        [str(python), "manage.py", "shell", "-c",
         "import sys; from django.contrib.auth import get_user_model as g; "
         "sys.exit(0 if g().objects.filter(is_superuser=True).exists() else 3)"],
        cwd=RAIZ, stdout=subprocess.DEVNULL).returncode
    if tem_admin == 3:
        print("\nCrie o seu usuário administrador:")
        rodar("manage.py", "createsuperuser")
    print("\nPronto. Abra http://127.0.0.1:8000 (Ctrl+C para parar)\n")
    rodar("manage.py", "runserver", "127.0.0.1:8000")
except KeyboardInterrupt:
    print("\nEncerrado.")
