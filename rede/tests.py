import io
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .fichas import MODULOS
from .models import Ativo, Cidade, DadoRegulatorio, Equipe, Estacao, Manutencao, ProcessoSEI, somar_anos

PASTA = tempfile.mkdtemp()


def png():
    b = io.BytesIO()
    Image.new("RGB", (4, 4), "green").save(b, "PNG")
    return SimpleUploadedFile("foto.png", b.getvalue(), "image/png")


@override_settings(MEDIA_ROOT=PASTA)
class Sistema(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("criar_grupos", stdout=io.StringIO())
        call_command("carregar_demo", stdout=io.StringIO())
        cls.admin = User.objects.create_superuser("admin")
        for nome in ("Consulta", "Técnico", "Gestor"):
            User.objects.create_user(nome).groups.add(Group.objects.get(name=nome))

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(PASTA, ignore_errors=True)

    def entrar(self, nome):
        self.client.force_login(User.objects.get(username=nome))

    def paginas(self):
        urls = [reverse(n) for n in ("estacoes", "mapa", "cobertura", "painel_manutencoes", "painel_regulatorio",
                                     "painel_sei", "administracao")]
        for m, c in MODULOS.items():
            pk = c["modelo"].objects.first().pk
            urls += [reverse("lista", args=[m]), reverse("exportar", args=[m]), reverse("novo", args=[m]),
                     reverse("detalhe", args=[m, pk]), reverse("editar", args=[m, pk])]
        return urls + [reverse("cobertura_editar", args=[Cidade.objects.first().pk])]

    def test_todas_as_paginas_abrem_e_exigem_login(self):
        for url in self.paginas():
            r = self.client.get(url)
            self.assertRedirects(r, f"/entrar/?next={url}", fetch_redirect_response=False)
        self.entrar("admin")
        for url in self.paginas():
            self.assertEqual(self.client.get(url, follow=True).status_code, 200, url)

    def test_busca_filtros_e_ordem(self):
        self.entrar("Consulta")
        for m, c in MODULOS.items():
            url = reverse("lista", args=[m])
            for coluna in c["colunas"]:
                for s in ("", "-"):
                    self.assertEqual(self.client.get(url, {"ordem": s + coluna[1]}, follow=True).status_code, 200)
            for f in c["filtros"]:
                self.assertEqual(self.client.get(url, {f: "inválido"}, follow=True).status_code, 200)
            for a in c.get("atencao", {}):
                self.assertEqual(self.client.get(url, {"atencao": a}).status_code, 200)
            self.assertEqual(self.client.get(url, {"q": "38", "ordem": "senha", "pagina": "x"}, follow=True).status_code, 200)
        r = self.client.get(reverse("estacoes"), {"status": "INATIVA"})
        self.assertEqual(r.context["pagina"].paginator.count, Estacao.objects.filter(status="INATIVA").count())
        r = self.client.get(reverse("lista", args=["manutencoes"]), {"q": "emergencial"})
        self.assertEqual(r.context["pagina"].paginator.count, Manutencao.objects.filter(tipo="EMERGENCIAL").count())

    def test_permissoes(self):
        permitido = {"Consulta": [], "Técnico": ["manutencoes", "inventario"], "Gestor": list(MODULOS)}
        for nome, pode in permitido.items():
            self.entrar(nome)
            for m in MODULOS:
                esperado = 200 if m in pode else 403
                self.assertEqual(self.client.get(reverse("novo", args=[m])).status_code, esperado, (nome, m))
                self.assertEqual(self.client.post(reverse("novo", args=[m])).status_code, esperado, (nome, m))
            self.assertEqual(self.client.get(reverse("administracao")).status_code, 302)

    def test_criar_editar_e_registrar_autor(self):
        self.entrar("Técnico")
        e = Estacao.objects.first()
        self.client.post(reverse("novo", args=["manutencoes"]), {
            "estacao": e.pk, "data": "2026-01-15T10:30", "tipo": "CORRETIVA", "equipe": e.equipe_id,
            "servico_realizado": "Troca de fonte", "potencia_direta": "51.58"})
        m = Manutencao.objects.get(servico_realizado="Troca de fonte")
        self.assertEqual((m.criado_por.username, str(m.potencia_direta)), ("Técnico", "51.58"))
        self.assertEqual(timezone.localtime(m.data).hour, 10)
        url = reverse("editar", args=["manutencoes", m.pk])
        self.assertContains(self.client.get(url), 'value="2026-01-15T10:30"')

    def test_salvar_sem_mudar_preserva_tudo(self):
        self.entrar("Gestor")
        for m, c in MODULOS.items():
            o = c["modelo"].objects.first()
            antes = c["modelo"].objects.filter(pk=o.pk).values().get()
            url = reverse("editar", args=[m, o.pk])
            form = self.client.get(url).context["form"]
            dados = {}
            for b in form:
                v = b.field.widget.format_value(b.value())
                if v is not None and not b.field.widget.needs_multipart_form:
                    dados[b.html_name] = v
            self.assertEqual(self.client.post(url, dados).status_code, 302, m)
            depois = c["modelo"].objects.filter(pk=o.pk).values().get()
            if m == "manutencoes":  # o campo do navegador guarda até o minuto
                antes["data"] = antes["data"].replace(second=0, microsecond=0)
            self.assertEqual(antes, depois, m)

    def test_fotos_e_arquivos_protegidos(self):
        m = Manutencao.objects.first()
        url = reverse("foto_nova", args=[m.pk])
        self.entrar("Consulta")
        self.assertEqual(self.client.post(url, {"categoria": "GERAL", "imagem": png()}).status_code, 403)
        self.entrar("Técnico")
        falsa = SimpleUploadedFile("x.png", b"<script>")
        self.client.post(url, {"categoria": "GERAL", "imagem": falsa})
        self.assertEqual(m.fotos.count(), 0)
        self.client.post(url, {"categoria": "GERAL", "imagem": png()})
        foto = reverse("arquivo", args=["fotomanutencao", m.fotos.get().pk, "imagem"])
        r = self.client.get(foto)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        b"".join(r.streaming_content)  # lê até o fim, o que fecha o arquivo
        self.assertEqual(self.client.get(reverse("arquivo", args=["estacao", 1, "nome"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("arquivo", args=["nada", 1, "x"])).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(foto).status_code, 302)

    def test_prazos_regulatorios(self):
        hoje = date(2026, 12, 23)
        DadoRegulatorio.objects.all().delete()
        e = Estacao.objects.first()

        def tem(filtro, **k):
            r = DadoRegulatorio.objects.create(estacao=e, **k)
            return DadoRegulatorio.objects.filter(DadoRegulatorio.filtro(filtro, hoje), pk=r.pk).exists()

        self.assertTrue(tem("vencidas", validade=hoje - timedelta(1)))
        self.assertFalse(tem("vencidas", validade=hoje))
        self.assertTrue(tem("a_vencer", validade=hoje))
        self.assertTrue(tem("a_vencer", validade=hoje + timedelta(90)))
        self.assertFalse(tem("a_vencer", validade=hoje + timedelta(91)))
        self.assertTrue(tem("rni_a_vencer", conformidade_emissao=date(2022, 1, 11)))
        self.assertTrue(tem("rni_vencidos", conformidade_emissao=date(2021, 12, 22)))
        self.assertFalse(tem("rni_vencidos", conformidade_emissao=date(2021, 12, 23)))
        self.assertFalse(tem("rni_sem_data"))
        self.assertEqual(somar_anos(date(2024, 2, 29), 5), date(2029, 2, 28))

    def test_prazo_sei(self):
        hoje = timezone.localdate()
        c = Cidade.objects.first()

        def situacao(dias, **k):
            p = ProcessoSEI.objects.create(cidade=c, orgao="MCOM", origem="ENVIADO", numero="1", assunto="x",
                                           prazo_dias=10, data_referencia=hoje - timedelta(dias), **k)
            return p.situacao_prazo

        self.assertEqual([situacao(9), situacao(10), situacao(11), situacao(11, status="CONCLUIDO")],
                         ["No prazo", "Vence hoje", "Vencido", "Concluído"])

    def test_cobertura_exige_estacao(self):
        self.entrar("Gestor")
        c = Cidade.objects.filter(cobertura="SEM").first()
        url = reverse("cobertura_editar", args=[c.pk])
        self.assertEqual(self.client.post(url, {"cobertura": "OUTRA"}).status_code, 200)
        self.assertEqual(self.client.post(url, {"cobertura": "OUTRA", "atendida_por": Estacao.objects.first().pk}).status_code, 302)

    def test_csv_nao_executa_formula(self):
        e = Estacao.objects.first()
        Ativo.objects.create(estacao=e, descricao="=1+1")
        self.entrar("Consulta")
        r = self.client.get(reverse("exportar", args=["inventario"]), {"q": "=1+1"})
        self.assertIn("'=1+1", r.content.decode("utf-8-sig"))

    def importar(self, conteudo, **k):
        arq = Path(PASTA) / "t.csv"
        arq.parent.mkdir(exist_ok=True)
        arq.write_text(conteudo, encoding="utf-8")
        call_command("importar_csv", "estacao", str(arq), stdout=io.StringIO(), **k)

    def test_importar_csv(self):
        Equipe.objects.create(nome="SP-9")
        n = Estacao.objects.count()
        bom = "nome;servico;equipe;latitude;longitude;sfn;contrato_validade\nTeste;RTVD;SP-9;-21,5;-49,25;Sim;31/12/2030\n"
        self.importar(bom, simular=True)
        self.assertEqual(Estacao.objects.count(), n)
        self.importar(bom)
        e = Estacao.objects.get(nome="Teste")
        self.assertEqual((float(e.latitude), e.sfn, e.equipe.nome, e.status, e.uf, e.contrato_validade),
                         (-21.5, True, "SP-9", "ATIVA", "SP", date(2030, 12, 31)))
        for ruim in (bom + "Outra;RTVD;Inexistente;;;;\n", "nome;senha\nx;y\n", bom + ";RTVD;;;;;\n"):
            with self.assertRaises(CommandError):
                self.importar(ruim)
        self.assertEqual(Estacao.objects.count(), n + 1)

    def test_demo_nao_mexe_em_banco_com_dados(self):
        n = Estacao.objects.count()
        call_command("carregar_demo", stdout=io.StringIO())
        self.assertEqual(Estacao.objects.count(), n)
