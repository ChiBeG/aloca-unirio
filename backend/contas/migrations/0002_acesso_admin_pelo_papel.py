"""Alinha os dados existentes à regra "o papel decide o acesso ao admin".

- Superusuário sem papel (criado antes pelo createsuperuser) vira Administrador Superior.
- is_staff/is_superuser passam a refletir o papel Administrador Superior.
"""

from django.db import migrations

ADMIN_SUPERIOR = "ADMIN_SUPERIOR"


def alinhar(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Perfil = apps.get_model("contas", "Perfil")

    for usuario in User.objects.all():
        perfil, _ = Perfil.objects.get_or_create(usuario=usuario)
        if usuario.is_superuser and not perfil.papel:
            perfil.papel = ADMIN_SUPERIOR
            perfil.save(update_fields=["papel"])
        admin = perfil.papel == ADMIN_SUPERIOR
        if usuario.is_staff != admin or usuario.is_superuser != admin:
            usuario.is_staff = usuario.is_superuser = admin
            usuario.save(update_fields=["is_staff", "is_superuser"])


class Migration(migrations.Migration):
    dependencies = [
        ("contas", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(alinhar, migrations.RunPython.noop)]
