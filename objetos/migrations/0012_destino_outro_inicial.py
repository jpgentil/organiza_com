from django.db import migrations


def criar(apps, schema_editor):
    Destino = apps.get_model("objetos", "Destino")
    Destino.objects.get_or_create(nome="Outro", defaults={"tipo": "outro"})


def remover(apps, schema_editor):
    # Só remove se nunca foi usado em uma entrega.
    Destino = apps.get_model("objetos", "Destino")
    Destino.objects.filter(nome="Outro", utilizacoes__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("objetos", "0011_destino_outro")]

    operations = [migrations.RunPython(criar, remover)]
