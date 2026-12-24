import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import central_link as cl

class Central(unittest.TestCase):
    def setUp(self):
        self.app=Mock(page="Início",busy=False,polling=False,pending=None,seat="Lugar")
        self.app.client.logado=False
        self.app.client.ticket=''
        self.app.client.incerto=False
        self.link=cl.Vinculo.__new__(cl.Vinculo)
        self.link.app=self.app
        self.link.locked=True
        self.link.nome='Perfil de teste'
        self.link.boot='teste'
        self.link.failed=None
        self.link.version='1.0.0'
        self.link.available=['1.0.0']
        self.job=dict(id='teste',action='poweroff')

    def test_recusa(self):
        for attr in ['busy','pending','polling']:
            setattr(self.app,attr,True)
            self.assertNotEqual(cl.ocupacao(self.app),'livre')
            setattr(self.app,attr,False)
        self.app.client.incerto=True
        self.assertNotEqual(cl.ocupacao(self.app),'livre')
        self.app.client.logado=True
        self.assertEqual(cl.ocupacao(self.app),'autenticado')

    @patch('central_link.subprocess.call')
    def test_desligamento(self,run):
        run.return_value=0
        self.link.commit(self.job,{'execute':'teste'})
        run.assert_called_once_with(['/usr/bin/sudo','-n','/usr/bin/systemctl','poweroff'])
        self.app.preparar_desligamento.assert_called_once()
        self.app.preparar_desligamento.return_value.destroy.assert_not_called()

    @patch('central_link.subprocess.call',return_value=1)
    def test_recupera_tela_quando_desligamento_falha(self,run):
        self.link.commit(self.job,{'execute':'teste'})
        self.app.preparar_desligamento.return_value.destroy.assert_called_once()
        self.assertFalse(self.link.locked)
        self.app.w.set_sensitive.assert_called_with(True)

    @patch('central_link.subprocess.call')
    def test_confirmacao(self,run):
        self.link.commit(self.job,{'execute':'outra'})
        self.link.locked=True
        self.app.client.logado=True
        self.link.commit(self.job,{'execute':'teste'})
        run.assert_not_called()
        self.app.preparar_desligamento.assert_not_called()

    @patch('central_link.CONFIG')
    def test_privacidade(self,cfg):
        self.link.locked=False
        self.link.code=''
        self.app.client.logado=True
        self.app.client.ticket='sessao-teste'
        self.assertEqual(self.link.body()['session'],'sessao-teste')
        self.assertEqual(set(self.link.body()),{'seat','session','state','boot','available','name','version','request_code','failed'})
        self.app.client.logado=False
        self.app.client.ticket=''
        self.assertEqual(self.link.body()['session'],'')
        self.assertNotIn('person',self.link.body())

    def test_resposta_atrasada_nao_derruba_sessao_nova(self):
        self.link.update_ui=Mock()
        self.app.client.ticket='nova'
        r=dict(status='active',seat='Terminal 01',profile={},valid=False)
        self.link.received(r,'antiga')
        self.app.interromper.assert_not_called()
        self.link.received(r,'nova')
        self.app.interromper.assert_called_once()

    def test_sem_comunicacao_mesmo_em_leitura(self):
        self.link.status='active'
        self.link.last=0
        self.link.locked=False
        self.link.code=''
        self.app.busy=True
        self.app.client.ticket='teste'
        with patch('central_link.time.monotonic',return_value=21):
            self.link.update_ui()
        self.app.interromper.assert_called_once()
