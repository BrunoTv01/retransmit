import csv

from django import forms
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction

MODELOS = ["cidade", "equipe", "estacao", "ativo", "dadoregulatorio", "manutencao", "processosei"]


class Command(BaseCommand):
    help = ("Importa registros novos de um CSV em UTF-8 (separador ; ou ,). O cabeçalho usa os nomes dos campos: "
            "nome;uf;canal_fisico... Se uma linha falhar, nada é gravado.")

    def add_arguments(self, parser):
        parser.add_argument("modelo", choices=MODELOS)
        parser.add_argument("arquivo")
        parser.add_argument("--simular", action="store_true", help="Confere o arquivo sem gravar.")

    def handle(self, modelo, arquivo, simular, **opcoes):
        classe = apps.get_model("rede", modelo)
        campos = {f.name: f for f in classe._meta.fields if f.editable and not f.primary_key
                  and not isinstance(f, models.FileField)}
        try:
            with open(arquivo, encoding="utf-8-sig", newline="") as f:
                cabecalho = f.readline()
                f.seek(0)
                linhas = list(csv.DictReader(f, delimiter=";" if ";" in cabecalho else ","))
                colunas = [c.strip() for c in next(csv.reader([cabecalho], delimiter=";" if ";" in cabecalho else ","), [])]
        except (OSError, UnicodeDecodeError) as e:
            raise CommandError(f"Não consegui ler o arquivo: {e}")
        errados = [c for c in colunas if c not in campos]
        if errados or not linhas:
            raise CommandError(f"Colunas desconhecidas: {', '.join(errados)}. Aceitas: {', '.join(campos)}"
                               if errados else "O arquivo não tem linhas para importar.")
        Form = forms.modelform_factory(classe, fields=list(campos))
        erros = []
        with transaction.atomic():
            for n, linha in enumerate(linhas, start=2):
                inicial = classe()
                dados = {c: getattr(inicial, c) for c, f in campos.items() if f.has_default() and not f.is_relation}
                falhas = []
                for coluna, bruto in linha.items():
                    if coluna is None:
                        falhas.append("há mais valores do que colunas")
                        continue
                    coluna, valor = coluna.strip(), (bruto or "").strip()
                    if not valor:
                        continue
                    f = campos[coluna]
                    if f.is_relation:
                        valor, problema = self.ligar(f, valor)
                        if problema:
                            falhas.append(f"{coluna}: {problema}")
                    elif f.choices:
                        valor = {str(r).lower(): k for k, r in f.flatchoices}.get(valor.lower(), valor)
                    elif isinstance(f, models.BooleanField):
                        valor = {"sim": "true", "não": "false", "nao": "false"}.get(valor.lower(), valor)
                    elif isinstance(f, models.DecimalField) and "," in valor:
                        valor = valor.replace(".", "").replace(",", ".")
                    dados[coluna] = valor
                form = Form(dados)
                if not falhas and form.is_valid():
                    form.save()
                else:
                    falhas += [f"{c}: {' '.join(e)}" for c, e in form.errors.items() if c not in linha or not falhas]
                    erros.append(f"Linha {n}: " + "; ".join(falhas))
            if erros or simular:
                transaction.set_rollback(True)
        if erros:
            raise CommandError("Nada foi importado.\n" + "\n".join(erros[:30]))
        self.stdout.write(self.style.SUCCESS(f"{len(linhas)} registros " + ("conferidos, nada gravado." if simular else "importados.")))

    def ligar(self, campo, valor):
        """Encontra o registro ligado por #número ou pelo nome (com ' / UF', se houver nomes iguais)."""
        qs = campo.related_model.objects.all()
        if valor.startswith("#") and valor[1:].isdecimal():
            achados = qs.filter(pk=valor[1:])
        else:
            nome, _, uf = valor.partition(" / ")
            achados = qs.filter(nome__iexact=nome.strip())
            if uf:
                achados = achados.filter(uf__iexact=uf.strip())
        ids = list(achados.values_list("pk", flat=True)[:2])
        if len(ids) == 1:
            return ids[0], None
        return None, f"'{valor}' " + ("não encontrado" if not ids else "é ambíguo; use #número")
