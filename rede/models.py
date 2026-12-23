from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

MB = 1024 * 1024


def limite(arquivo, mb):
    if arquivo.size > mb * MB:
        raise ValidationError(f"Arquivo maior que o limite de {mb} MB.")


def ate_10mb(arquivo):
    limite(arquivo, 10)


def ate_20mb(arquivo):
    limite(arquivo, 20)


def somar_anos(dia, anos):
    try:
        return dia.replace(year=dia.year + anos)
    except ValueError:  # 29 de fevereiro
        return dia.replace(year=dia.year + anos, day=28)


def texto(rotulo, tamanho=150, **k):
    return models.CharField(rotulo, max_length=tamanho, blank=True, **k)


def numero(rotulo, casas=2, **k):
    return models.DecimalField(rotulo, max_digits=12, decimal_places=casas, null=True, blank=True, **k)


def c_latitude(rotulo="Latitude"):
    return models.DecimalField(rotulo, max_digits=10, decimal_places=7, null=True, blank=True,
                               validators=[MinValueValidator(-90), MaxValueValidator(90)],
                               help_text="Graus decimais. Ex.: -21,7104722")


def c_longitude(rotulo="Longitude"):
    return models.DecimalField(rotulo, max_digits=10, decimal_places=7, null=True, blank=True,
                               validators=[MinValueValidator(-180), MaxValueValidator(180)],
                               help_text="Graus decimais. Ex.: -51,0557500")


def pdf(rotulo, pasta):
    return models.FileField(rotulo, upload_to=pasta, blank=True, help_text="PDF, até 20 MB.",
                            validators=[FileExtensionValidator(["pdf"]), ate_20mb])


def imagem(rotulo, pasta, **k):
    return models.ImageField(rotulo, upload_to=pasta, help_text="JPG, PNG ou WebP, até 10 MB.",
                             validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), ate_10mb], **k)


class Servico(models.TextChoices):
    RTVD = "RTVD", "RTVD"
    GTVD = "GTVD", "GTVD"
    ECRD = "ECRD", "ECRD"
    OM = "OM", "OM"
    FM = "FM", "FM"


class Equipe(models.Model):
    nome = models.CharField("Nome", max_length=40, unique=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "equipe"

    def __str__(self):
        return self.nome


class Cidade(models.Model):
    class Cobertura(models.TextChoices):
        PROPRIA = "PROPRIA", "TX próprio"
        OUTRA = "OUTRA", "Atendida por outra estação"
        SEM = "SEM", "Sem cobertura"
        CONFIRMAR = "CONFIRMAR", "Cobertura a confirmar"

    nome = models.CharField("Cidade", max_length=120)
    uf = models.CharField("UF", max_length=2, default="SP")
    codigo_ibge = models.CharField("Código IBGE", max_length=7, unique=True, null=True, blank=True)
    populacao = models.PositiveIntegerField("População", null=True, blank=True)
    cobertura = models.CharField("Cobertura", max_length=10, choices=Cobertura.choices, default=Cobertura.CONFIRMAR)
    atendida_por = models.ForeignKey("Estacao", models.SET_NULL, null=True, blank=True,
                                     related_name="cidades_atendidas", verbose_name="Atendida pela estação")

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint(fields=["nome", "uf"], name="cidade_unica")]

    def __str__(self):
        return f"{self.nome} / {self.uf}"

    def clean(self):
        if self.cobertura == self.Cobertura.OUTRA and not self.atendida_por:
            raise ValidationError({"atendida_por": "Informe qual estação atende esta cidade."})
        if self.cobertura != self.Cobertura.OUTRA:
            self.atendida_por = None


class Estacao(models.Model):
    class Status(models.TextChoices):
        ATIVA = "ATIVA", "Ativa"
        INATIVA = "INATIVA", "Inativa"

    class Situacao(models.TextChoices):
        OPERANDO = "OPERANDO", "Operando e licenciada"
        SEM_OPERACAO = "SEM_OPERACAO", "Licenciada sem operação"
        SEM_LICENCA = "SEM_LICENCA", "Operando sem licença"
        IMPLANTACAO = "IMPLANTACAO", "Em implantação"
        CANCELADA = "CANCELADA", "Cancelada"

    # Identificação e localização
    nome = models.CharField("Cidade / estação", max_length=150)
    uf = models.CharField("UF", max_length=2, default="SP")
    municipio = models.ForeignKey(Cidade, models.SET_NULL, null=True, blank=True, related_name="estacoes",
                                  verbose_name="Município")
    servico = models.CharField("Serviço", max_length=4, choices=Servico.choices, default=Servico.RTVD)
    status = models.CharField("Status da estação", max_length=8, choices=Status.choices, default=Status.ATIVA)
    endereco = texto("Endereço", 255)
    cep = texto("CEP", 9)
    latitude = c_latitude()
    longitude = c_longitude()
    raio_km = numero("Raio estimado de cobertura (km)", 1, validators=[MinValueValidator(0)],
                     help_text="Usado no mapa quando não há imagem da mancha.")
    mancha = imagem("Imagem da mancha de cobertura", "manchas", blank=True)
    mancha_norte = c_latitude("Mancha: limite norte")
    mancha_sul = c_latitude("Mancha: limite sul")
    mancha_leste = c_longitude("Mancha: limite leste")
    mancha_oeste = c_longitude("Mancha: limite oeste")
    # Operação e responsáveis
    situacao = models.CharField("Situação", max_length=12, choices=Situacao.choices, default=Situacao.OPERANDO)
    outorga = texto("Outorga da estação", 60)
    equipe = models.ForeignKey(Equipe, models.PROTECT, null=True, blank=True, verbose_name="Equipe responsável")
    responsavel = texto("Responsável pela operação")
    canal_fisico = models.PositiveSmallIntegerField("Canal físico", null=True, blank=True)
    canal_virtual = texto("Canal virtual", 10)
    potencia_projeto = numero("Potência de projeto/licença (W)")
    potencia_operacao = numero("Potência de operação (W)")
    sfn = models.BooleanField("Opera em SFN?", null=True, blank=True)
    id_sfn = texto("ID SFN", 20)
    sfn_com = texto("SFN com", 255)
    # Transmissão e recepção
    tx_fabricante = texto("Fabricante do transmissor")
    tx_modelo = texto("Modelo do transmissor")
    tx_homologacao = texto("Homologação do transmissor", 40)
    antena_tx_fabricante = texto("Fabricante da antena de transmissão")
    antena_tx_modelo = texto("Modelo da antena de transmissão")
    azimute = numero("Azimute (graus)", 1, validators=[MinValueValidator(0), MaxValueValidator(360)])
    linha_fabricante = texto("Fabricante da linha de transmissão")
    linha_comprimento = numero("Comprimento da linha (m)", 1)
    rx_fabricante = texto("Fabricante do receptor/excitador")
    rx_modelo = texto("Modelo do receptor/excitador")
    antena_rx_fabricante = texto("Fabricante da antena de satélite")
    antena_rx_diametro = numero("Diâmetro da antena de recepção (m)")
    # Infraestrutura
    torre_tipo = texto("Tipo de torre", 60)
    torre_altura = numero("Altura da torre (m)", 1)
    torre_proprietario = texto("Proprietário da torre")
    terreno_proprietario = texto("Proprietário do terreno")
    abrigo_tipo = texto("Tipo do abrigo", 60)
    abrigo_proprietario = texto("Proprietário do abrigo")
    ar_condicionado = models.BooleanField("Ar-condicionado", null=True, blank=True)
    ar_fabricante = texto("Fabricante do ar-condicionado")
    ar_modelo = texto("Modelo do ar-condicionado")
    telemetria = models.BooleanField("Possui telemetria?", null=True, blank=True)
    segurada = models.BooleanField("Estação segurada?", null=True, blank=True)
    # Contratos e despesas
    contrato_entidade = texto("Entidade do contrato")
    contrato_processo = texto("Número do processo", 60)
    contrato_validade = models.DateField("Validade do contrato", null=True, blank=True)
    resp_energia = texto("Responsável pela energia")
    resp_agua = texto("Responsável pela água")
    resp_aluguel = texto("Responsável pelo aluguel")
    resp_iptu = texto("Responsável pelo IPTU")
    # Documentos e observações
    anexo_contrato = pdf("Contrato da estação", "contratos")
    anexo_autorizacao = pdf("Autorização da prefeitura", "autorizacoes")
    comentarios = models.TextField("Comentários", blank=True)

    class Meta:
        ordering = ["nome", "uf", "pk"]
        verbose_name = "estação"
        verbose_name_plural = "estações"

    def __str__(self):
        canal = f" canal {self.canal_fisico}" if self.canal_fisico else ""
        return f"{self.nome} / {self.uf} ({self.servico}{canal})"

    def get_absolute_url(self):
        return reverse("detalhe", args=["estacoes", self.pk])

    def clean(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError("Informe latitude e longitude juntas.")
        limites = [self.mancha_norte, self.mancha_sul, self.mancha_leste, self.mancha_oeste]
        if self.mancha and None in limites:
            raise ValidationError({"mancha": "Informe os quatro limites para posicionar a mancha no mapa."})
        if None not in limites and (self.mancha_norte <= self.mancha_sul or self.mancha_leste <= self.mancha_oeste):
            raise ValidationError("Limites da mancha invertidos: norte deve ser maior que sul, e leste maior que oeste.")


class Manutencao(models.Model):
    class Tipo(models.TextChoices):
        PREVENTIVA = "PREVENTIVA", "Preventiva"
        CORRETIVA = "CORRETIVA", "Corretiva"
        EMERGENCIAL = "EMERGENCIAL", "Emergencial"
        SITE_SURVEY = "SITE_SURVEY", "Site survey"

    estacao = models.ForeignKey(Estacao, models.PROTECT, related_name="manutencoes", verbose_name="Estação")
    data = models.DateTimeField("Data da manutenção", default=timezone.now)
    tipo = models.CharField("Tipo", max_length=12, choices=Tipo.choices)
    equipe = models.ForeignKey(Equipe, models.PROTECT, verbose_name="Equipe técnica")
    criado_por = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True, editable=False,
                                   verbose_name="Criado por")
    criado_em = models.DateTimeField("Criação do relatório", auto_now_add=True)
    reclamacao = models.TextField("Reclamação", blank=True)
    servico_realizado = models.TextField("Serviço realizado")
    potencia_direta = numero("Potência direta (W)")
    potencia_refletida = numero("Potência refletida (W)")
    excitacao = numero("Excitação (dBm)")
    cn = numero("C/N (dB)")
    recepcao = numero("Recepção (dBm)")
    id_sfn = texto("ID SFN", 20)

    class Meta:
        ordering = ["-data", "-pk"]
        verbose_name = "manutenção"
        verbose_name_plural = "manutenções"

    def __str__(self):
        return f"Relatório #{self.pk}: {self.estacao.nome}"

    def get_absolute_url(self):
        return reverse("detalhe", args=["manutencoes", self.pk])


class FotoManutencao(models.Model):
    class Categoria(models.TextChoices):
        TX_FRENTE = "TX_FRENTE", "Transmissor: vista frontal"
        TX_TRAS = "TX_TRAS", "Transmissor: vista traseira"
        ANTENA_RX = "ANTENA_RX", "Antena de recepção"
        TORRE = "TORRE", "Antena de transmissão e torre"
        ABRIGO_INT = "ABRIGO_INT", "Abrigo: interior"
        ABRIGO_EXT = "ABRIGO_EXT", "Abrigo: exterior"
        GERAL = "GERAL", "Visão geral / anexo"

    manutencao = models.ForeignKey(Manutencao, models.CASCADE, related_name="fotos", verbose_name="Manutenção")
    categoria = models.CharField("Categoria", max_length=10, choices=Categoria.choices)
    imagem = imagem("Foto", "manutencoes/%Y/%m")

    class Meta:
        ordering = ["pk"]
        verbose_name = "foto da manutenção"
        verbose_name_plural = "fotos das manutenções"


class Ativo(models.Model):
    estacao = models.ForeignKey(Estacao, models.PROTECT, related_name="ativos", verbose_name="Cidade / estação")
    equipe = models.ForeignKey(Equipe, models.PROTECT, null=True, blank=True, verbose_name="Equipe responsável")
    descricao = models.CharField("Descrição do ativo", max_length=150)
    patrimonio = texto("Ativo fixo (patrimônio)", 40)
    serie = texto("Número de série", 80)
    foto = imagem("Foto", "inventario", blank=True)
    comentarios = models.TextField("Comentários", blank=True)

    class Meta:
        ordering = ["estacao__nome", "pk"]
        verbose_name = "ativo do inventário"
        verbose_name_plural = "inventário"

    def __str__(self):
        return self.descricao

    def get_absolute_url(self):
        return reverse("detalhe", args=["inventario", self.pk])


class DadoRegulatorio(models.Model):
    class StatusAnatel(models.TextChoices):
        TVC4 = "TV-C4", "TV-C4 (Canal Licenciado)"
        AMC4 = "AM-C4", "AM-C4 (Canal Licenciado)"
        FMC4 = "FM-C4", "FM-C4 (Canal Licenciado)"
        ANDAMENTO = "ANDAMENTO", "Em andamento"
        NEGADA = "NEGADA", "Solicitação negada"

    estacao = models.ForeignKey(Estacao, models.PROTECT, related_name="regulatorios", verbose_name="Estação")
    numero_anatel = texto("Número da estação Anatel", 20)
    nome_fantasia = texto("Nome fantasia")
    local_especifico = texto("Local específico")
    endereco = texto("Endereço da estação", 255)
    bairro = texto("Bairro da estação")
    latitude = c_latitude()
    longitude = c_longitude()
    titular = texto("Nome / razão social do titular", 200)
    cnpj = texto("CNPJ do titular", 18)
    geradora = texto("Geradora da programação: entidade", 200)
    geradora_cidade = texto("Geradora da programação: localidade")
    geradora_uf = texto("Geradora da programação: UF", 2)
    status_anatel = models.CharField("Situação junto à Anatel", max_length=10, choices=StatusAnatel.choices, blank=True)
    prazo = models.DateField("Prazo limite junto à Anatel/MCOM", null=True, blank=True)
    validade = models.DateField("Validade da licença / radiofrequência", null=True, blank=True)
    emissao = models.DateField("Emissão da licença", null=True, blank=True)
    fistel = texto("Número Fistel", 20)
    cidade_outorga = texto("Cidade da outorga")
    carater = texto("Caráter", 40)
    finalidade = texto("Finalidade", 40)
    servico = models.CharField("Serviço", max_length=4, choices=Servico.choices, blank=True)
    canal = models.PositiveSmallIntegerField("Canal físico", null=True, blank=True)
    frequencia = numero("Frequência (MHz)", 3)
    classe = texto("Classe", 20)
    categoria = texto("Categoria", 40)
    irradiacao = texto("Tipo de irradiação", 60)
    fase = texto("Fase", 20)
    pb_municipio = texto("Município do Plano Básico")
    pb_uf = texto("UF do Plano Básico", 2)
    tx_fabricante = texto("Transmissor principal: fabricante")
    tx_modelo = texto("Transmissor principal: modelo")
    tx_homologacao = texto("Transmissor principal: homologação", 40)
    tx_potencia_kw = numero("Potência de operação aprovada (kW)", 4)
    aux_fabricante = texto("Transmissor auxiliar: fabricante")
    aux_modelo = texto("Transmissor auxiliar: modelo")
    aux_homologacao = texto("Transmissor auxiliar: homologação", 40)
    aux_potencia_kw = numero("Transmissor auxiliar: potência máxima (kW)", 4)
    antena_fabricante = texto("Antena: fabricante")
    antena_modelo = texto("Antena: modelo")
    antena_tipo = texto("Antena: tipo")
    polarizacao = texto("Polarização", 40)
    ganho_dbd = numero("Ganho (dBd)")
    azimute = numero("Azimute (graus)", 1, validators=[MinValueValidator(0), MaxValueValidator(360)])
    tilt = numero("Tilt (graus)")
    hci = numero("HCI (m)")
    altitude = numero("Altitude (m)")
    erp_kw = numero("ERP (kW)", 4)
    linha_fabricante = texto("Linha: fabricante")
    linha_modelo = texto("Linha: modelo")
    linha_comprimento = numero("Linha: comprimento (m)", 1)
    licenca_url = models.URLField("URL de validação da licença", max_length=500, blank=True)
    conformidade_emissao = models.DateField("Emissão do Relatório de Conformidade/RNI", null=True, blank=True,
                                            help_text="Vale por cinco anos a partir da emissão.")
    anexo_licenca = pdf("Licença da estação", "licencas")
    anexo_conformidade = pdf("Relatório de Conformidade/RNI", "conformidade")
    observacao = models.TextField("Observação", blank=True)
    comentarios = models.TextField("Comentários", blank=True)

    LICENCIADOS = [StatusAnatel.TVC4, StatusAnatel.AMC4, StatusAnatel.FMC4]

    class Meta:
        ordering = ["estacao__nome", "pk"]
        verbose_name = "dado regulatório"
        verbose_name_plural = "dados regulatórios"

    def __str__(self):
        return f"Registro #{self.pk}: {self.estacao.nome}"

    def get_absolute_url(self):
        return reverse("detalhe", args=["regulatorios", self.pk])

    @property
    def conformidade_vencimento(self):
        return somar_anos(self.conformidade_emissao, 5) if self.conformidade_emissao else None

    @staticmethod
    def filtro(nome, hoje=None):
        """Condições dos cartões do painel. O vencimento do RNI é emissão + 5 anos."""
        hoje = hoje or timezone.localdate()
        d90 = hoje + timedelta(90)
        Q = models.Q
        return {
            "licenciados": Q(status_anatel__in=DadoRegulatorio.LICENCIADOS),
            "vencidas": Q(validade__lt=hoje),
            "a_vencer": Q(validade__range=(hoje, d90)),
            "sem_validade": Q(validade=None),
            "prazos": Q(prazo__lte=hoje + timedelta(30)),
            "rni_a_vencer": Q(conformidade_emissao__gte=somar_anos(hoje, -5),
                              conformidade_emissao__lte=somar_anos(d90, -5)),
            "rni_vencidos": Q(conformidade_emissao__lt=somar_anos(hoje, -5)),
            "rni_sem_data": Q(conformidade_emissao=None) & ~Q(anexo_conformidade=""),
        }[nome]


class ProcessoSEI(models.Model):
    class Orgao(models.TextChoices):
        ANATEL = "ANATEL", "Anatel"
        MCOM = "MCOM", "MCOM"

    class Origem(models.TextChoices):
        ENVIADO = "ENVIADO", "Enviado"
        RECEBIDO = "RECEBIDO", "Recebido"

    class Status(models.TextChoices):
        ANDAMENTO = "ANDAMENTO", "Em andamento"
        CONCLUIDO = "CONCLUIDO", "Concluído"

    cidade = models.ForeignKey(Cidade, models.PROTECT, related_name="processos", verbose_name="Cidade / estação")
    orgao = models.CharField("Órgão", max_length=6, choices=Orgao.choices)
    origem = models.CharField("Origem", max_length=8, choices=Origem.choices)
    status = models.CharField("Status", max_length=9, choices=Status.choices, default=Status.ANDAMENTO)
    numero = models.CharField("Número do SEI", max_length=40)
    assunto = models.TextField("Assunto")
    prazo_dias = models.PositiveSmallIntegerField("Prazo de resposta (dias)", null=True, blank=True)
    data_referencia = models.DateField("Data de envio/recebimento", null=True,
                                       help_text="Início do prazo, em dias corridos.")
    vencimento = models.DateField("Vencimento", null=True, editable=False)
    anexo = models.FileField("Anexos", upload_to="sei", blank=True, help_text="ZIP ou RAR, até 20 MB.",
                             validators=[FileExtensionValidator(["zip", "rar"]), ate_20mb])
    observacoes = models.TextField("Observações", blank=True)

    class Meta:
        ordering = ["status", "-pk"]
        verbose_name = "processo SEI"
        verbose_name_plural = "processos SEI"

    def __str__(self):
        return self.numero

    def save(self, *args, **kwargs):
        self.vencimento = None
        if self.data_referencia and self.prazo_dias is not None:
            self.vencimento = self.data_referencia + timedelta(self.prazo_dias)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("detalhe", args=["controles-sei", self.pk])

    @property
    def situacao_prazo(self):
        if self.status == self.Status.CONCLUIDO:
            return "Concluído"
        if not self.data_referencia:
            return "Sem data de referência"
        if not self.vencimento:
            return "Sem prazo"
        dias = (self.vencimento - timezone.localdate()).days
        return "Vencido" if dias < 0 else "Vence hoje" if dias == 0 else "No prazo"
