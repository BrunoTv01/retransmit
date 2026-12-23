import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from rede.models import Ativo, Cidade, DadoRegulatorio, Equipe, Estacao, Manutencao, ProcessoSEI, somar_anos

INICIO = ["Serra", "Vale", "Porto", "Campo", "Ribeirão", "Alto", "Lagoa", "Pedra", "Mata", "Vila"]
FIM = ["Azul", "do Ipê", "da Aurora", "Sereno", "das Garças", "do Cedro"]


class Command(BaseCommand):
    help = "Preenche um banco VAZIO com dados fictícios. Cidades, números e datas são inventados."

    @transaction.atomic
    def handle(self, *args, **opcoes):
        if Estacao.objects.exists() or Cidade.objects.exists():
            self.stdout.write("O banco já tem dados; nada foi alterado.")
            return
        r = random.Random(7)
        hoje, agora = timezone.localdate(), timezone.now()
        equipes = [Equipe.objects.get_or_create(nome=f"Equipe {x}")[0] for x in "ABCD"]
        cidades = [Cidade.objects.create(nome=f"{a} {b}", uf="SP", populacao=r.randint(3, 180) * 1000 + r.randint(0, 999))
                   for a in INICIO for b in FIM]
        r.shuffle(cidades)
        estacoes = []
        for i, c in enumerate(cidades[:36]):
            ativa = i % 9 != 4
            e = Estacao.objects.create(
                nome=c.nome, municipio=c, servico="ECRD" if i % 12 == 5 else "RTVD",
                status="ATIVA" if ativa else "INATIVA", situacao="OPERANDO" if ativa else "SEM_OPERACAO",
                endereco=f"Morro da Torre, {r.randint(1, 900)} (fictício)", equipe=equipes[i % 4],
                latitude=round(r.uniform(-22.9, -20.7), 6), longitude=round(r.uniform(-50.8, -47.4), 6),
                raio_km=r.randint(8, 28), canal_fisico=r.randint(14, 51), canal_virtual="2.1",
                potencia_projeto=r.choice([50, 100, 250]), potencia_operacao=r.choice([45, 90, 200]),
                sfn=i % 3 == 0, torre_tipo=r.choice(["Estaiada", "Autoportante"]), torre_altura=r.choice([30, 40, 60]),
                abrigo_tipo="Alvenaria", ar_condicionado=True, responsavel="Emissora Exemplo",
                tx_fabricante="Fabricante Exemplo", tx_modelo=f"TX-{r.randint(100, 999)}")
            c.cobertura = "PROPRIA" if ativa else "SEM"
            c.save()
            estacoes.append(e)
            for d in ("Receptor de satélite", "Antena RX", "Transmissor UHF", "Antena TX", "Ar-condicionado"):
                Ativo.objects.create(estacao=e, equipe=e.equipe, descricao=d, patrimonio=f"D{r.randint(10000, 99999)}",
                                     serie=f"DEMO{r.randint(100000, 999999)}")
            validade = hoje + timedelta(-40 if i == 3 else r.randint(5, 88) if i % 6 == 0 else r.randint(200, 3000))
            DadoRegulatorio.objects.create(
                estacao=e, servico=e.servico, canal=e.canal_fisico, latitude=e.latitude, longitude=e.longitude,
                status_anatel="TV-C4" if ativa else r.choice(["ANDAMENTO", "NEGADA"]),
                validade=None if i % 11 == 7 else validade, emissao=hoje - timedelta(r.randint(100, 1500)),
                prazo=hoje + timedelta(r.randint(-20, 25)) if i % 15 == 2 else None,
                conformidade_emissao=somar_anos(hoje, -5) + timedelta(r.choice([-30, 20, 60, 400, 900, 1500])),
                titular="Fundação Exemplo", nome_fantasia="Emissora Exemplo", finalidade="Educativo")
            if i % 8 != 6:
                dia = r.randint(1, 100)
                while dia < 540:
                    Manutencao.objects.create(
                        estacao=e, equipe=e.equipe, data=agora - timedelta(days=dia, hours=r.randint(0, 6)),
                        tipo=r.choices(["PREVENTIVA", "CORRETIVA", "EMERGENCIAL", "SITE_SURVEY"], [70, 22, 6, 2])[0],
                        servico_realizado="Limpeza do abrigo, medições e verificação geral. (Texto fictício)",
                        potencia_direta=round(r.uniform(40, 100), 2), potencia_refletida=round(r.uniform(0, 1), 2),
                        excitacao=round(r.uniform(-12, -8), 1), cn=round(r.uniform(12, 19), 1),
                        recepcao=round(r.uniform(-40, -20), 1))
                    dia += r.randint(30, 130)
        ativas = [e for e in estacoes if e.status == "ATIVA"]
        for i, c in enumerate(cidades[36:]):
            c.cobertura = ("OUTRA", "SEM", "OUTRA", "CONFIRMAR")[i % 4]
            c.atendida_por = r.choice(ativas) if c.cobertura == "OUTRA" else None
            c.save()
        for i in range(14):
            ProcessoSEI.objects.create(
                cidade=cidades[i], orgao=("ANATEL", "MCOM")[i % 2], origem=("ENVIADO", "RECEBIDO", "ENVIADO")[i % 3],
                status="CONCLUIDO" if i % 4 == 1 else "ANDAMENTO", numero=f"00000.{i + 1:06d}/2099-00",
                assunto="Processo fictício para demonstração.", prazo_dias=None if i == 5 else r.choice([10, 15, 30]),
                data_referencia=None if i % 7 == 6 else hoje - timedelta(r.randint(2, 35)))
        self.stdout.write(self.style.SUCCESS(f"{len(estacoes)} estações fictícias e seus registros foram criados."))
