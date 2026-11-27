from django.db import migrations

PREDIOS = ["Superior", "Cível e Criminal", "Administrativo", "ESDEP", "Itinerante", "Câmara de Conciliação"]
EVENTOS = [
    "Meu pai tem nome",
    "Ação solidária",
    "Casamento Coletivo",
    "Corrida da Defensoria",
    "Multirão da Inclusão",
    "Transformando Identidades",
]


def criar(apps, schema_editor):
    Destino = apps.get_model("objetos", "Destino")
    for tipo, nomes in (("predio", PREDIOS), ("evento", EVENTOS)):
        for nome in nomes:
            Destino.objects.get_or_create(nome=nome, defaults={"tipo": tipo})


def remover(apps, schema_editor):
    # Só remove os que nunca foram usados em uma entrega.
    Destino = apps.get_model("objetos", "Destino")
    Destino.objects.filter(nome__in=PREDIOS + EVENTOS, utilizacoes__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("objetos", "0009_destinos_kits")]

    operations = [migrations.RunPython(criar, remover)]
