from django.db import migrations


def criar(apps, schema_editor):
    Retirante = apps.get_model("objetos", "Retirante")
    Retirante.objects.get_or_create(nome="Outro")


def remover(apps, schema_editor):
    # Só remove se nunca foi usado em uma entrega.
    Retirante = apps.get_model("objetos", "Retirante")
    Retirante.objects.filter(nome="Outro", utilizacoes__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("objetos", "0013_estado_e_quem_pegou_outro")]

    operations = [migrations.RunPython(criar, remover)]
