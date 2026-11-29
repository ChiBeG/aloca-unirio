from django.contrib.auth import get_user_model
from django.test import TestCase

from .adapters import email_institucional_valido
from .models import Papel


class ValidacaoDominioTests(TestCase):
    def test_aceita_conta_institucional_verificada(self):
        dados = {"email": "Fulano@edu.unirio.br", "hd": "edu.unirio.br", "email_verified": True}
        self.assertTrue(email_institucional_valido(dados))

    def test_recusa_gmail(self):
        dados = {"email": "fulano@gmail.com", "email_verified": True}
        self.assertFalse(email_institucional_valido(dados))

    def test_recusa_sem_claim_hd(self):
        # Sem hd a conta não pertence ao Workspace, mesmo que o e-mail pareça institucional.
        dados = {"email": "fulano@edu.unirio.br", "email_verified": True}
        self.assertFalse(email_institucional_valido(dados))

    def test_recusa_subdominio_parecido(self):
        dados = {"email": "x@fake-edu.unirio.br", "hd": "fake-edu.unirio.br", "email_verified": True}
        self.assertFalse(email_institucional_valido(dados))

    def test_recusa_email_nao_verificado(self):
        dados = {"email": "fulano@edu.unirio.br", "hd": "edu.unirio.br", "email_verified": False}
        self.assertFalse(email_institucional_valido(dados))


class AcessoTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="fulano", email="fulano@edu.unirio.br"
        )

    def test_perfil_criado_sem_papel(self):
        self.assertEqual(self.usuario.perfil.papel, "")
        self.assertFalse(self.usuario.perfil.tem_acesso)

    def test_me_sem_login(self):
        self.assertEqual(self.client.get("/api/me/").status_code, 401)

    def test_me_sem_papel(self):
        self.client.force_login(self.usuario)
        resposta = self.client.get("/api/me/")
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(resposta.json()["temAcesso"])
        self.assertIn("csrftoken", resposta.cookies)

    def test_alocador_exige_login(self):
        self.assertEqual(self.client.get("/").status_code, 401)

    def test_alocador_exige_papel(self):
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_alocador_com_papel(self):
        self.usuario.perfil.papel = Papel.OPERADOR
        self.usuario.perfil.save()
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_usuario_inativo_sem_acesso(self):
        self.usuario.perfil.papel = Papel.OPERADOR
        self.usuario.perfil.save()
        self.usuario.is_active = False
        self.usuario.save()
        self.client.force_login(self.usuario)
        self.assertNotEqual(self.client.get("/").status_code, 200)

    def test_logout_exige_csrf(self):
        from django.test import Client

        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario)
        self.assertEqual(cliente.post("/api/logout/").status_code, 403)


class AdminPorPapelTests(TestCase):
    """O papel Administrador Superior decide o acesso ao admin; não há permissões granulares."""

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(username="chefe", email="chefe@edu.unirio.br")
        self.admin.perfil.papel = Papel.ADMIN_SUPERIOR
        self.admin.perfil.save()
        self.admin.refresh_from_db()
        self.outro = User.objects.create_user(username="outro", email="outro@edu.unirio.br")
        self.client.force_login(self.admin)

    def _url(self, usuario):
        return f"/admin/auth/user/{usuario.pk}/change/"

    def test_papel_admin_superior_da_acesso_ao_admin(self):
        self.assertTrue(self.admin.is_staff and self.admin.is_superuser)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_outros_papeis_nao_entram_no_admin(self):
        self.outro.perfil.papel = Papel.OPERADOR
        self.outro.perfil.save()
        self.outro.refresh_from_db()
        self.assertFalse(self.outro.is_staff)
        self.client.force_login(self.outro)
        self.assertEqual(self.client.get("/admin/").status_code, 302)  # vai para o login do admin

    def test_createsuperuser_nasce_administrador_superior(self):
        su = get_user_model().objects.create_superuser("inicial", "i@edu.unirio.br", "senha-forte-123")
        self.assertEqual(su.perfil.papel, Papel.ADMIN_SUPERIOR)

    def test_atribuir_papel_pelo_admin(self):
        resposta = self.client.post(
            self._url(self.outro), {"papel": Papel.DECANO, "is_active": "on"}
        )
        self.assertEqual(resposta.status_code, 302)
        self.outro.refresh_from_db()
        self.assertEqual(self.outro.perfil.papel, Papel.DECANO)
        self.assertFalse(self.outro.is_staff)

    def test_promover_e_rebaixar_administrador(self):
        self.client.post(self._url(self.outro), {"papel": Papel.ADMIN_SUPERIOR, "is_active": "on"})
        self.outro.refresh_from_db()
        self.assertTrue(self.outro.is_superuser)
        self.client.post(self._url(self.outro), {"papel": Papel.REITORIA, "is_active": "on"})
        self.outro.refresh_from_db()
        self.assertFalse(self.outro.is_staff or self.outro.is_superuser)

    def test_tela_nao_mostra_permissoes_nem_senha(self):
        html = self.client.get(self._url(self.outro)).content.decode()
        for campo in ("user_permissions", "groups", "is_staff", "is_superuser", "password"):
            self.assertNotIn(f'name="{campo}"', html)
        self.assertIn('name="papel"', html)

    def test_nao_pode_remover_o_proprio_acesso(self):
        resposta = self.client.post(self._url(self.admin), {"papel": Papel.OPERADOR, "is_active": "on"})
        self.assertEqual(resposta.status_code, 200)  # formulário volta com erro
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.perfil.papel, Papel.ADMIN_SUPERIOR)

    def test_nao_pode_se_desativar(self):
        self.client.post(self._url(self.admin), {"papel": Papel.ADMIN_SUPERIOR})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def _excluir_selecionados(self, *usuarios):
        self.client.post(
            "/admin/auth/user/",
            {"action": "delete_selected", "_selected_action": [u.pk for u in usuarios], "post": "yes"},
        )

    def test_exclusao_em_massa_com_o_proprio_usuario_e_bloqueada(self):
        self._excluir_selecionados(self.admin, self.outro)
        User = get_user_model()
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.outro.pk).exists())

    def test_exclusao_em_massa_de_outros(self):
        self._excluir_selecionados(self.outro)
        self.assertFalse(get_user_model().objects.filter(pk=self.outro.pk).exists())

    def test_sem_adicionar_usuario_e_sem_grupos(self):
        self.assertEqual(self.client.get("/admin/auth/user/add/").status_code, 403)
        self.assertEqual(self.client.get("/admin/auth/group/").status_code, 404)


from django.conf import settings as django_settings
from django.test import override_settings

_MIDDLEWARE_SEM_LOGIN = list(django_settings.MIDDLEWARE)
if "contas.middleware.LoginDesativadoMiddleware" not in _MIDDLEWARE_SEM_LOGIN:
    _MIDDLEWARE_SEM_LOGIN.insert(
        _MIDDLEWARE_SEM_LOGIN.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1,
        "contas.middleware.LoginDesativadoMiddleware",
    )


@override_settings(MIDDLEWARE=_MIDDLEWARE_SEM_LOGIN)
class LoginDesativadoTests(TestCase):
    def test_anonimo_vira_operador_de_desenvolvimento(self):
        dados = self.client.get("/api/me/").json()
        self.assertEqual(dados["email"], "dev-local@edu.unirio.br")
        self.assertEqual(dados["papel"], Papel.OPERADOR)
        self.assertTrue(dados["podeAjustar"])
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_papel_trocado_no_admin_e_respeitado(self):
        self.client.get("/api/me/")
        usuario = get_user_model().objects.get(username="dev-local")
        usuario.perfil.papel = Papel.REITORIA
        usuario.perfil.save()
        self.assertFalse(self.client.get("/api/me/").json()["podeAjustar"])

    def test_login_real_tem_prioridade(self):
        real = get_user_model().objects.create_user(username="real", email="real@edu.unirio.br")
        self.client.force_login(real)
        self.assertEqual(self.client.get("/api/me/").json()["email"], "real@edu.unirio.br")
