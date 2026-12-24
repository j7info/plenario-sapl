import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import server

class Parlamento(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original=c.DATA
        self.addCleanup(setattr,c,'DATA',original)
        c.DATA=Path(tmp.name)
        c.init()
        self.tokens=[secrets.token_hex(32) for _ in range(2)]
        self.pin=str(secrets.randbelow(1000)+3100)+'78'
        self.ids=[]
        with c.banco() as db:
            for i,key in enumerate(self.tokens):
                code=c.heartbeat(db,dict(name='Equipamento'),key)['code']
                c.cadastro(db,dict(code=code),'teste')
                self.ids.append(c.digest(key)[:24])
                self.beat(db,i)
            c.importar(db,{7:'Teste A',8:'Teste B'},'teste')

    def beat(self,db,i,s='',**kw):
        return c.heartbeat(db,dict(state='autenticado' if s else 'livre',session=s,
            boot='b',version='1.2.0',available=[],person='Falso',**kw),self.tokens[i])

    def auth(self,db,i,pid=7,value=None):
        return c.identificar(db,dict(boot='b',method='pin',pid=pid,value=value or self.pin),self.tokens[i])

    def test_sequencia(self):
        with c.banco() as db:
            self.assertEqual([x[0] for x in db.execute('select seat from devices order by seat')],['Terminal 01','Terminal 02'])
            with self.assertRaises(c.Erro):c.operacao(db,dict(action='rename',id=self.ids[1],seat='1'),'teste')
            self.assertEqual(c.proximo(db),'Terminal 03')

    def test_troca(self):
        with c.banco() as db:
            c.pin_individual(db,7,self.pin,'teste')
            a=self.auth(db,0)['session']
            self.assertFalse(self.auth(db,1,value='000000')['ok'])
            self.assertTrue(self.beat(db,0,a)['valid'])
            b=self.auth(db,1)['session']
            self.assertFalse(self.beat(db,0,a)['valid'])
            self.assertFalse(c.validar(db,dict(session=b),self.tokens[0]))
            c.validar(db,dict(session=a),self.tokens[0],sair=True)
            self.assertTrue(self.beat(db,1,b)['valid'])
            view=c.resumo(db,dict(role='leitura',name='teste'))
            self.assertEqual([d['person'] for d in view['devices']],['','Teste A'])
            self.assertFalse(view.get('members'))
            c.validar(db,dict(session=b),self.tokens[1],sair=True)
            self.assertFalse(self.beat(db,1,b)['valid'])

    def test_pin_e_sincronizacao(self):
        with c.banco() as db:
            for bad in ('123456','111111','12','a23456'):
                with self.assertRaises(c.Erro):c.pin_individual(db,7,bad,'teste')
            with self.assertRaises(c.Erro):
                server.alterar(db,dict(role='leitura',name='teste'),dict(action='pin',pid=7,value=self.pin))
            c.pin_individual(db,7,self.pin,'teste')
            c.importar(db,{7:'Novo nome',8:'Teste B'},'teste')
            self.assertFalse(self.auth(db,1,8)['ok'])
            a=self.auth(db,0)
            self.assertEqual(a['name'],'Novo nome')
            self.assertFalse(a['native'])
            c.importar(db,{8:'Teste B'},'teste')
            self.assertFalse(self.beat(db,0,a['session'])['valid'])
            self.assertFalse(self.auth(db,0)['ok'])
            c.importar(db,{7:'Teste A',8:'Teste B'},'teste')
            self.assertFalse(self.auth(db,0)['ok'])

    def test_bloqueio_por_pessoa(self):
        with c.banco() as db:
            for n in (7,8):c.pin_individual(db,n,self.pin,'teste')
            for i in range(5):self.assertFalse(self.auth(db,i%2,value='000000')['ok'])
            self.assertFalse(self.auth(db,0)['ok'])
            a=self.auth(db,1,8)['session']
            with patch('core.time.time',return_value=c.time.time()+301):
                self.assertFalse(self.beat(db,1,a)['valid'])
                self.beat(db,0)
                self.assertTrue(self.auth(db,0)['ok'])

    def test_paginas(self):
        def page(p,active):
            return dict(pagination=dict(page=p,total_entries=2,next_page=2 if p==1 else None),
                        results=[dict(id=p,ativo=active,nome_parlamentar='Teste')])
        with patch('server.leitura',side_effect=[page(1,True),page(2,False)]):
            self.assertEqual(server.lista_parlamentares(),{1:'Teste'})
        with patch('server.leitura',side_effect=[page(1,True),page(1,True)]):
            with self.assertRaises(c.Erro):server.lista_parlamentares()

    def test_duas_entradas_simultaneas(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with c.banco() as db:
            c.pin_individual(db,7,self.pin,'teste')
        espera=Barrier(2)
        def entrar(i):
            espera.wait(timeout=4)
            with c.banco() as db:
                return self.auth(db,i)['session']
        with ThreadPoolExecutor(max_workers=2) as pool:
            tickets=list(pool.map(entrar,range(2)))
        with c.banco() as db:
            self.assertEqual(sum(self.beat(db,i,t)['valid'] for i,t in enumerate(tickets)),1)
            c.pin_individual(db,7,'','teste')
            self.assertFalse(any(self.beat(db,i,t)['valid'] for i,t in enumerate(tickets)))

    def test_pessoas_distintas_e_reinicio(self):
        with c.banco() as db:
            for pid in (7,8):c.pin_individual(db,pid,self.pin,'teste')
            a=self.auth(db,0)['session']
            b=self.auth(db,1,8)['session']
            self.assertTrue(self.beat(db,0,a)['valid'])
            self.assertTrue(self.beat(db,1,b)['valid'])
            c.operacao(db,dict(id=self.ids[0],action='revoke'),'teste')
            self.assertFalse(c.validar(db,dict(session=a),self.tokens[0]))
            self.assertTrue(self.beat(db,1,b)['valid'])
            self.assertFalse(c.heartbeat(db,dict(state='livre',session=b,boot='outro',version='1.2.0',available=[]),self.tokens[1])['valid'])
            self.assertFalse(c.validar(db,dict(session=b),self.tokens[1]))

    def test_voto_de_ensaio_exige_id_e_nome_explicitos(self):
        with c.banco() as db, patch.object(c,'ENSAIO',7):
            with patch.object(c,'ENSAIO_NOME',''):
                self.assertFalse(c.ensaio_ativo(db))
            with patch.object(c,'ENSAIO_NOME','Teste B'):
                self.assertFalse(c.ensaio_ativo(db))
            with patch.object(c,'ENSAIO_NOME','Teste A'):
                self.assertTrue(c.ensaio_ativo(db))
                c.pin_individual(db,7,self.pin,'teste')
                self.assertTrue(self.auth(db,0)['native'])
