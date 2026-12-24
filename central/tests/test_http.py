import json
import threading
import tempfile
from unittest import TestCase
import http.client
import secrets
from pathlib import Path
import core
import server

class Http(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        antiga=core.DATA
        self.addCleanup(setattr,core,'DATA',antiga)
        core.DATA=Path(tmp.name)
        core.init()
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        threading.Thread(target=self.http.serve_forever,daemon=True).start()
        self.cookie=''

    def request(self,path,data=None,status=200,origin=server.ORIGIN):
        conn=http.client.HTTPConnection(*self.http.server_address,timeout=5)
        try:
            headers={'Content-Type':'application/json','Origin':origin,'Cookie':self.cookie,
                    'Host':server.urlsplit(server.ORIGIN).netloc,'X-Plenario':'central'}
            conn.request("POST" if data else "GET",path,json.dumps(data) if data else None,headers)
            r=conn.getresponse()
            self.assertEqual(r.status,status)
            if r.getheader("Set-Cookie"):
                self.cookie=r.getheader('Set-Cookie').split(';')[0]
            return json.loads(r.read())
        finally:
            conn.close()

    def test_fluxo(self):
        self.assertTrue(self.request('/inicio')['setup'])
        self.request('/estado',status=401)
        self.request('/login',dict(name='admin'),403,origin='https://exemplo.invalid')
        pwd=secrets.token_urlsafe(22)
        self.request('/login',dict(name='admin',password=core.ativacao(),new=pwd))
        self.assertFalse(self.request('/inicio')['setup'])
        self.assertEqual(self.request('/estado')['role'],'admin')
        reader=secrets.token_urlsafe(16)
        self.request('/admin',dict(action='create',name='consulta',password=reader,role='leitura'))
        self.request('/admin',dict(action='credential',method='senha',value=secrets.token_urlsafe(22)))
        self.assertTrue(self.request('/estado')['methods']['senha'])
        self.request('/logout',{'done':True})
        self.request('/estado',status=401)
        self.request('/login',dict(name='consulta',password=reader))
        self.request('/admin',dict(action='revoke',id='nada'),403)
        self.assertEqual(self.request('/estado')['admins'],[])

    def test_permissoes_parlamentares(self):
        from unittest.mock import patch
        pwd=secrets.token_hex(16)
        self.request('/login',dict(name='admin',password=core.ativacao(),new=pwd))
        with patch('server.lista_parlamentares',return_value={42:'Teste'}) as listar:
            self.request('/admin',dict(action='sync'))
            self.request('/admin',dict(action='pin',pid=42,value=str(secrets.randbelow(1000)+3100)+'78'))
            obj=self.request('/estado')['members']
            self.assertEqual(obj,[dict(id=42,name='Teste',enabled=True,native=False)])
            self.request('/admin',dict(action='create',name='consulta',password=pwd,role='leitura'))
            self.request('/logout',dict(done=True))
            self.request('/login',dict(name='consulta',password=pwd))
            self.request('/admin',dict(action='sync'),403)
            self.request('/admin',dict(action='pin',pid=42,value=''),403)
            self.assertEqual(self.request('/estado')['members'],[])
            listar.assert_called_once()
