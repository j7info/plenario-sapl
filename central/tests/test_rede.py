import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import server


class Rede(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,c,'DATA',c.DATA)
        c.DATA=Path(tmp.name)
        c.init()
        self.key=secrets.token_hex(32)
        self.body=dict(name="Teste LAN",boot="x",version="1.0.0",state="livre",available=[],ip="192.0.2.99")
        self.admin=dict(name="teste",role="admin")

    def test_descoberta_e_aprovacao(self):
        with c.banco() as db:
            res=c.heartbeat(db,self.body,self.key,"192.0.2.1")
            self.assertEqual(res["status"],"pending")
            info=c.resumo(db,self.admin)
            self.assertEqual(info["devices"],[])
            self.assertEqual(info["pending"],[dict(name="Teste LAN",ip="192.0.2.1")])
            self.assertEqual(c.resumo(db,dict(name="teste",role="leitura"))["pending"],[])
            c.cadastro(db,dict(code=res['code'],seat="Terminal 01"),"teste")
            self.assertEqual(c.heartbeat(db,self.body,self.key,"192.0.2.2")["status"],"active")
            info=c.resumo(db,self.admin)
            self.assertEqual(info['pending'],[])
            self.assertEqual(info["devices"][0]["ip"],"192.0.2.2")
        c.init()
        with c.banco() as db:
            self.assertEqual(c.resumo(db,self.admin)["devices"][0]["seat"],"Terminal 01")

    def test_pendente_expira_sem_ser_autorizado(self):
        with c.banco() as db:
            with patch("core.time.time",return_value=100):
                c.heartbeat(db,self.body,self.key,"192.0.2.1")
            with patch("core.time.time",return_value=141):
                self.assertEqual(c.resumo(db,self.admin)["pending"],[])

    def test_destino_conector(self):
        with patch('server.HTTPSConnection') as conn, patch("server.ssl.SSLContext"), patch.object(server,"VOTE_PORT",18443):
            conn.return_value.getresponse.return_value.status=200
            conn.return_value.getresponse.return_value.read.return_value=b'{}'
            server.conectar_sapl({})
            self.assertEqual(conn.call_args.args[1],18443)

    def test_https_sem_fallback(self):
        with patch.object(server,'SAPL_URL','https://teste.invalid'),patch.object(server,'ROUTE','teste.invalid'),patch('server.HTTPSConnection') as tls:
            res=tls.return_value.getresponse.return_value
            res.status=200
            res.read.return_value=b'{}'
            self.assertEqual(server.leitura('/api/'),{})
            tls.assert_called_once_with('teste.invalid',timeout=7)

    def test_admin_nao_escuta_em_todas_interfaces(self):
        for ip in ('0.0.0.0','127.0.0.1','::1'):
            with self.assertRaises(ValueError): server.lan_server(ip,8080)
