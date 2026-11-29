from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from .models import Papel, Perfil

admin.site.site_header = "Aloca UNIRIO — Administração"
admin.site.site_title = "Aloca UNIRIO"
admin.site.index_title = "Administração"


class UsuarioForm(forms.ModelForm):
    """Só o que o Administrador Superior precisa decidir: o papel e se a conta está ativa."""

    papel = forms.ChoiceField(
        choices=[("", "Sem papel (sem acesso ao sistema)")] + list(Papel.choices),
        required=False,
        help_text="Administrador Superior também dá acesso a esta tela de administração.",
    )

    class Meta:
        model = get_user_model()
        fields = ("is_active",)
        labels = {"is_active": "Conta ativa"}
        help_texts = {"is_active": "Desmarque para bloquear o acesso sem apagar a conta."}

    # Preenchido pelo UsuarioAdmin.get_form com o usuário logado.
    usuario_logado = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        perfil = getattr(self.instance, "perfil", None)
        self.fields["papel"].initial = perfil.papel if perfil else ""

    def clean(self):
        dados = super().clean()
        if self.usuario_logado and self.instance.pk == self.usuario_logado.pk:
            if dados.get("papel") != Papel.ADMIN_SUPERIOR or not dados.get("is_active"):
                raise forms.ValidationError(
                    "Você não pode remover o seu próprio acesso de Administrador Superior. "
                    "Peça a outro administrador."
                )
        return dados


class UsuarioAdmin(admin.ModelAdmin):
    form = UsuarioForm
    list_display = ("email", "nome", "papel", "is_active", "last_login")
    list_display_links = ("email", "nome")
    list_filter = ("perfil__papel", "is_active")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)
    list_select_related = ("perfil",)
    readonly_fields = ("email", "nome", "last_login")
    fieldsets = (
        ("Conta Google", {"fields": ("nome", "email", "last_login")}),
        ("Acesso", {"fields": ("papel", "is_active")}),
    )

    @admin.display(description="nome", ordering="first_name")
    def nome(self, obj) -> str:
        return obj.get_full_name() or obj.get_username()

    @admin.display(description="papel", ordering="perfil__papel")
    def papel(self, obj) -> str:
        perfil = getattr(obj, "perfil", None)
        return perfil.get_papel_display() if perfil and perfil.papel else "—"

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form.usuario_logado = request.user
        return form

    def save_model(self, request, obj, form, change) -> None:
        super().save_model(request, obj, form, change)
        perfil, _ = Perfil.objects.get_or_create(usuario=obj)
        perfil.papel = form.cleaned_data["papel"]
        perfil.save()

    def has_add_permission(self, request) -> bool:
        return False  # contas nascem no primeiro login com Google

    def has_delete_permission(self, request, obj=None) -> bool:
        if obj is not None and obj.pk == request.user.pk:
            return False
        # Também bloqueia "excluir selecionados" quando a seleção inclui o próprio usuário.
        return super().has_delete_permission(request, obj)


User = get_user_model()
admin.site.unregister(User)
admin.site.register(User, UsuarioAdmin)
# Grupos e permissões granulares não são usados: o acesso é decidido pelo papel.
admin.site.unregister(Group)
