import re
import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import Livro, Perfil, Resenha

User = get_user_model()


def imagem_teste():
    buffer = BytesIO()
    Image.new('RGB', (10, 10)).save(buffer, 'PNG')
    return SimpleUploadedFile('teste.png', buffer.getvalue(), content_type='image/png')


class PaginasPublicasTests(TestCase):
    def test_landing_e_paginas_legais(self):
        for nome in ('core:landing', 'core:termos', 'core:privacidade', 'core:cadastro', 'login'):
            resp = self.client.get(reverse(nome))
            self.assertEqual(resp.status_code, 200, nome)

    def test_area_logada_exige_login(self):
        resp = self.client.get(reverse('core:home'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp['Location'])


class RecuperarSenhaTests(TestCase):
    def test_fluxo_completo(self):
        User.objects.create_user('ana', 'ana@example.com', 'senha-antiga-123')
        resp = self.client.post(reverse('password_reset'), {'email': 'ana@example.com'})
        self.assertRedirects(resp, reverse('password_reset_done'))
        link = re.search(r'http://testserver(\S+)', mail.outbox[0].body)[1]

        form_url = self.client.get(link)['Location']
        self.assertContains(self.client.get(form_url), 'new_password1')
        nova = 'outra-senha-forte-456'
        resp = self.client.post(form_url, {'new_password1': nova, 'new_password2': nova})
        self.assertRedirects(resp, reverse('password_reset_complete'))
        self.assertTrue(self.client.login(username='ana', password=nova))
        self.assertContains(self.client.get(link, follow=True), 'inválido ou expirou')

    def test_email_desconhecido_nao_revela_nem_envia(self):
        resp = self.client.post(reverse('password_reset'), {'email': 'x@example.com'})
        self.assertRedirects(resp, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)


class FluxoAutenticadoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana', 'ana@example.com', 'senha-forte-123')
        Perfil.objects.create(usuario=self.user, nome_completo='Ana')
        self.livro = Livro.objects.create(
            titulo='Dom Casmurro', autor='Machado de Assis',
            pais_origem='Brasil', descricao='Clássico.',
        )
        self.client.force_login(self.user)

    def test_paginas_principais(self):
        for nome in ('core:home', 'core:explorar', 'core:perfil'):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)
        resp = self.client.get(reverse('core:detalhe_livro', args=[self.livro.id]))
        self.assertEqual(resp.status_code, 200)

    def test_favoritar_exige_post(self):
        url = reverse('core:favoritar_livro', args=[self.livro.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertIn(self.livro, self.user.perfil.livros_favoritos.all())

    def test_busca(self):
        resp = self.client.get(reverse('core:buscar'), {'q': 'Dom'})
        self.assertContains(resp, 'Dom Casmurro')

    def test_usuario_comum_nao_exclui_livro(self):
        self.client.post(reverse('core:excluir_livro', args=[self.livro.id]))
        self.assertTrue(Livro.objects.filter(id=self.livro.id).exists())

    def test_desafio_mensal_avanca_com_resenhas(self):
        Resenha.objects.create(usuario=self.user, livro=self.livro, texto='Ótimo', avaliacao=5)
        resp = self.client.get(reverse('core:home'))
        self.assertGreater(resp.context['porcentagem'], 0)
        self.assertContains(resp, f"--progresso: {resp.context['porcentagem']}%;")

    def test_bandeira_do_pais_do_leitor(self):
        self.user.perfil.pais = 'UK'
        self.user.perfil.save()
        resp = self.client.get(reverse('core:perfil'))
        self.assertContains(resp, 'flagcdn.com/20x15/gb.png')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_upload_de_capa(self):
        dados = {
            'titulo': 'Iracema', 'autor': 'José de Alencar', 'pais_origem': 'Brasil',
            'descricao': 'Romance.', 'nivel_dificuldade': 'iniciante',
        }
        self.client.post(reverse('core:adicionar_livro'), dados)
        self.assertFalse(Livro.objects.filter(titulo='Iracema').exists())
        self.client.post(reverse('core:adicionar_livro'), {**dados, 'capa_arquivo': imagem_teste()})
        self.assertIn('/media/capas/', Livro.objects.get(titulo='Iracema').capa_url)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_foto_de_perfil(self):
        self.client.post(reverse('core:perfil'), {'foto': imagem_teste()})
        self.assertContains(self.client.get(reverse('core:perfil')), '/media/perfis/')

    def test_limite_de_caracteres_da_resenha(self):
        url = reverse('core:detalhe_livro', args=[self.livro.id])
        dados = {'avaliacao': 5, 'idioma': 'pt'}
        self.client.post(url, {**dados, 'texto': 'a' * 1001})
        self.assertFalse(Resenha.objects.exists())
        self.client.post(url, {**dados, 'texto': 'a' * 498 + chr(13) + chr(10) + 'a' * 501})
        self.assertTrue(Resenha.objects.exists())

    def test_curtidas_ordenam_resenhas(self):
        outro = User.objects.create_user('bia', 'bia@example.com', 'senha-forte-123')
        antiga = Resenha.objects.create(usuario=outro, livro=self.livro, texto='A', avaliacao=5)
        Resenha.objects.create(usuario=outro, livro=self.livro, texto='B', avaliacao=4)
        url = reverse('core:curtir_resenha', args=[antiga.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        resp = self.client.post(url, {'next': 'https://exemplo.com/'})
        self.assertEqual(resp['Location'], reverse('core:detalhe_livro', args=[self.livro.id]))
        resp = self.client.get(resp['Location'])
        self.assertEqual(resp.context['resenhas'][0], antiga)
        self.client.post(url)
        self.assertEqual(antiga.curtidas.count(), 0)

    def test_destaques_so_dos_ultimos_7_dias(self):
        antiga = Resenha.objects.create(usuario=self.user, livro=self.livro, texto='A', avaliacao=5)
        nova = Resenha.objects.create(usuario=self.user, livro=self.livro, texto='B', avaliacao=4)
        Resenha.objects.filter(id=antiga.id).update(data_publicacao=timezone.now() - timedelta(days=8))
        resp = self.client.get(reverse('core:home'))
        self.assertEqual(list(resp.context['resenhas']), [nova])
