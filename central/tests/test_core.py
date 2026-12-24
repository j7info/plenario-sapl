import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import secrets
import core as c
import server


class Teste(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=c.DATA
        self.addCleanup(setattr,c,'DATA',old)
        c.DATA=Path(tmp.name)
        c.init()
        self.token=secrets.token_hex(32)
        self.info=dict(name="Terminal teste",boot="a",version="1.0.0",available=["1.1.0"],state="livre")
        self.id=c.digest(self.token)[:24]

    def beat(self,**kw):
        with c.banco() as db:
            return c.heartbeat(db,dict(self.info,**kw),self.token)

    def pair(self):
        code=self.beat()['code']
        with c.banco() as db:
            c.cadastro(db,dict(code=code,seat="Terminal 01"),"teste")
        self.beat()
        return code

    def cmd(self,act="poweroff",**kw):
        with c.banco() as db:
            c.operacao(db,dict(action=act,id=self.id,**kw),"teste")

    def view(self):
        with c.banco() as db:
            return c.resumo(db,{"name":"auditor","role":"leitura"})['devices'][0]

    def test_ativacao(self):
        code=c.ativacao()
        with c.banco() as db:
            key=c.login(db,'admin',code,secrets.token_urlsafe(20))
            self.assertEqual(c.sessao(db,key)['role'],'admin')
            with self.assertRaises(c.Erro):c.login(db,'admin',code)
        self.assertFalse(c.ativacao())

    def test_reuso(self):
        code=self.pair()
        with c.banco() as db:
            with self.assertRaises(c.Erro):c.cadastro(db,dict(code=code,seat="B"),"teste")
        self.cmd("revoke")
        self.assertEqual(self.beat()['status'],'revoked')

    def test_caducidade(self):
        with patch('core.time.time',return_value=1000): code=self.beat()['code']
        with c.banco() as db:
            with self.assertRaises(c.Erro):c.cadastro(db,dict(code=code,seat="B"),"teste")

    def test_ocupacao(self):
        self.pair()
        self.beat(state="autenticado",person="Perfil Teste")
        self.assertEqual(self.view()["person"],"Perfil Teste")
        with self.assertRaises(c.Erro):self.cmd()
        with patch('core.time.time',return_value=c.time.time()+40):
            self.assertFalse(self.view()["online"])
            self.assertEqual(self.view()["person"],"")
        self.beat()
        self.assertFalse(self.view()["person"])

    def test_disputa(self):
        self.pair()
        self.cmd()
        self.assertNotIn('job',self.beat(state="ocupado"))
        self.assertEqual(self.view()['job']['state'],'recusado')

    def test_desligar(self):
        self.pair()
        self.cmd()
        j=self.beat()['job']['id']
        self.assertNotIn('job',self.beat())
        with self.assertRaises(c.Erro): self.cmd()
        self.assertEqual(self.beat(ack=j,state="manutencao",accept=True)['execute'],j)
        self.assertNotIn("execute",self.beat(ack=j,state="manutencao",accept=True))
        self.beat(boot='b')
        self.assertEqual(self.view()['job']['state'],'reiniciado')

    def test_expirado(self):
        self.pair()
        self.cmd()
        with patch('core.time.time',return_value=c.time.time()+50):self.assertNotIn('job',self.beat())
        self.assertEqual(self.view()['job']['state'],'expirado')

    def test_versao(self):
        self.pair()
        with self.assertRaises(c.Erro):self.cmd('update',version="9.0.0")
        self.cmd('update',version='1.1.0')
        j=self.beat()['job']
        self.beat(ack=j['id'],accept=True,state='manutencao')
        self.beat(boot='b',version='1.1.0')
        self.assertEqual(self.view()['job']['state'],'concluído')

    def test_consulta(self):
        with c.banco() as db:
            with self.assertRaises(c.Erro):
                server.alterar(db,dict(role="leitura",name="auditor"),{"action":"create"})
            with self.assertRaises(c.Erro):c.sessao(db,"invalido")

    def test_teclado(self):
        self.pair()
        def auth(m,v):
            with c.banco() as db:
                return c.autenticar(db,dict(method=m,value=v),self.token)['ok']
        self.assertFalse(auth("cartao",""))
        self.assertFalse(auth("pin",""))
        pin=str(secrets.randbelow(1000)+3100)+"78"
        for method,text in (("pin",pin),("senha",secrets.token_urlsafe(16))):
            with c.banco() as db:
                c.definir_acesso(db,dict(method=method,value=text),"TI")
            self.assertTrue(auth(method,text))
            for _ in range(5):
                self.assertFalse(auth(method,"invalido"))
            self.assertFalse(auth(method,text))
            with patch("core.time.time",return_value=c.time.time()+301):
                self.assertTrue(auth(method,text))
        self.cmd("revoke")
        with self.assertRaises(c.Erro):auth("pin",pin)

    def test_aprovacao_fora_da_transacao(self):
        import sys
        from io import StringIO
        from unittest.mock import MagicMock
        code=self.beat()['code']
        def ler():
            import sqlite3
            con=sqlite3.connect(c.DATA/'central.sqlite',timeout=0.1)
            con.execute("BEGIN IMMEDIATE")
            con.close()
            return code
        stdin=MagicMock()
        stdin.readline.side_effect=ler
        import os
        mask=os.umask(0o077)
        try:
            with patch.object(sys,'argv',['server.py','parear','Terminal 01']),patch.object(sys,'stdin',stdin):
                server.run()
            self.assertEqual(self.beat()['status'],'active')
        finally:
            os.umask(mask)
    def test_so_divulga_metodos_ativos(self):
        self.pair()
        self.assertEqual(self.beat()['methods'],[])
        with c.banco() as db:
            c.definir_acesso(db,dict(method='senha',value=secrets.token_hex(10)),'teste')
        self.assertEqual(self.beat()['methods'],['senha'])
        with c.banco() as db:
            c.definir_acesso(db,dict(method='senha',value=''),'teste')
        self.assertEqual(self.beat()['methods'],[])
