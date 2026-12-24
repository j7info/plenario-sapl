from unittest import TestCase
from sapl import SAPL


class Aviso(TestCase):
    def test_mostra_confirmacao_apenas_com_retorno_da_central(self):
        app=SAPL()
        perfil=dict(name='Teste',session='teste',native=False,integrado=True)
        for info,estado in [(None,'sem chamada'),(dict(ok=False,sessao=23,fase='sessao'),'não confirmada'),
                            (dict(ok=True,sessao=23,fase='sessao'),'confirmada no SAPL')]:
            app.vincular(dict(perfil,presenca=info),None)
            self.assertIn(estado,app.aviso_presenca())
        app.sair()
        self.assertEqual(app.aviso_presenca(),'')
