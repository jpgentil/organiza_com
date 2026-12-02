from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import FORMATO_DATA_HORA
from .models import Destino, Kit, Objeto, Retirante, Utilizacao


def data_hora(momento):
    return timezone.localtime(momento).strftime(FORMATO_DATA_HORA)


class BaseTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("maria", password="senha-forte-123", first_name="Maria")
        self.outro = User.objects.create_user("joao", password="senha-forte-123", first_name="João")
        self.admin = User.objects.create_user("chefe", password="senha-forte-123", is_staff=True)
        self.tripe = Objeto.objects.get(nome="Tripé de celular com suporte 1")
        self.matheus = Retirante.objects.get(nome="Matheus")
        self.sandro = Retirante.objects.get(nome="Sandro")
        self.esdep = Destino.objects.get(nome="ESDEP")

    def usar(self, retirante, **kwargs):
        return Utilizacao.objects.create(
            objeto=self.tripe, usuario=self.admin, solicitante="Fulano", retirado_por=retirante, motivo="x", **kwargs
        )


class InventarioTests(TestCase):
    def test_inventario(self):
        ativos = Objeto.objects.filter(ativo=True)
        self.assertEqual(ativos.count(), 66)
        self.assertEqual(ativos.filter(categoria="camera").count(), 3)
        self.assertEqual(ativos.filter(categoria="carregador").count(), 12)
        self.assertEqual(ativos.filter(categoria="tripe").count(), 8)
        self.assertEqual(ativos.filter(categoria="lapela").count(), 6)
        self.assertTrue(ativos.filter(nome="Drone DJI Air 2S").exists())
        self.assertEqual(ativos.filter(nome__startswith="Flash YN600EX", categoria="iluminacao").count(), 2)
        self.assertTrue(ativos.filter(nome="Câmera Canon 5D Mark IV 3").exists())

    def test_pecas_do_drone_e_kit_drone_completo(self):
        kit = Kit.objects.get(nome="Drone Completo")
        nomes = set(kit.objetos.values_list("nome", flat=True))
        self.assertEqual(len(nomes), 10)
        self.assertIn("Drone DJI Air 2S", nomes)
        self.assertEqual(kit.objetos.filter(categoria="bateria").count(), 3)
        self.assertIn("Cabo de conexão Lightning do drone", nomes)

    def test_inventario_antigo(self):
        self.assertFalse(Objeto.objects.filter(nome__in=["Drone", "Kit de câmera 1"]).exists())
        self.assertEqual(Objeto.objects.filter(nome__startswith="Tripé ", ativo=False).count(), 6)

    def test_retirantes_iniciais(self):
        self.assertEqual(
            set(Retirante.objects.values_list("nome", flat=True)),
            {
                "Celton", "Luciana", "Wallyson", "Matheus", "Ellainy", "Sandro", "Jeovana", "Deboráh", "Wesllyn",
                "Valdir", "Diego", "Jair", "Walber", "Outro",
            },
        )


class LoginTests(BaseTestCase):
    def entrar(self, **dados):
        return self.client.post(reverse("login"), {"username": "maria", "password": "senha-forte-123", **dados})

    def test_manter_conectado_mantem_sessao_por_30_dias(self):
        self.assertRedirects(self.entrar(manter_conectado="on"), reverse("quadro"))
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.session.get_expiry_age(), 60 * 60 * 24 * 30)
        self.assertEqual(self.client.cookies["sessionid"]["max-age"], 60 * 60 * 24 * 30)

    def test_sem_manter_conectado_expira_ao_fechar_navegador(self):
        self.assertRedirects(self.entrar(), reverse("quadro"))
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.cookies["sessionid"]["max-age"], "")


class QuadroTests(BaseTestCase):
    def test_quadro_publico_sem_botoes(self):
        resp = self.client.get(reverse("quadro"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["disponiveis"]), 66)
        self.assertNotContains(resp, "Pegar</a>")

    def test_quadro_tem_pesquisa(self):
        resp = self.client.get(reverse("quadro"))
        self.assertContains(resp, 'id="pesquisa"')
        self.assertContains(resp, 'data-busca="Flash YN600EX 1 Iluminação"')

    def test_quadro_mostra_quem_esta_com_objeto(self):
        Utilizacao.objects.create(
            objeto=self.tripe, usuario=self.admin, solicitante="Maria Souza", retirado_por=self.matheus,
            motivo="Evento no auditório",
        )
        resp = self.client.get(reverse("quadro"))
        self.assertEqual([o.nome for o in resp.context["indisponiveis"]], ["Tripé de celular com suporte 1"])
        self.assertContains(resp, "Matheus")
        self.assertContains(resp, "Maria Souza")
        self.assertContains(resp, "Evento no auditório")

    def test_utilizador_comum_nao_ve_botoes(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("quadro"))
        self.assertNotContains(resp, "Pegar</a>")
        self.usar(self.matheus)
        self.assertNotContains(self.client.get(reverse("quadro")), "Devolver</a>")

    def test_registro_antigo_usa_usuario_como_quem_pegou(self):
        uso = Utilizacao.objects.create(objeto=self.tripe, usuario=self.user, solicitante="Maria", motivo="x")
        self.assertEqual(uso.quem_pegou, "Maria")


class PegarDevolverTests(BaseTestCase):
    def test_pegar_exige_login(self):
        resp = self.client.get(reverse("pegar", args=[self.tripe.pk]))
        self.assertRedirects(resp, f"{reverse('login')}?next={reverse('pegar', args=[self.tripe.pk])}")

    def test_utilizador_comum_nao_registra(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {"destino": self.esdep.pk, "retirado_por": self.matheus.pk, "retirado_em": data_hora(timezone.now()), "motivo": "y", "estado_retirada": "bom"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(self.tripe.disponivel)

        self.usar(self.matheus)
        self.client.post(reverse("devolver", args=[self.tripe.pk]), {"devolvido_em": data_hora(timezone.now()), "estado_devolucao": "bom"})
        self.assertFalse(self.tripe.disponivel)

    def test_admin_registra_entrega_e_devolucao(self):
        self.client.force_login(self.admin)
        retirada = timezone.now() - timedelta(hours=3)
        self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {"destino": self.esdep.pk, "retirado_por": self.matheus.pk, "retirado_em": data_hora(retirada), "motivo": "Gravação", "estado_retirada": "bom"},
        )
        uso = self.tripe.uso_atual
        self.assertEqual(
            (uso.solicitante, uso.retirado_por, uso.motivo, uso.usuario),
            ("chefe", self.matheus, "Gravação", self.admin),
        )
        self.assertEqual(data_hora(uso.retirado_em), data_hora(retirada))

        self.assertEqual(self.client.get(reverse("devolver", args=[self.tripe.pk])).status_code, 200)
        devolucao = timezone.now() - timedelta(hours=1)
        self.client.post(reverse("devolver", args=[self.tripe.pk]), {"devolvido_em": data_hora(devolucao), "estado_devolucao": "bom"})
        self.assertTrue(self.tripe.disponivel)
        uso.refresh_from_db()
        self.assertEqual(data_hora(uso.devolvido_em), data_hora(devolucao))
        self.assertEqual(uso.devolucao_registrada_por, self.admin)

    def test_solicitante_e_o_admin_logado(self):
        self.admin.first_name, self.admin.last_name = "Ana", "Lima"
        self.admin.save()
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse("pegar", args=[self.tripe.pk])), 'name="solicitante"')
        self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {"solicitante": "Outra Pessoa", "destino": self.esdep.pk, "retirado_por": self.matheus.pk, "retirado_em": data_hora(timezone.now()), "motivo": "y", "estado_retirada": "bom"},
        )
        self.assertEqual(self.tripe.uso_atual.solicitante, "Ana Lima")

    def test_entrega_exige_quem_pegou(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {"retirado_em": data_hora(timezone.now()), "motivo": "y", "estado_retirada": "bom"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(self.tripe.disponivel)

    def test_retirante_inativo_nao_aparece(self):
        self.matheus.ativo = False
        self.matheus.save()
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("pegar", args=[self.tripe.pk]))
        self.assertNotIn(self.matheus, resp.context["form"].fields["retirado_por"].queryset)

    def test_entrega_no_futuro_rejeitada(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {
                "retirado_por": self.matheus.pk,
                "retirado_em": data_hora(timezone.now() + timedelta(hours=2)),
                "motivo": "y",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(self.tripe.disponivel)

    def test_devolucao_antes_da_retirada_rejeitada(self):
        self.usar(self.matheus, retirado_em=timezone.now() - timedelta(hours=1))
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("devolver", args=[self.tripe.pk]),
            {"devolvido_em": data_hora(timezone.now() - timedelta(hours=2)), "estado_devolucao": "bom"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(self.tripe.disponivel)

    def test_nao_entrega_objeto_em_uso(self):
        self.usar(self.sandro)
        self.client.force_login(self.admin)
        self.client.post(
            reverse("pegar", args=[self.tripe.pk]),
            {"destino": self.esdep.pk, "retirado_por": self.matheus.pk, "retirado_em": data_hora(timezone.now()), "motivo": "y", "estado_retirada": "bom"},
        )
        self.assertEqual(Utilizacao.objects.filter(devolvido_em__isnull=True).count(), 1)
        self.assertEqual(self.tripe.uso_atual.retirado_por, self.sandro)

    def test_constraint_impede_dois_usos_abertos(self):
        from django.db import IntegrityError

        self.usar(self.sandro)
        with self.assertRaises(IntegrityError):
            self.usar(self.matheus)

    def test_historico_filtra_por_quem_pegou(self):
        self.usar(self.sandro, devolvido_em=timezone.now())
        self.usar(self.matheus)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("historico"), {"retirante": self.matheus.pk})
        self.assertEqual([u.retirado_por for u in resp.context["pagina"]], [self.matheus])


class DestinoTests(BaseTestCase):
    def dados(self, **extra):
        return {
            "destino": self.esdep.pk, "retirado_por": self.matheus.pk, "retirado_em": data_hora(timezone.now()),
            "estado_retirada": "bom", **extra,
        }

    def test_destinos_iniciais(self):
        self.assertEqual(Destino.objects.filter(tipo="predio").count(), 6)
        self.assertEqual(Destino.objects.filter(tipo="evento").count(), 6)
        self.assertTrue(Destino.objects.filter(nome="Corrida da Defensoria", tipo="evento").exists())

    def test_pegar_exige_destino_e_motivo_e_opcional(self):
        self.client.force_login(self.admin)
        url = reverse("pegar", args=[self.tripe.pk])
        resposta = self.client.get(url)
        self.assertContains(resposta, '<optgroup label="Prédios">')
        self.assertContains(resposta, '<optgroup label="Eventos">')

        resposta = self.client.post(url, self.dados(destino=""))
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(self.tripe.disponivel)

        self.client.post(url, self.dados())
        uso = self.tripe.uso_atual
        self.assertEqual((uso.destino, uso.motivo), (self.esdep, ""))
        self.assertContains(self.client.get(reverse("quadro")), "ESDEP")

    def test_outro_exige_motivo_e_fica_no_fim(self):
        outro = Destino.objects.get(nome="Outro", tipo="outro")
        self.client.force_login(self.admin)
        url = reverse("pegar", args=[self.tripe.pk])
        html = self.client.get(url).content.decode()
        self.assertGreater(html.index(f'value="{outro.pk}"'), html.index("</optgroup>", html.index('label="Eventos"')))

        resposta = self.client.post(url, self.dados(destino=outro.pk, motivo="  "))
        self.assertContains(resposta, "Descreva no motivo qual é o local/evento.")
        self.assertTrue(self.tripe.disponivel)

        self.client.post(url, self.dados(destino=outro.pk, motivo="Fórum de Caracaraí"))
        self.assertEqual(self.tripe.uso_atual.motivo, "Fórum de Caracaraí")

    def test_destino_inativo_nao_aparece(self):
        self.esdep.ativo = False
        self.esdep.save()
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse("pegar", args=[self.tripe.pk])), ">ESDEP<")

    def test_historico_filtra_por_destino(self):
        corrida = Destino.objects.get(nome="Corrida da Defensoria")
        self.usar(self.matheus, destino=corrida, devolvido_em=timezone.now())
        self.usar(self.sandro, destino=self.esdep)
        self.client.force_login(self.user)
        resposta = self.client.get(reverse("historico"), {"destino": corrida.pk})
        self.assertEqual([u.retirado_por for u in resposta.context["pagina"]], [self.matheus])


class EntregaBase(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.camera = Objeto.objects.get(nome="Câmera Canon 5D Mark IV 3")
        self.drone = Objeto.objects.get(nome="Drone DJI Air 2S")
        self.kit = Kit.objects.create(nome="Kit Casamento")
        self.kit.objetos.set([self.tripe, self.camera, self.drone])

    def dados(self, objetos, **extra):
        return {
            "objetos": [o.pk for o in objetos], "destino": self.esdep.pk, "retirado_por": self.matheus.pk,
            "retirado_em": data_hora(timezone.now()), **{f"estado_{o.pk}": "bom" for o in objetos}, **extra,
        }



class EntregaVariosTests(EntregaBase):
    def test_utilizador_comum_sem_acesso(self):
        self.client.force_login(self.user)
        for url in [reverse("entregar"), reverse("kits"), reverse("kit_criar"), reverse("kit_editar", args=[self.kit.pk])]:
            self.assertEqual(self.client.get(url).status_code, 302, url)

    def test_entrega_varios_itens(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse("entregar"), {"objetos": [self.tripe.pk, self.camera.pk]})
        self.assertEqual(set(resposta.context["form"].initial["objetos"]), {self.tripe.pk, self.camera.pk})

        self.client.post(reverse("entregar"), self.dados([self.tripe, self.camera]))
        usos = Utilizacao.objects.filter(devolvido_em__isnull=True)
        self.assertEqual({u.objeto for u in usos}, {self.tripe, self.camera})
        self.assertTrue(all(u.destino == self.esdep and u.kit is None for u in usos))

    def test_entrega_exige_ao_menos_um_item(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse("entregar"), self.dados([]))
        self.assertContains(resposta, "Selecione pelo menos um item.")

    def test_item_em_uso_invalida_toda_entrega(self):
        self.usar(self.sandro)
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse("entregar"), self.dados([self.tripe, self.camera]))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Utilizacao.objects.filter(objeto=self.camera).exists())

    def test_kit_marca_so_os_disponiveis(self):
        self.usar(self.sandro)
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse("entregar"), {"kit": self.kit.pk})
        self.assertEqual(set(resposta.context["form"].initial["objetos"]), {self.camera.pk, self.drone.pk})
        self.assertEqual(resposta.context["indisponiveis"], [self.tripe])
        self.assertContains(resposta, "com Sandro")

        self.client.post(reverse("entregar"), self.dados([self.camera], kit=self.kit.pk))
        uso = self.camera.uso_atual
        self.assertEqual(uso.kit, self.kit)
        self.assertTrue(self.drone.disponivel)

    def test_cria_e_edita_kit(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("kits")), "3 de 3 disponíveis")
        self.client.post(reverse("kit_criar"), {"nome": "Kit Corrida", "objetos": [self.drone.pk], "ativo": "on"})
        novo = Kit.objects.get(nome="Kit Corrida")
        self.assertEqual(list(novo.objetos.all()), [self.drone])

        self.client.post(reverse("kit_editar", args=[novo.pk]), {"nome": "Kit Corrida", "objetos": [self.drone.pk, self.camera.pk]})
        novo.refresh_from_db()
        self.assertFalse(novo.ativo)
        self.assertEqual(novo.objetos.count(), 2)

    def test_quadro_tem_selecao_para_admin(self):
        self.assertNotContains(self.client.get(reverse("quadro")), 'id="entrega-varios"')
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse("quadro"))
        self.assertContains(resposta, 'value="%d" form="entrega-varios"' % self.drone.pk)
        self.assertContains(resposta, 'href="/kits/"')


class EstadoEOutroTests(EntregaBase):
    def test_entrega_grava_estado_de_cada_item(self):
        self.client.force_login(self.admin)
        extra = {f"estado_{self.camera.pk}": "avarias", f"obs_{self.camera.pk}": "Tela riscada"}
        self.client.post(reverse("entregar"), self.dados([self.tripe, self.camera], **extra))
        self.assertEqual(self.tripe.uso_atual.estado_retirada, "bom")
        uso = self.camera.uso_atual
        self.assertEqual((uso.estado_retirada, uso.obs_retirada), ("avarias", "Tela riscada"))
        self.assertContains(self.client.get(reverse("historico")), "Tela riscada")

    def test_estado_so_aparece_nos_itens_marcados(self):
        self.client.force_login(self.admin)
        html = self.client.get(reverse("entregar"), {"kit": self.kit.pk}).content.decode()

        def bloco(objeto):
            inicio = html.index(f'value="{objeto.pk}"', html.index('class="item'))
            return html[inicio:html.index('class="item-estado"', inicio) + 40]

        marcado = Objeto.objects.get(nome="Câmera Canon 5D Mark IV 3")
        nao_marcado = Objeto.objects.exclude(kits=self.kit).filter(ativo=True).first()
        self.assertNotIn("hidden", bloco(marcado))
        self.assertIn("hidden", bloco(nao_marcado))
        self.assertIn(f'name="estado_{marcado.pk}" value="bom" checked', html)

    def test_item_marcado_exige_estado_e_obs_se_nao_for_bom(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse("entregar"), self.dados([self.tripe], **{f"estado_{self.tripe.pk}": ""}))
        self.assertContains(resposta, "Informe o estado do item.")
        resposta = self.client.post(reverse("entregar"), self.dados([self.tripe], **{f"estado_{self.tripe.pk}": "defeito"}))
        self.assertContains(resposta, "Descreva o problema do item.")
        self.assertTrue(self.tripe.disponivel)

    def test_devolucao_grava_estado(self):
        self.usar(self.matheus, estado_retirada="bom")
        self.client.force_login(self.admin)
        url = reverse("devolver", args=[self.tripe.pk])
        self.assertEqual(self.client.get(url).context["form"].initial["estado_devolucao"], "bom")
        resposta = self.client.post(url, {"devolvido_em": data_hora(timezone.now()), "estado_devolucao": "incompleto"})
        self.assertContains(resposta, "Descreva o problema do item.")
        self.client.post(
            url, {"devolvido_em": data_hora(timezone.now()), "estado_devolucao": "incompleto", "obs_devolucao": "Sem tampa"}
        )
        uso = Utilizacao.objects.get(objeto=self.tripe)
        self.assertEqual((uso.estado_devolucao, uso.obs_devolucao), ("incompleto", "Sem tampa"))

    def test_quem_pegou_outro_exige_nome_e_fica_no_fim(self):
        outro = Retirante.objects.get(nome="Outro")
        self.client.force_login(self.admin)
        html = self.client.get(reverse("entregar")).content.decode()
        self.assertGreater(html.index(f'value="{outro.pk}">Outro'), html.index(f'value="{self.sandro.pk}"'))

        resposta = self.client.post(reverse("entregar"), self.dados([self.tripe], retirado_por=outro.pk))
        self.assertContains(resposta, "Informe o nome de quem pegou.")

        self.client.post(reverse("entregar"), self.dados([self.tripe], retirado_por=outro.pk, retirado_por_nome="Carlos"))
        self.assertEqual(self.tripe.uso_atual.quem_pegou, "Carlos")

    def test_nome_ignorado_se_nao_for_outro(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("entregar"), self.dados([self.tripe], retirado_por_nome="Carlos"))
        self.assertEqual(self.tripe.uso_atual.quem_pegou, "Matheus")


class GestaoUsuariosTests(BaseTestCase):
    def test_utilizador_comum_sem_acesso(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("usuarios")).status_code, 302)
        self.assertEqual(self.client.get(reverse("usuario_criar")).status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_admin_cadastra_admin_e_utilizador(self):
        self.client.force_login(self.admin)
        for login, is_staff in [("ana", True), ("pedro", False)]:
            dados = {
                "first_name": login.title(),
                "last_name": "Silva",
                "username": login,
                "email": "",
                "password1": "Cc0m-senha-segura",
                "password2": "Cc0m-senha-segura",
            }
            if is_staff:
                dados["is_staff"] = "on"
            resp = self.client.post(reverse("usuario_criar"), dados)
            self.assertRedirects(resp, reverse("usuarios"))
            self.assertEqual(User.objects.get(username=login).is_staff, is_staff)

    def test_admin_nao_remove_proprio_acesso(self):
        self.admin.first_name = "Chefe"
        self.admin.save()
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("usuario_editar", args=[self.admin.pk]),
            {"first_name": "Chefe", "username": "chefe", "is_active": "on"},
        )
        self.assertEqual(resp.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_staff)
