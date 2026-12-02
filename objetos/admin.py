from django.contrib import admin

from .models import Destino, Kit, Objeto, Retirante, Utilizacao


class UtilizacaoInline(admin.TabularInline):
    model = Utilizacao
    extra = 0
    fields = [
        "solicitante", "retirado_por", "retirado_por_nome", "destino", "motivo", "retirado_em", "estado_retirada",
        "obs_retirada", "devolvido_em", "estado_devolucao", "obs_devolucao", "usuario", "devolucao_registrada_por",
    ]
    ordering = ["-retirado_em"]


@admin.register(Objeto)
class ObjetoAdmin(admin.ModelAdmin):
    list_display = ["nome", "categoria", "patrimonio", "situacao", "ativo"]
    list_filter = ["categoria", "ativo"]
    search_fields = ["nome", "patrimonio", "descricao"]
    inlines = [UtilizacaoInline]

    @admin.display(description="situação")
    def situacao(self, obj):
        uso = obj.uso_atual
        return f"Com {uso.quem_pegou}" if uso else "Disponível"


@admin.register(Retirante)
class RetiranteAdmin(admin.ModelAdmin):
    list_display = ["nome", "ativo"]
    list_editable = ["ativo"]
    search_fields = ["nome"]


@admin.register(Destino)
class DestinoAdmin(admin.ModelAdmin):
    list_display = ["nome", "tipo", "ativo"]
    list_editable = ["ativo"]
    list_filter = ["tipo", "ativo"]
    search_fields = ["nome"]


@admin.register(Kit)
class KitAdmin(admin.ModelAdmin):
    list_display = ["nome", "ativo"]
    list_editable = ["ativo"]
    search_fields = ["nome"]
    filter_horizontal = ["objetos"]


@admin.register(Utilizacao)
class UtilizacaoAdmin(admin.ModelAdmin):
    list_display = [
        "objeto", "solicitante", "retirado_por", "retirado_por_nome", "destino", "motivo", "retirado_em",
        "estado_retirada", "devolvido_em", "estado_devolucao", "usuario",
    ]
    list_filter = ["destino", "kit", "estado_retirada", "estado_devolucao", "objeto__categoria", "objeto", "retirado_por"]
    search_fields = ["objeto__nome", "solicitante", "retirado_por__nome", "retirado_por_nome", "usuario__username", "usuario__first_name", "motivo", "destino__nome"]
    date_hierarchy = "retirado_em"
    list_select_related = ["objeto", "retirado_por", "destino", "usuario"]
