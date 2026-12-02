from django.db import migrations

DRONE = "Drone DJI Air 2S"
KIT = "Drone Completo"
PECAS = [
    ("Bateria do drone 1", "bateria"),
    ("Bateria do drone 2", "bateria"),
    ("Bateria do drone 3", "bateria"),
    ("Bolsa do drone", "acessorio"),
    ("Cabo do carregador do drone", "acessorio"),
    ("Suporte do carregador do drone", "carregador"),
    ("Carregador régua do drone", "carregador"),
    ("Cabo de conexão USB-C do drone", "acessorio"),
    ("Cabo de conexão Lightning do drone", "acessorio"),
]


def criar(apps, schema_editor):
    Objeto = apps.get_model("objetos", "Objeto")
    Kit = apps.get_model("objetos", "Kit")
    itens = [
        Objeto.objects.update_or_create(nome=nome, defaults={"categoria": categoria, "ativo": True})[0]
        for nome, categoria in PECAS
    ]
    itens += list(Objeto.objects.filter(nome=DRONE))
    kit, _ = Kit.objects.get_or_create(nome=KIT)
    kit.objetos.add(*itens)


def remover(apps, schema_editor):
    Objeto = apps.get_model("objetos", "Objeto")
    Kit = apps.get_model("objetos", "Kit")
    Kit.objects.filter(nome=KIT, utilizacoes__isnull=True).delete()
    Objeto.objects.filter(nome__in=[nome for nome, _ in PECAS], utilizacoes__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("objetos", "0014_retirante_outro")]

    operations = [migrations.RunPython(criar, remover)]
