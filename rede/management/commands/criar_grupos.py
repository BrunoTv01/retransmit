from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Cria os grupos Consulta, Técnico e Gestor com suas permissões."

    def handle(self, *args, **opcoes):
        rede = Permission.objects.filter(content_type__app_label="rede")
        tecnico = [f"{a}_{m}" for a in ("add", "change") for m in ("manutencao", "fotomanutencao", "ativo")]
        grupos = {
            "Consulta": rede.filter(codename__startswith="view_"),
            "Técnico": rede.filter(codename__in=tecnico) | rede.filter(codename__startswith="view_"),
            "Gestor": rede,
        }
        for nome, permissoes in grupos.items():
            Group.objects.get_or_create(name=nome)[0].permissions.set(permissoes)
        self.stdout.write("Grupos prontos: " + ", ".join(grupos))
