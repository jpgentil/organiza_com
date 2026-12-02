from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import DevolverForm, EntregaForm, KitForm, LoginForm, PegarForm, UsuarioCriarForm, UsuarioEditarForm
from .models import Destino, Estado, Kit, Objeto, Retirante, Utilizacao

admin_required = user_passes_test(lambda u: u.is_active and u.is_staff)


def nome_usuario(user):
    return user.get_full_name() or user.username


class Entrar(LoginView):
    authentication_form = LoginForm

    def form_valid(self, form):
        resposta = super().form_valid(form)
        # None usa SESSION_COOKIE_AGE; 0 encerra a sessão ao fechar o navegador.
        self.request.session.set_expiry(None if form.cleaned_data["manter_conectado"] else 0)
        return resposta


def objetos_com_uso(queryset=None):
    """Objetos ativos com as utilizações pré-carregadas (usadas por uso_atual/ultimo_uso)."""
    if queryset is None:
        queryset = Objeto.objects.all()
    return queryset.filter(ativo=True).prefetch_related(
        Prefetch(
            "utilizacoes",
            queryset=Utilizacao.objects.select_related("usuario", "retirado_por", "destino").order_by("-retirado_em"),
            to_attr="utilizacoes_ordenadas",
        )
    )


def quadro(request):
    objetos = objetos_com_uso()
    disponiveis, indisponiveis = [], []
    for objeto in objetos:
        (disponiveis if objeto.disponivel else indisponiveis).append(objeto)
    return render(
        request,
        "objetos/quadro.html",
        {"disponiveis": disponiveis, "indisponiveis": indisponiveis},
    )


@admin_required
def pegar(request, pk):
    objeto = get_object_or_404(Objeto, pk=pk, ativo=True)
    if not objeto.disponivel:
        messages.error(request, f"“{objeto}” já está com {objeto.uso_atual.quem_pegou}.")
        return redirect("quadro")

    form = PegarForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                uso = Utilizacao.objects.create(
                    objeto=objeto, usuario=request.user, solicitante=nome_usuario(request.user), **form.cleaned_data
                )
        except IntegrityError:
            messages.error(request, f"“{objeto}” acabou de ser entregue por outra pessoa.")
        else:
            messages.success(request, f"Entrega de “{objeto}” para {uso.quem_pegou} registrada.")
        return redirect("quadro")

    return render(request, "objetos/pegar.html", {"objeto": objeto, "form": form})


@admin_required
def entregar(request):
    objetos = list(objetos_com_uso())
    disponiveis = [o for o in objetos if o.disponivel]

    kit_id = request.POST.get("kit") or request.GET.get("kit") or ""
    kit = Kit.objects.filter(pk=kit_id, ativo=True).first() if kit_id.isdigit() else None
    if kit is not None and request.method != "POST":
        pedidos = set(kit.objetos.values_list("pk", flat=True))
    else:
        pedidos = {int(pk) for pk in request.GET.getlist("objetos") if pk.isdigit()}

    form = EntregaForm(
        request.POST or None,
        disponiveis=disponiveis,
        initial={"objetos": [o.pk for o in disponiveis if o.pk in pedidos], "kit": kit},
    )
    if request.method == "POST" and form.is_valid():
        dados = form.dados_entrega()
        itens = list(form.cleaned_data["objetos"])
        try:
            with transaction.atomic():
                for objeto in itens:
                    estado, obs = form.estado_de(objeto)
                    uso = Utilizacao.objects.create(
                        objeto=objeto,
                        usuario=request.user,
                        solicitante=nome_usuario(request.user),
                        estado_retirada=estado,
                        obs_retirada=obs,
                        **dados,
                    )
        except IntegrityError:
            messages.error(request, "Algum dos itens acabou de ser entregue por outra pessoa. Nada foi registrado.")
        else:
            quantidade = f"{len(itens)} itens" if len(itens) > 1 else f"“{itens[0]}”"
            messages.success(request, f"Entrega de {quantidade} para {uso.quem_pegou} registrada.")
        return redirect("quadro")

    indisponiveis = [o for o in objetos if o.pk in pedidos and not o.disponivel]
    return render(request, "objetos/entregar.html", {"form": form, "kit": kit, "indisponiveis": indisponiveis})


@admin_required
def devolver(request, pk):
    objeto = get_object_or_404(Objeto, pk=pk)
    uso = objeto.uso_atual
    if uso is None:
        messages.info(request, f"“{objeto}” já estava disponível.")
        return redirect("quadro")

    form = DevolverForm(
        request.POST or None, retirado_em=uso.retirado_em, initial={"estado_devolucao": uso.estado_retirada or Estado.BOM}
    )
    if request.method == "POST" and form.is_valid():
        for campo, valor in form.cleaned_data.items():
            setattr(uso, campo, valor)
        uso.devolucao_registrada_por = request.user
        uso.save(update_fields=[*form.cleaned_data, "devolucao_registrada_por"])
        messages.success(request, f"Devolução de “{objeto}” registrada.")
        return redirect("quadro")

    return render(request, "objetos/devolver.html", {"objeto": objeto, "uso": uso, "form": form})


@login_required
def historico(request):
    usos = Utilizacao.objects.select_related(
        "objeto", "usuario", "retirado_por", "destino", "kit", "devolucao_registrada_por"
    )
    objeto_id = request.GET.get("objeto") or ""
    retirante_id = request.GET.get("retirante") or ""
    destino_id = request.GET.get("destino") or ""
    if objeto_id.isdigit():
        usos = usos.filter(objeto_id=objeto_id)
    if retirante_id.isdigit():
        usos = usos.filter(retirado_por_id=retirante_id)
    if destino_id.isdigit():
        usos = usos.filter(destino_id=destino_id)

    pagina = Paginator(usos, 30).get_page(request.GET.get("pagina"))
    filtros = request.GET.copy()
    filtros.pop("pagina", None)
    return render(
        request,
        "objetos/historico.html",
        {
            "pagina": pagina,
            "objetos": Objeto.objects.all(),
            "retirantes": Retirante.objects.all(),
            "destinos": Destino.objects.all(),
            "objeto_id": objeto_id,
            "retirante_id": retirante_id,
            "destino_id": destino_id,
            "filtros": filtros.urlencode(),
        },
    )


@admin_required
def usuarios(request):
    return render(
        request,
        "objetos/gerenciar_usuarios.html",
        {"usuarios": User.objects.order_by("-is_active", "first_name", "username")},
    )


@admin_required
def usuario_criar(request):
    form = UsuarioCriarForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Usuário “{nome_usuario(user)}” cadastrado.")
        return redirect("usuarios")
    return render(request, "objetos/usuario_form.html", {"form": form, "titulo": "Cadastrar usuário"})


@admin_required
def usuario_editar(request, pk):
    alvo = get_object_or_404(User, pk=pk)
    if alvo.is_superuser and not request.user.is_superuser:
        messages.error(request, "Apenas o administrador principal pode editar este usuário.")
        return redirect("usuarios")
    form = UsuarioEditarForm(request.POST or None, instance=alvo, editor=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Usuário “{nome_usuario(user)}” atualizado.")
        return redirect("usuarios")
    return render(
        request,
        "objetos/usuario_form.html",
        {"form": form, "titulo": f"Editar “{nome_usuario(alvo)}”"},
    )


@admin_required
def kits(request):
    lista = Kit.objects.order_by("-ativo", "nome").prefetch_related(
        Prefetch("objetos", queryset=objetos_com_uso(), to_attr="itens")
    )
    for kit in lista:
        kit.disponiveis = sum(1 for objeto in kit.itens if objeto.disponivel)
    return render(request, "objetos/kits.html", {"kits": lista})


@admin_required
def kit_criar(request):
    form = KitForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        kit = form.save()
        messages.success(request, f"Kit “{kit}” cadastrado.")
        return redirect("kits")
    return render(request, "objetos/kit_form.html", {"form": form, "titulo": "Novo kit"})


@admin_required
def kit_editar(request, pk):
    kit = get_object_or_404(Kit, pk=pk)
    form = KitForm(request.POST or None, instance=kit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Kit “{kit}” atualizado.")
        return redirect("kits")
    return render(request, "objetos/kit_form.html", {"form": form, "titulo": f"Editar “{kit}”"})
