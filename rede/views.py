import csv
import os
import platform
import shutil
from datetime import timedelta
from statistics import mean, median

from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import permission_required, user_passes_test
from django.core.exceptions import FieldDoesNotExist, PermissionDenied
from django.core.paginator import Paginator
from django.db import connection, models
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .fichas import MODULOS
from .models import (Ativo, Cidade, DadoRegulatorio, Equipe, Estacao, FotoManutencao, Manutencao,
                     ProcessoSEI)
from .templatetags.ficha import texto


def _pode(user, acao, modelo):
    return user.has_perm(f"rede.{acao}_{modelo._meta.model_name}")


# ---------- Listas ----------

def _buscar(consulta, modelo, termo, relacoes):
    """Procura o termo em todos os campos de texto, inclusive nos nomes das opções e registros ligados."""
    q = Q()
    for f in modelo._meta.fields:
        if f.choices:
            chaves = [k for k, nome in f.flatchoices if termo.lower() in str(nome).lower()]
            if chaves:
                q |= Q(**{f"{f.name}__in": chaves})
        elif isinstance(f, (models.CharField, models.TextField)) and not isinstance(f, models.FileField):
            q |= Q(**{f"{f.name}__icontains": termo})
    for r in relacoes:
        q |= Q(**{f"{r}__nome__icontains": termo})
    numero = termo.lstrip("#")
    if numero.isdecimal() and len(numero) < 10:
        q |= Q(pk=int(numero))
        for canal in ("canal", "canal_fisico"):
            if canal in {f.name for f in modelo._meta.fields} and int(numero) < 32768:
                q |= Q(**{canal: int(numero)})
    return consulta.filter(q)


def _consulta(request, conf):
    modelo = conf["modelo"]
    qs = modelo.objects.select_related(*conf["relacoes"])
    termo = request.GET.get("q", "").replace("\x00", "").strip()
    if termo:
        qs = _buscar(qs, modelo, termo, conf["relacoes"])
    filtros = []
    for nome in conf["filtros"]:
        campo = modelo._meta.get_field(nome)
        if campo.is_relation:
            opcoes = [(str(e.pk), e.nome) for e in Equipe.objects.all()]
        elif campo.choices:
            opcoes = [(k, r) for k, r in campo.flatchoices if k]
        else:
            opcoes = [(v, v) for v in modelo.objects.order_by(nome).values_list(nome, flat=True).distinct()]
        atual = request.GET.get(nome, "")
        if atual in dict(opcoes):
            qs = qs.filter(**{nome: atual})
        filtros.append({"nome": nome, "rotulo": campo.verbose_name, "opcoes": opcoes, "atual": atual})
    atencao = request.GET.get("atencao", "")
    if atencao in conf.get("atencao", {}):
        if modelo is DadoRegulatorio:
            qs = qs.filter(DadoRegulatorio.filtro(atencao))
        else:
            qs = qs.filter(status="ANDAMENTO", data_referencia=None)
    else:
        atencao = ""
    ordem = request.GET.get("ordem", "")
    reais = {f.name for f in modelo._meta.fields}
    if ordem.lstrip("-") in {c[1] for c in conf["colunas"]} & reais:
        nome = ordem.lstrip("-")
        if modelo._meta.get_field(nome).is_relation:
            nome += "__nome"
        qs = qs.order_by(("-" if ordem.startswith("-") else "") + nome, "pk")
    else:
        ordem = ""
    return qs, {"termo": termo, "filtros": filtros, "atencao": conf.get("atencao", {}).get(atencao),
                "ordem": ordem, "ordenaveis": reais}


def _contexto_lista(request, modulo):
    conf = MODULOS[modulo]
    qs, ctx = _consulta(request, conf)
    por_pagina = request.GET.get("por_pagina")
    por_pagina = int(por_pagina) if por_pagina in ("12", "25", "50", "100") else 12
    pagina = Paginator(qs, por_pagina).get_page(request.GET.get("pagina"))
    colunas = []
    for rotulo, campo, *_ in conf["colunas"]:
        ativo = ctx["ordem"].lstrip("-") == campo
        colunas.append({"rotulo": rotulo, "ordem": None if campo not in ctx["ordenaveis"] else
                        ("-" if ativo and not ctx["ordem"].startswith("-") else "") + campo,
                        "seta": ("↓" if ctx["ordem"].startswith("-") else "↑") if ativo else "↕"})
    ctx.update(conf=conf, modulo=modulo, secao=modulo, pagina=pagina, colunas=colunas,
               campos=[c[1] for c in conf["colunas"]], por_pagina=por_pagina,
               subcampo=(conf["colunas"][0] + (None,))[2],
               paginas=pagina.paginator.get_elided_page_range(pagina.number, on_each_side=1, on_ends=1),
               pode_criar=_pode(request.user, "add", conf["modelo"]))
    return ctx


def lista(request, modulo):
    if modulo == "estacoes":
        return redirect("estacoes")
    return render(request, "rede/lista.html", _contexto_lista(request, modulo))


def estacoes(request):
    ctx = _contexto_lista(request, "estacoes")
    interior = Q(uf="SP", servico__in=["RTVD", "ECRD"])
    ativa, inativa = Q(status="ATIVA"), Q(status="INATIVA")
    n = Estacao.objects.aggregate(
        total=Count("pk"), ativas=Count("pk", ativa), inativas=Count("pk", inativa),
        i_total=Count("pk", interior), i_ativas=Count("pk", interior & ativa),
        i_inativas=Count("pk", interior & inativa))
    ctx["cartoes"] = [
        ("Estações cadastradas", n["total"], "Total da rede"), ("Em operação", n["ativas"], "Status: ativa"),
        ("Sem operação", n["inativas"], "Status: inativa"),
        ("Interior de SP: total", n["i_total"], "RTVD e ECRD, UF SP"),
        ("Interior de SP: em operação", n["i_ativas"], "RTVD e ECRD, ativas"),
        ("Interior de SP: inativas", n["i_inativas"], "RTVD e ECRD, inativas")]
    return render(request, "rede/lista.html", ctx)


def exportar(request, modulo):
    conf = MODULOS[modulo]
    qs, _ = _consulta(request, conf)
    campos = [f for f in conf["modelo"]._meta.fields]
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="{modulo}-{timezone.localdate()}.csv"'
    resposta.write("\ufeff")
    escritor = csv.writer(resposta, delimiter=";")
    escritor.writerow([f.verbose_name for f in campos])
    relacoes = [f.name for f in campos if f.is_relation]
    for o in qs.select_related(*relacoes):
        linha = []
        for f in campos:
            v = texto(o, f.name)
            # Evita que o Excel execute como fórmula um texto digitado por alguém.
            if isinstance(getattr(o, f.name), str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                v = "'" + v
            linha.append(v)
        escritor.writerow(linha)
    return resposta


# ---------- Ficha e formulário ----------

def _ponto(objeto):
    if objeto.latitude is None or objeto.longitude is None:
        return None
    return {"id": objeto.pk, "lat": float(objeto.latitude), "lon": float(objeto.longitude)}


def _ponto_estacao(e):
    p = _ponto(e)
    if not p:
        return None
    p.update(nome=f"{e.nome} / {e.uf}", ativa=e.status == "ATIVA", url=e.get_absolute_url(),
             info=" · ".join(str(x) for x in (e.servico, f"Canal {e.canal_fisico}" if e.canal_fisico else "",
                                             e.equipe.nome if e.equipe else "", e.get_status_display()) if x),
             raio=float(e.raio_km) if e.raio_km else None)
    limites = [e.mancha_sul, e.mancha_oeste, e.mancha_norte, e.mancha_leste]
    if e.mancha and None not in limites:
        s, o, n, l = map(float, limites)
        p["mancha"] = {"url": reverse("arquivo", args=["estacao", e.pk, "mancha"]), "limites": [[s, o], [n, l]]}
    return p


def detalhe(request, modulo, pk):
    conf = MODULOS[modulo]
    objeto = get_object_or_404(conf["modelo"].objects.select_related(*conf["relacoes"]), pk=pk)
    ctx = {"conf": conf, "modulo": modulo, "secao": modulo, "objeto": objeto,
           "pode_editar": _pode(request.user, "change", conf["modelo"])}
    if modulo == "estacoes":
        ctx["ponto"] = _ponto_estacao(objeto)
        ctx["ligados"] = [
            ("Manutenções", objeto.manutencoes.select_related("equipe"), "manutencoes"),
            ("Inventário", objeto.ativos.select_related("equipe"), "inventario"),
            ("Dados regulatórios", objeto.regulatorios.all(), "regulatorios")]
        ctx["fotos"] = FotoManutencao.objects.filter(manutencao__estacao=objeto).select_related(
            "manutencao").order_by("-manutencao__data", "pk")[:60]
    elif modulo == "regulatorios":
        ctx["ponto"] = _ponto(objeto)
        if ctx["ponto"]:
            ctx["ponto"].update(nome=objeto.estacao.nome, ativa=True, info="Coordenadas da licença", url=None)
    elif modulo == "manutencoes":
        ctx["fotos"] = objeto.fotos.select_related("manutencao")
        ctx["form_foto"] = FotoForm() if ctx["pode_editar"] else None
    return render(request, "rede/detalhe.html", ctx)


class FotoForm(forms.ModelForm):
    class Meta:
        model = FotoManutencao
        fields = ["categoria", "imagem"]


def _formulario(conf):
    modelo = conf["modelo"]
    reais = {f.name: f for f in modelo._meta.fields if f.editable}
    nomes = [c for _, campos in conf["abas"] for c in campos if c in reais]
    widgets = {}
    for n in nomes:
        f = reais[n]
        if isinstance(f, models.DateTimeField):
            widgets[n] = forms.DateTimeInput({"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
        elif isinstance(f, models.DateField):
            widgets[n] = forms.DateInput({"type": "date"}, format="%Y-%m-%d")
        elif isinstance(f, models.TextField):
            widgets[n] = forms.Textarea({"rows": 4})
    return forms.modelform_factory(modelo, fields=nomes, widgets=widgets)


def _registrar(request, objeto, acao, form):
    LogEntry.objects.create(user=request.user, content_type_id=_tipo(objeto), object_id=str(objeto.pk),
                            object_repr=str(objeto)[:200], action_flag=acao,
                            change_message="Portal: " + ", ".join(str(form.fields[c].label) for c in form.changed_data))


def _tipo(objeto):
    from django.contrib.contenttypes.models import ContentType
    return ContentType.objects.get_for_model(objeto).pk


def editar(request, modulo, pk=None):
    conf = MODULOS[modulo]
    modelo = conf["modelo"]
    if not _pode(request.user, "change" if pk else "add", modelo):
        raise PermissionDenied
    objeto = get_object_or_404(modelo, pk=pk) if pk else None
    inicial = {}
    if not pk and request.GET.get("estacao", "").isdecimal() and modulo in ("manutencoes", "inventario", "regulatorios"):
        origem = Estacao.objects.filter(pk=request.GET["estacao"]).first()
        if origem:
            inicial = {"estacao": origem.pk, "equipe": origem.equipe_id}
    form = _formulario(conf)(request.POST or None, request.FILES or None, instance=objeto, initial=inicial)
    if request.method == "POST" and form.is_valid():
        novo = form.save(commit=False)
        if modulo == "manutencoes" and not pk:
            novo.criado_por = request.user
        novo.save()
        _registrar(request, novo, CHANGE if pk else ADDITION, form)
        messages.success(request, "Registro salvo.")
        return redirect(novo)
    grupos = [(t, [form[c] for c in campos if c in form.fields]) for t, campos in conf["abas"]]
    return render(request, "rede/form.html", {
        "conf": conf, "modulo": modulo, "secao": modulo, "objeto": objeto, "form": form, "grupos": grupos,
        "voltar": objeto.get_absolute_url() if objeto else reverse("lista", args=[modulo])})


@require_POST
@permission_required("rede.change_manutencao", raise_exception=True)
def foto_nova(request, pk):
    manutencao = get_object_or_404(Manutencao, pk=pk)
    form = FotoForm(request.POST, request.FILES)
    if form.is_valid():
        form.instance.manutencao = manutencao
        form.save()
        _registrar(request, form.instance, ADDITION, form)
        messages.success(request, "Foto adicionada.")
    else:
        for erros in form.errors.values():
            messages.error(request, " ".join(erros))
    return redirect(manutencao)


def arquivo(request, modelo, pk, campo):
    """Entrega uploads somente a quem está logado."""
    try:
        classe = apps.get_model("rede", modelo)
        if not isinstance(classe._meta.get_field(campo), models.FileField):
            raise Http404
    except (LookupError, FieldDoesNotExist):
        raise Http404
    anexo = getattr(get_object_or_404(classe, pk=pk), campo)
    if not anexo or not anexo.storage.exists(anexo.name):
        raise Http404("Arquivo não encontrado.")
    nome = os.path.basename(anexo.name)
    visivel = nome.lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp"))
    return FileResponse(anexo.open("rb"), filename=nome, as_attachment="baixar" in request.GET or not visivel)


# ---------- Mapa e cobertura ----------

def mapa(request):
    qs = Estacao.objects.select_related("equipe").exclude(situacao="CANCELADA")
    pontos = [p for p in map(_ponto_estacao, qs) if p]
    return render(request, "rede/mapa.html", {"secao": "mapa", "pontos": pontos,
                                              "sem_posicao": qs.count() - len(pontos)})


def cobertura(request):
    C = Cidade.Cobertura
    base = Cidade.objects.all()
    somas = {c: {"n": 0, "pop": 0} for c in C.values}
    for linha in base.order_by().values("cobertura").annotate(n=Count("pk"), pop=Sum("populacao")):
        somas[linha["cobertura"]] = {"n": linha["n"], "pop": linha["pop"] or 0}
    total = sum(s["pop"] for s in somas.values())
    pct = lambda v: round(100 * v / total, 2) if total else 0
    atendida = somas[C.PROPRIA]["pop"] + somas[C.OUTRA]["pop"]
    qs = base.select_related("atendida_por").order_by("nome", "uf")
    termo = request.GET.get("q", "").replace("\x00", "").strip()
    if termo:
        qs = qs.filter(Q(nome__icontains=termo) | Q(codigo_ibge__startswith=termo))
    tipo = request.GET.get("tipo", "")
    if tipo in C.values:
        qs = qs.filter(cobertura=tipo)
    pagina = Paginator(qs, 20).get_page(request.GET.get("pagina"))
    return render(request, "rede/cobertura.html", {
        "secao": "cobertura", "pagina": pagina, "termo": termo, "tipo": tipo, "tipos": C.choices,
        "paginas": pagina.paginator.get_elided_page_range(pagina.number, on_each_side=1, on_ends=1),
        "cartoes": [("Cidades atendidas", somas[C.PROPRIA]["n"] + somas[C.OUTRA]["n"], ""),
                    ("Com TX próprio", somas[C.PROPRIA]["n"], ""),
                    ("Atendidas por outra estação", somas[C.OUTRA]["n"], ""),
                    ("Sem cobertura", somas[C.SEM]["n"], "")],
        "populacao": [("Atendida", atendida, pct(atendida)), ("Não atendida", somas[C.SEM]["pop"], pct(somas[C.SEM]["pop"])),
                      ("A confirmar", somas[C.CONFIRMAR]["pop"], pct(somas[C.CONFIRMAR]["pop"]))],
        "total": total, "pode_editar": _pode(request.user, "change", Cidade)})


@permission_required("rede.change_cidade", raise_exception=True)
def cobertura_editar(request, pk):
    cidade = get_object_or_404(Cidade, pk=pk)
    Form = forms.modelform_factory(Cidade, fields=["populacao", "cobertura", "atendida_por"])
    form = Form(request.POST or None, instance=cidade)
    if request.method == "POST" and form.is_valid():
        form.save()
        _registrar(request, cidade, CHANGE, form)
        messages.success(request, f"Cobertura de {cidade} atualizada.")
        return redirect("cobertura")
    return render(request, "rede/form.html", {
        "conf": {"sobre": "Cobertura"}, "secao": "cobertura", "objeto": cidade, "form": form,
        "grupos": [("Cobertura da cidade", list(form))], "voltar": reverse("cobertura")})


# ---------- Painéis ----------

def _barras(pares):
    """[(rótulo, valor, nota)] com a largura de cada barra em relação à maior."""
    maior = max([p[1] for p in pares], default=0) or 1
    return [{"rotulo": p[0], "valor": p[1], "nota": p[2] if len(p) > 2 else "", "pct": round(100 * p[1] / maior)}
            for p in pares]


def painel_manutencoes(request):
    agora = timezone.now()
    hoje = timezone.localdate()
    passado = Manutencao.objects.filter(data__lte=agora)
    ano, mes = Q(data__gte=agora - timedelta(365)), Q(data__gte=agora - timedelta(30))
    n = passado.aggregate(ano=Count("pk", ano), mes=Count("pk", mes))

    visitas = {}
    for estacao, quando in passado.order_by("estacao_id", "data").values_list("estacao_id", "data"):
        dia = timezone.localtime(quando).date()
        dias = visitas.setdefault(estacao, [])
        if not dias or dias[-1] != dia:  # vários relatórios no mesmo dia contam como uma visita
            dias.append(dia)
    intervalos = [(b - a).days for d in visitas.values() for a, b in zip(d, d[1:])]

    rede = Estacao.objects.exclude(situacao="CANCELADA")
    com, sem = [], []
    for e in rede:
        if e.pk in visitas:
            com.append({"e": e, "ultima": visitas[e.pk][-1], "dias": (hoje - visitas[e.pk][-1]).days})
        else:
            sem.append(e)
    com.sort(key=lambda x: -x["dias"])
    equipes = passado.order_by().values("equipe__nome").annotate(a=Count("pk", ano), m=Count("pk", mes)).order_by("-a")
    tipos = dict(Manutencao.Tipo.choices)
    por_tipo = passado.filter(ano).order_by().values("tipo").annotate(n=Count("pk")).order_by("-n")
    return render(request, "rede/painel_manutencoes.html", {
        "secao": "manutencoes", "conf": MODULOS["manutencoes"], "modulo": "manutencoes",
        "cartoes": [
            ("Relatórios cadastrados", Manutencao.objects.count(), "Todo o histórico"),
            ("Últimos 30 dias", n["mes"], "Pela data do atendimento"),
            ("Últimos 365 dias", n["ano"], "Sem datas futuras"),
            ("Intervalo médio entre visitas", f"{mean(intervalos):.1f} dias".replace(".", ",") if intervalos else "—",
             f"{len(intervalos)} intervalos, mediana de {median(intervalos):.0f} dias" if intervalos else "Sem dados"),
            ("Última visita há 90 dias ou mais", sum(x["dias"] >= 90 for x in com), "Estações com atendimento"),
            ("Sem histórico de visita", len(sem), "Nenhuma manutenção registrada")],
        "equipes": _barras([(x["equipe__nome"], x["a"], f"{x['m']} em 30 dias") for x in equipes]),
        "tipos": _barras([(tipos[x["tipo"]], x["n"]) for x in por_tipo]),
        "antigas": com[:8], "sem": sem[:8], "n_sem": len(sem)})


def painel_regulatorio(request):
    hoje = timezone.localdate()
    base = DadoRegulatorio.objects.select_related("estacao")
    f = DadoRegulatorio.filtro
    contar = lambda nome: base.filter(f(nome)).count()

    def linhas(nome, campo, limite):
        itens = []
        for r in base.filter(f(nome)).order_by(campo.replace("conformidade_vencimento", "conformidade_emissao"))[:limite]:
            dia = getattr(r, campo)
            itens.append({"r": r, "data": dia, "dias": (dia - hoje).days})
        return itens

    total = base.count()
    servicos = base.order_by().values("servico").annotate(n=Count("pk")).order_by("-n")
    situacoes = base.order_by().values("status_anatel").annotate(n=Count("pk")).order_by("-n")
    nomes = dict(DadoRegulatorio.StatusAnatel.choices)
    pct = lambda n: f"{100 * n / total:.1f}%".replace(".", ",") if total else ""
    return render(request, "rede/painel_regulatorio.html", {
        "secao": "regulatorios", "conf": MODULOS["regulatorios"], "modulo": "regulatorios", "hoje": hoje,
        "cartoes": [
            ("Registros regulatórios", total, "Cadastros da rede", "", ""),
            ("Canal licenciado", contar("licenciados"), "TV-C4, AM-C4 e FM-C4", "licenciados", ""),
            ("Licenças vencidas", contar("vencidas"), "Validade anterior a hoje", "vencidas", "ruim"),
            ("Vencem em até 90 dias", contar("a_vencer"), "Inclui os vencimentos de hoje", "a_vencer", "alerta"),
            ("Sem validade informada", contar("sem_validade"), "Fora do cálculo de vencimentos", "sem_validade", ""),
            ("Prazos Anatel/MCOM", contar("prazos"), "Vencidos ou em até 30 dias", "prazos", "alerta")],
        "tabelas": [
            ("Próximas licenças a vencer", "a_vencer", linhas("a_vencer", "validade", 10)),
            ("Licenças vencidas", "vencidas", linhas("vencidas", "validade", 6)),
            ("Prazos Anatel / MCOM", "prazos", linhas("prazos", "prazo", 6)),
            ("Relatórios de Conformidade/RNI a vencer", "rni_a_vencer",
             linhas("rni_a_vencer", "conformidade_vencimento", 6)),
            ("Relatórios de Conformidade/RNI vencidos", "rni_vencidos",
             linhas("rni_vencidos", "conformidade_vencimento", 6))],
        "sem_data": contar("rni_sem_data"),
        "servicos": _barras([(x["servico"] or "Não informado", x["n"], pct(x["n"])) for x in servicos]),
        "situacoes": _barras([(nomes.get(x["status_anatel"], "Não informada"), x["n"], pct(x["n"])) for x in situacoes])})


def painel_sei(request):
    hoje = timezone.localdate()
    todos = ProcessoSEI.objects.select_related("cidade")
    abertos = todos.filter(status="ANDAMENTO")
    enviados = abertos.filter(origem="ENVIADO")
    espera = [{"p": p, "dias": (hoje - p.data_referencia).days}
              for p in enviados.filter(data_referencia__lte=hoje).order_by("data_referencia")]
    faixas = [("Até 7 dias", 0, 7), ("8 a 15 dias", 8, 15), ("16 a 30 dias", 16, 30), ("Mais de 30 dias", 31, 10**6)]
    vencidos = Q(vencimento__lt=hoje)
    orgaos = abertos.order_by().values("orgao").annotate(
        n=Count("pk"), v=Count("pk", vencidos), a=Count("pk", Q(origem="ENVIADO"))).order_by("orgao")
    nomes = dict(ProcessoSEI.Orgao.choices)
    return render(request, "rede/painel_sei.html", {
        "secao": "controles-sei", "conf": MODULOS["controles-sei"], "modulo": "controles-sei",
        "pode_criar": _pode(request.user, "add", ProcessoSEI),
        "cartoes": [
            ("Em andamento", abertos.count(), f"{todos.count()} processos no total", ""),
            ("Concluídos", todos.filter(status="CONCLUIDO").count(), "Processos finalizados", ""),
            ("Aguardando resposta", enviados.count(), "Enviados e em andamento", ""),
            ("Respostas a enviar", abertos.filter(origem="RECEBIDO").count(), "Recebidos e em andamento", ""),
            ("Prazos vencidos", abertos.filter(vencidos).count(), "", "ruim"),
            ("Vencem hoje", abertos.filter(vencimento=hoje).count(), "", "alerta"),
            ("Vencem em até 7 dias", abertos.filter(vencimento__gt=hoje, vencimento__lte=hoje + timedelta(7)).count(),
             "Sem contar hoje", "")],
        "sem_data": abertos.filter(data_referencia=None).count(),
        "atencao": abertos.filter(vencimento__lte=hoje + timedelta(7)).order_by("vencimento")[:10],
        "espera": espera[:10],
        "media": f"{mean(x['dias'] for x in espera):.1f}".replace(".", ",") if espera else None,
        "faixas": _barras([(r, sum(a <= x["dias"] <= b for x in espera)) for r, a, b in faixas]),
        "orgaos": [{**x, "nome": nomes[x["orgao"]]} for x in orgaos]})


# ---------- Administração ----------

def _gb(n):
    return f"{n / 1024 ** 3:.1f} GB".replace(".", ",")


def _memoria():
    try:
        with open("/proc/meminfo") as f:
            m = {k: int(v.split()[0]) * 1024 for k, v in (linha.split(":") for linha in f)}
        return m["MemTotal"], m["MemTotal"] - m["MemAvailable"]
    except (OSError, KeyError, ValueError):
        return None  # Windows e macOS


@user_passes_test(lambda u: u.is_staff)
def administracao(request):
    disco = shutil.disk_usage(settings.BASE_DIR)
    saude = [("Disco", round(100 * disco.used / disco.total), f"{_gb(disco.used)} de {_gb(disco.total)}")]
    mem = _memoria()
    if mem:
        saude.append(("Memória", round(100 * mem[1] / mem[0]), f"{_gb(mem[1])} de {_gb(mem[0])}"))
    if hasattr(os, "getloadavg"):
        carga, cpus = os.getloadavg()[0], os.cpu_count() or 1
        saude.append(("Carga da CPU", min(100, round(100 * carga / cpus)),
                      f"{carga:.2f} em {cpus} CPUs (1 minuto)".replace(".", ",")))
    User = get_user_model()
    pode_usuarios = request.user.has_perm("auth.view_user")
    return render(request, "rede/administracao.html", {
        "secao": "administracao", "saude": saude,
        "sistema": [("Servidor", platform.node()), ("Python", platform.python_version()),
                    ("Banco de dados", connection.vendor)],
        "totais": [(m._meta.verbose_name_plural.capitalize(), m.objects.count())
                   for m in (Estacao, Manutencao, Ativo, DadoRegulatorio, ProcessoSEI, Cidade)],
        "usuarios": User.objects.prefetch_related("groups").order_by("username") if pode_usuarios else None,
        "registros": LogEntry.objects.select_related("user", "content_type")[:30]
        if request.user.has_perm("admin.view_logentry") else None})
