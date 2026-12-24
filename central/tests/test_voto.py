import secrets
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import core as c
import server

class Envio(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(c,'DATA',Path(tmp.name)))
        self.enterContext(patch.object(c,'CONECTOR','sapl.invalid'))
        c.init()
        self.chave=secrets.token_hex(32)
        self.pin='380'+str(100+secrets.randbelow(900))
        self.db=self.enterContext(c.banco())
        c.importar(self.db,{501:'Teste A',502:'Teste B'},'teste')
        for n in [501,502]:c.pin_individual(self.db,n,self.pin,'teste')
        code=c.heartbeat(self.db,dict(name='Teste'),self.chave)['code']
        c.cadastro(self.db,dict(code=code),'teste')
        c.heartbeat(self.db,dict(boot='abc',version='1.3.0',state='livre',session='',available=[]),self.chave)
        self.login=self.entrar(501)
        self.body=dict(method='pin',value=self.pin,session=self.login['session'],alvo=dict(fase='ordem',item=21,sessao=2,materia=3,revisao='12'),voto='Sim')

    def entrar(self,pid):
        return c.identificar(self.db,dict(pid=pid,method='pin',value=self.pin,boot='abc'),self.chave)

    @patch('server.conectar_sapl')
    def test_identidade_exclusiva(self,post):
        post.return_value=dict(pid=501,ok=True)
        self.assertTrue(self.login['integrado'])
        server.votacao(self.db,'/votar',self.body,self.chave)
        self.assertEqual(post.call_args.args[0],dict(pid=501,nome='Teste A',alvo=self.body['alvo'],voto='Sim'))
        self.assertNotIn(self.body['session'],str(post.call_args.args))
        self.assertFalse(self.db.execute("SELECT 1 FROM events WHERE text LIKE '%Sim%'").fetchone())
        self.entrar(502)
        with self.assertRaises(c.Erro):server.votacao(self.db,'/votar',self.body,self.chave)
        post.assert_called_once()

    @patch('server.conectar_sapl')
    def test_tentativa_trocar_identidade_e_alvo(self,post):
        for extra in [dict(pid=502),dict(user='outro'),dict(voto='Outro'),dict(alvo={}),dict(alvo=None)]:
            with self.assertRaises(c.Erro):server.votacao(self.db,'/votar',dict(self.body,**extra),self.chave)
        with self.assertRaises(c.Erro):server.votacao(self.db,'/votar',self.body,secrets.token_hex(32))
        post.assert_not_called()

    @patch('server.conectar_sapl')
    def test_resposta_de_outra_pessoa(self,post):
        post.return_value=dict(pid=502)
        with self.assertRaises(c.Erro):server.votacao(self.db,'/chamada',dict(session=self.login['session']),self.chave)

    @patch('server.conectar_sapl')
    def test_sem_pin_ou_sem_conector(self,post):
        with patch.object(c,'CONECTOR',''):
            with self.assertRaises(c.Erro):
                server.votacao(self.db,'/votar',self.body,self.chave)
        self.db.execute("UPDATE logins SET por_pin=0")
        with self.assertRaises(c.Erro):
            server.votacao(self.db,'/votar',self.body,self.chave)
        post.assert_not_called()

    @patch('server.conectar_sapl')
    def test_troca_de_terminal_invalida_confirmacao_pendente(self,post):
        segunda=secrets.token_hex(32)
        code=c.heartbeat(self.db,dict(name='Teste 2'),segunda)['code']
        c.cadastro(self.db,dict(code=code),'teste')
        c.heartbeat(self.db,dict(boot='xyz',version='1.3.0',state='livre',session='',available=[]),segunda)
        nova=c.identificar(self.db,dict(pid=501,method='pin',value=self.pin,boot='xyz'),segunda)
        with self.assertRaises(c.Erro):
            server.votacao(self.db,'/votar',self.body,self.chave)
        post.assert_not_called()
        post.return_value=dict(pid=501,ok=True)
        server.votacao(self.db,'/chamada',dict(session=nova['session']),segunda)
        post.assert_called_once_with(dict(pid=501,nome='Teste A'))

    @patch('server.conectar_sapl')
    def test_cada_envio_exige_credencial_do_titular(self,post):
        post.return_value=dict(ok=True,pid=501)
        server.votacao(self.db,'/votar',self.body,self.chave)
        post.reset_mock()
        for metodo in ('cartao','biometria','senha'):
            with self.assertRaises(c.Erro):
                server.votacao(self.db,'/votar',dict(self.body,method=metodo),self.chave)
        antigo={k:v for k,v in self.body.items() if k not in ('value','method')}
        with self.assertRaises(c.Erro):
            server.votacao(self.db,'/votar',antigo,self.chave)
        for _ in range(5):
            self.assertTrue(server.votacao(self.db,'/votar',dict(self.body,value=''),self.chave)['negado'])
        self.assertTrue(server.votacao(self.db,'/votar',self.body,self.chave)['negado'])
        post.assert_not_called()

    @patch('server.conectar_sapl')
    def test_cartao_individual_e_revogacao(self,post):
        valor=secrets.token_hex(10)
        c.cartao_individual(self.db,501,valor,'teste')
        with self.assertRaises(c.Erro):
            c.cartao_individual(self.db,502,valor,'teste')
        res=c.identificar(self.db,dict(pid=501,method='leitor',value=valor,boot='abc'),self.chave)
        self.assertTrue(res['integrado'])
        post.return_value=dict(ok=True,pid=501)
        d=dict(self.body,session=res['session'],method='leitor',value=valor)
        self.assertTrue(server.votacao(self.db,'/votar',dict(d,value=secrets.token_hex(10)),self.chave)['negado'])
        post.assert_not_called()
        self.assertTrue(server.votacao(self.db,'/votar',d,self.chave)['ok'])
        self.assertNotIn(valor,str(post.call_args))
        self.assertNotIn(valor,str(c.membros(self.db)))
        c.cartao_individual(self.db,501,'','teste')
        with self.assertRaises(c.Erro):server.votacao(self.db,'/votar',d,self.chave)
        self.assertFalse(c.identificar(self.db,dict(pid=501,method='leitor',value=valor,boot='abc'),self.chave)['ok'])
