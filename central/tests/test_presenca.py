import secrets
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import core as c
import server


class Presenca(TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(c, 'DATA', Path(tmp)))
        self.enterContext(patch.object(c, 'CONECTOR', 'teste.invalid'))
        self.api = self.enterContext(patch('server.conectar_sapl'))
        self.admin = dict(name='teste', role='admin')
        self.escolher = dict(action='presenca', sessao=23, fase='sessao')
        self.lista = dict(sessoes=[dict(id=23, titulo='Sessão de treino')])
        self.api.return_value = self.lista
        self.key = secrets.token_hex(32)
        self.d = dict(method='pin', pid=501, boot='b', value='380'+str(100+secrets.randbelow(900)))
        c.init()
        with c.banco() as db:
            c.importar(db, {501:'Teste'}, 'teste')
            c.pin_individual(db,501,self.d['value'],'teste')
            code=c.heartbeat(db,dict(name='Teste'),self.key)['code']
            c.cadastro(db,dict(code=code),'teste')
            c.heartbeat(db,dict(boot='b',version='1.3.0',state='livre',session='',available=[]),self.key)

    def abrir(self):
        with c.banco() as db:
            server.alterar(db,self.admin,self.escolher)
        self.api.reset_mock()

    def test_so_administrador_e_sessao_aberta(self):
        with c.banco() as db:
            with self.assertRaises(c.Erro):
                server.alterar(db,dict(name='leitor',role='leitura'),self.escolher)
            self.api.assert_not_called()
            for extra in [dict(sessao=55),dict(sessao=True),dict(fase='invalida'),dict(fase='ordem')]:
                with self.assertRaises(c.Erro):
                    server.alterar(db,self.admin,dict(self.escolher,**extra))
            self.assertFalse(c.config(db,'presenca'))

    def test_apenas_pin_valido_e_lista_aberta(self):
        self.assertTrue(server.identificar(self.d,self.key)['ok'])
        self.api.assert_not_called()
        self.abrir()
        for extra in [dict(method='cartao'),dict(method='senha'),dict(value='')]:
            self.assertFalse(server.identificar(dict(self.d,**extra),self.key)['ok'])
        self.api.assert_not_called()
        with c.banco() as db:
            server.alterar(db,self.admin,dict(action='presenca',sessao=0,fase='sessao'))
        self.assertTrue(server.identificar(self.d,self.key)['ok'])
        self.api.assert_not_called()

    def test_identidade_e_sessao_vem_da_central(self):
        self.abrir()
        for nova in (True,False):
            self.api.return_value=dict(ok=True,pid=501,sessao=23,fase='sessao',nova=nova)
            res=server.identificar(dict(self.d,sessao=99,fase='ordem'),self.key)
            self.assertTrue(res['presenca']['ok'])
            self.api.assert_called_once_with(dict(pid=501,nome='Teste',presenca=23,fase='sessao'))
            self.api.reset_mock()
        with c.banco() as db:
            eventos=[x[0] for x in db.execute("SELECT text FROM events WHERE text LIKE 'Presença%'")]
            self.assertTrue(any('Terminal 01' in x and '#501' in x and '23' in x for x in eventos))
            self.assertNotIn(self.d['value'],str(eventos))

    def test_sem_falso_positivo_ou_reenvio(self):
        self.abrir()
        ok=dict(ok=True,pid=501,sessao=23,fase='sessao',nova=True)
        for resposta in [TimeoutError(),{},dict(ok,pid=502),dict(ok,sessao=2),dict(ok,fase='ordem'),dict(ok,ok=False)]:
            self.api.side_effect=[resposta]
            res=server.identificar(self.d,self.key)
            self.assertTrue(res['ok'])
            self.assertFalse(res['presenca']['ok'])
            self.assertEqual(self.api.call_count,1)
            self.api.reset_mock()

    def test_sessao_diferente_nao_habilita_voto(self):
        self.abrir()
        self.api.return_value=dict(ok=True,pid=501,sessao=23,fase='sessao',nova=True)
        sessao=server.identificar(self.d,self.key)['session']
        self.api.reset_mock()
        alvo=dict(fase='ordem',item=1,sessao=24,materia=3,revisao='12')
        self.api.return_value=dict(ok=True,pid=501,alvo=alvo)
        with c.banco() as db:
            estado=server.votacao(db,'/chamada',dict(session=sessao),self.key)
            self.assertFalse(estado['ok'])
            self.api.assert_called_once_with(dict(pid=501,nome='Teste',sessao_consulta=23))
            self.api.reset_mock()
            with self.assertRaises(c.Erro):
                server.votacao(db,'/votar',dict(session=sessao,alvo=alvo,voto='Sim',method='pin',value=self.d['value']),self.key)
            self.api.assert_not_called()
