from django.db import migrations

FLASHES = ["Flash YN600EX 1", "Flash YN600EX 2"]


def criar(apps, schema_editor):
    Objeto = apps.get_model("objetos", "Objeto")
    for nome in FLASHES:
        Objeto.objects.update_or_create(nome=nome, defaults={"categoria": "iluminacao", "ativo": True})


def remover(apps, schema_editor):
    Objeto = apps.get_model("objetos", "Objeto")
    Objeto.objects.filter(nome__in=FLASHES, utilizacoes__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("objetos", "0007_apagar_utilizacoes")]

    operations = [migrations.RunPython(criar, remover)]
