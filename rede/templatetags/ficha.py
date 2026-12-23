import datetime
from decimal import Decimal

from django import template
from django.db.models import Model
from django.db.models.fields.files import FieldFile, ImageFieldFile
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.html import format_html

register = template.Library()
CORES = {"ATIVA": "ok", "OPERANDO": "ok", "CONCLUIDO": "ok", "No prazo": "ok", "PROPRIA": "ok",
         "INATIVA": "ruim", "SEM_OPERACAO": "ruim", "CANCELADA": "ruim", "Vencido": "ruim", "NEGADA": "ruim",
         "SEM_LICENCA": "alerta", "IMPLANTACAO": "alerta", "ANDAMENTO": "alerta", "Vence hoje": "alerta",
         "CONFIRMAR": "alerta", "EMERGENCIAL": "ruim", "CORRETIVA": "alerta", "PREVENTIVA": "ok",
         "OUTRA": "info", "SITE_SURVEY": "info", "TV-C4": "ok", "AM-C4": "ok", "FM-C4": "ok"}


def texto(objeto, campo):
    """Valor pronto para leitura: escolhas, datas e números no formato brasileiro."""
    valor = getattr(objeto, campo)
    exibir = getattr(objeto, f"get_{campo}_display", None)
    if exibir and valor:
        return exibir()
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, datetime.datetime):
        return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, datetime.date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, Decimal):
        return formats.number_format(valor.normalize() if valor else 0, use_l10n=True)
    if isinstance(valor, Model) and valor._meta.model_name == "estacao":
        return f"{valor.nome} / {valor.uf}"
    return str(valor)


@register.simple_tag
def valor(objeto, campo):
    bruto = getattr(objeto, campo)
    if isinstance(bruto, FieldFile):
        if not bruto:
            return "—"
        url = reverse("arquivo", args=[objeto._meta.model_name, objeto.pk, campo])
        if isinstance(bruto, ImageFieldFile):
            return format_html('<a href="{0}" target="_blank"><img class="miniatura" src="{0}" alt=""></a>', url)
        return format_html('<a href="{0}" target="_blank" rel="noopener">Abrir ↗</a> &nbsp; '
                           '<a href="{0}?baixar=1">Baixar ↓</a>', url)
    escrito = texto(objeto, campo)
    if not escrito:
        return "—"
    if campo.endswith("_url"):
        return format_html('<a href="{0}" target="_blank" rel="noopener noreferrer">{0}</a>', escrito)
    if isinstance(bruto, Model) and hasattr(bruto, "get_absolute_url"):
        return format_html('<a href="{}">{}</a>', bruto.get_absolute_url(), escrito)
    if isinstance(bruto, str) and bruto in CORES:
        return format_html('<span class="selo {}">{}</span>', CORES[bruto], escrito)
    return escrito


@register.filter
def rotulo(objeto, campo):
    if campo == "conformidade_vencimento":
        return "Vencimento do Relatório de Conformidade/RNI"
    return objeto._meta.get_field(campo).verbose_name


@register.simple_tag(takes_context=True)
def trocar(context, **novos):
    """Querystring atual com alguns parâmetros trocados."""
    q = context["request"].GET.copy()
    for chave, v in novos.items():
        if v in (None, ""):
            q.pop(chave, None)
        else:
            q[chave] = v
    return "?" + q.urlencode()


@register.simple_tag
def textual(objeto, campo):
    return texto(objeto, campo)


@register.filter
def split(s):
    return s.split()
