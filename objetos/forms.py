from datetime import timedelta

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from .models import Destino, Estado, Kit, Objeto, Retirante

FORMATO_DATA_HORA = "%Y-%m-%dT%H:%M"


def campo_data_hora(label):
    return forms.DateTimeField(
        label=label,
        initial=lambda: timezone.localtime().replace(second=0, microsecond=0),
        input_formats=[FORMATO_DATA_HORA],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format=FORMATO_DATA_HORA),
    )


def validar_nao_futuro(momento):
    # Tolera o minuto corrente, já que o campo não tem segundos.
    if momento > timezone.now() + timedelta(minutes=1):
        raise forms.ValidationError("O horário não pode estar no futuro.")
    return momento


class LoginForm(AuthenticationForm):
    manter_conectado = forms.BooleanField(label="Manter conectado", required=False)


def opcoes_destino():
    """Opções do select de locais/eventos agrupadas em Prédios e Eventos."""
    grupos = {Destino.Tipo.PREDIO: [], Destino.Tipo.EVENTO: [], Destino.Tipo.OUTRO: []}
    for destino in Destino.objects.filter(ativo=True):
        grupos[destino.tipo].append((destino.pk, destino.nome))
    rotulos = {Destino.Tipo.PREDIO: "Prédios", Destino.Tipo.EVENTO: "Eventos"}
    opcoes = [("", "Selecione…")] + [(rotulos[t], grupos[t]) for t in rotulos if grupos[t]]
    # "Outro" fica solto no fim da lista, fora dos grupos.
    return opcoes + grupos[Destino.Tipo.OUTRO]


def opcoes_retirante():
    """Opções de Quem pegou, com “Outro” sempre no fim."""
    retirantes = list(Retirante.objects.filter(ativo=True))
    outros = [(r.pk, r.nome) for r in retirantes if r.nome == Retirante.OUTRO]
    return [("", "Selecione…")] + [(r.pk, r.nome) for r in retirantes if r.nome != Retirante.OUTRO] + outros


def campo_estado(label):
    return forms.ChoiceField(
        label=label, choices=Estado.choices, initial=Estado.BOM, widget=forms.RadioSelect(attrs={"class": "radio-estado"})
    )


def campo_obs(label="Observação sobre o estado"):
    return forms.CharField(
        label=label,
        required=False,
        max_length=500,
        help_text="Obrigatória quando o estado não for “Bom”.",
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Ex.: arranhão na lente, sem tampa"}),
    )


def validar_estado(form, campo_estado, campo_obs):
    estado = form.cleaned_data.get(campo_estado)
    if estado and estado != Estado.BOM and not form.cleaned_data.get(campo_obs):
        form.add_error(campo_obs, "Descreva o problema do item.")


class DadosEntregaForm(forms.Form):
    """Campos comuns a qualquer entrega (um item ou vários)."""

    destino = forms.ModelChoiceField(label="Local/evento", queryset=Destino.objects.filter(ativo=True))
    retirado_por = forms.ModelChoiceField(label="Quem pegou", queryset=Retirante.objects.filter(ativo=True))
    retirado_por_nome = forms.CharField(
        label="Nome de quem pegou",
        required=False,
        max_length=100,
        help_text="Obrigatório quando “Quem pegou” for “Outro”.",
    )
    retirado_em = campo_data_hora("Horário da retirada")
    motivo = forms.CharField(
        label="Motivo",
        required=False,
        help_text="Opcional, exceto quando o local/evento for “Outro”: nesse caso, descreva o local aqui.",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ex.: cobertura do evento X no auditório"}),
        max_length=500,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["destino"].choices = opcoes_destino()
        self.fields["retirado_por"].choices = opcoes_retirante()

    def clean_retirado_em(self):
        return validar_nao_futuro(self.cleaned_data["retirado_em"])

    def clean(self):
        cleaned = super().clean()
        destino = cleaned.get("destino")
        if destino and destino.tipo == Destino.Tipo.OUTRO and not cleaned.get("motivo"):
            self.add_error("motivo", "Descreva no motivo qual é o local/evento.")
        retirante = cleaned.get("retirado_por")
        if retirante and retirante.nome == Retirante.OUTRO:
            if not cleaned.get("retirado_por_nome"):
                self.add_error("retirado_por_nome", "Informe o nome de quem pegou.")
        else:
            cleaned["retirado_por_nome"] = ""
        return cleaned


class PegarForm(DadosEntregaForm):
    estado_retirada = campo_estado("Estado do item na entrega")
    obs_retirada = campo_obs()

    def clean(self):
        cleaned = super().clean()
        validar_estado(self, "estado_retirada", "obs_retirada")
        return cleaned


def opcoes_por_categoria(objetos):
    """Opções de checkbox de objetos agrupadas por categoria."""
    grupos = {}
    for objeto in objetos:
        grupos.setdefault(objeto.get_categoria_display(), []).append((objeto.pk, objeto.nome))
    return list(grupos.items())


class EntregaForm(DadosEntregaForm):
    def __init__(self, *args, disponiveis, **kwargs):
        super().__init__(*args, **kwargs)
        self.disponiveis = list(disponiveis)
        self.fields["objetos"] = forms.ModelMultipleChoiceField(
            label="Itens",
            queryset=Objeto.objects.filter(pk__in=[o.pk for o in self.disponiveis]),
            widget=forms.CheckboxSelectMultiple,
            error_messages={"required": "Selecione pelo menos um item."},
        )
        self.fields["kit"] = forms.ModelChoiceField(
            queryset=Kit.objects.filter(ativo=True), required=False, widget=forms.HiddenInput
        )
        # Estado de cada item: só é exigido para os itens marcados (ver clean).
        for objeto in self.disponiveis:
            estado = campo_estado("Estado")
            estado.required = False
            self.fields[f"estado_{objeto.pk}"] = estado
            self.fields[f"obs_{objeto.pk}"] = campo_obs("Observação")

    @property
    def itens_por_categoria(self):
        """[(categoria, [{objeto, marcado, estado, obs}])] para montar a lista de itens."""
        if self.is_bound:
            marcados = set(self.data.getlist(self.add_prefix("objetos")))
        else:
            marcados = {str(pk) for pk in self.initial.get("objetos", [])}
        grupos = {}
        for objeto in self.disponiveis:
            grupos.setdefault(objeto.get_categoria_display(), []).append(
                {
                    "objeto": objeto,
                    "marcado": str(objeto.pk) in marcados,
                    "estado": self[f"estado_{objeto.pk}"],
                    "obs": self[f"obs_{objeto.pk}"],
                }
            )
        return list(grupos.items())

    @property
    def campos_entrega(self):
        return [self[nome] for nome in ["destino", "retirado_por", "retirado_por_nome", "retirado_em"]]

    def clean(self):
        cleaned = super().clean()
        for objeto in cleaned.get("objetos") or []:
            campo = f"estado_{objeto.pk}"
            if not cleaned.get(campo):
                self.add_error(campo, "Informe o estado do item.")
            else:
                validar_estado(self, campo, f"obs_{objeto.pk}")
        return cleaned

    def estado_de(self, objeto):
        return self.cleaned_data[f"estado_{objeto.pk}"], self.cleaned_data[f"obs_{objeto.pk}"]

    def dados_entrega(self):
        nomes = ["destino", "retirado_por", "retirado_por_nome", "retirado_em", "motivo", "kit"]
        return {nome: self.cleaned_data[nome] for nome in nomes}


class KitForm(forms.ModelForm):
    class Meta:
        model = Kit
        fields = ["nome", "objetos", "ativo"]
        widgets = {"objetos": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["objetos"].queryset = Objeto.objects.filter(ativo=True)
        self.fields["objetos"].choices = opcoes_por_categoria(self.fields["objetos"].queryset)


class DevolverForm(forms.Form):
    devolvido_em = campo_data_hora("Horário da devolução")
    estado_devolucao = campo_estado("Estado do item na devolução")
    obs_devolucao = campo_obs()

    def __init__(self, *args, retirado_em, **kwargs):
        super().__init__(*args, **kwargs)
        self.retirado_em = retirado_em

    def clean_devolvido_em(self):
        devolvido_em = validar_nao_futuro(self.cleaned_data["devolvido_em"])
        if devolvido_em < self.retirado_em.replace(second=0, microsecond=0):
            raise forms.ValidationError("A devolução não pode ser anterior à retirada.")
        return devolvido_em

    def clean(self):
        cleaned = super().clean()
        validar_estado(self, "estado_devolucao", "obs_devolucao")
        return cleaned


class UsuarioCriarForm(UserCreationForm):
    is_staff = forms.BooleanField(label="É administrador", required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["first_name", "last_name", "username", "email"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome", "username": "Usuário (login)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = self.cleaned_data["is_staff"]
        if commit:
            user.save()
        return user


class UsuarioEditarForm(forms.ModelForm):
    nova_senha = forms.CharField(
        label="Nova senha",
        required=False,
        widget=forms.PasswordInput,
        help_text="Deixe em branco para manter a senha atual.",
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email", "is_staff", "is_active"]
        labels = {
            "first_name": "Nome",
            "last_name": "Sobrenome",
            "username": "Usuário (login)",
            "is_staff": "É administrador",
            "is_active": "Ativo",
        }
        help_texts = {
            "username": "",
            "is_staff": "",
            "is_active": "Desmarque para bloquear o acesso sem apagar o histórico.",
        }

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.editor = editor

    def clean(self):
        cleaned = super().clean()
        if self.editor is not None and self.instance.pk == self.editor.pk:
            if not cleaned.get("is_staff") or not cleaned.get("is_active"):
                raise forms.ValidationError(
                    "Você não pode remover seu próprio acesso de administrador ou desativar a si mesmo."
                )
        return cleaned

    def clean_nova_senha(self):
        senha = self.cleaned_data.get("nova_senha")
        if senha:
            validate_password(senha, self.instance)
        return senha

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("nova_senha"):
            user.set_password(self.cleaned_data["nova_senha"])
        if commit:
            user.save()
        return user
