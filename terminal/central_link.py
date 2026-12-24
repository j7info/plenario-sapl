"""Canal TLS com a Central. O sinal de ocupação nunca inclui o voto."""
import http.client
import json
import os
import secrets
import ssl
import socket
import subprocess
from threading import Thread
import time
from launcher import DEFAULT, gravar, versoes

from sapl import CONFIG, CENTRAL


def ocupacao(app):
    if app.client.logado:
        return 'autenticado'
    if app.page=='Início' and not (app.busy or app.polling or app.pending or app.client.incerto):
        return 'livre'
    return 'ocupado'


def destino_central(host):
    if host=="auto":
        return "plenario-central.local","plenario-central"
    return host,host


class Canal(http.client.HTTPSConnection):
    """mDNS localiza o serviço. Somente o certificado da instalação o autentica."""
    def __init__(self,host,port,**kwargs):
        self.destino,nome=destino_central(host)
        super().__init__(nome,port,**kwargs)

    def connect(self):
        sock=socket.create_connection((self.destino,self.port),self.timeout)
        try:
            self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
        except Exception:
            sock.close()
            raise


def consulta(body,path="/terminal"):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=str(CONFIG/'central.crt'))
    c=Canal(CENTRAL,8443,context=ctx,timeout=10 if path=='/votar' else 5)
    try:
        key=(CONFIG/'device.key').read_text().strip()
        c.request('POST',path,json.dumps(body),headers={
            'Content-Type':'application/json','Authorization':'Bearer '+key})
        r=c.getresponse()
        if r.status!=200:
            raise OSError('Central indisponível')
        return json.loads(r.read(262144))
    finally:
        c.close()


class Vinculo:
    def __init__(self,app,nome):
        from gi.repository import GLib
        self.g=GLib
        self.app=app
        self.nome=nome
        self.boot=secrets.token_hex(16)
        self.version=os.getenv('PLENARIO_VERSION',DEFAULT)
        self.methods=[]
        self.members=[]
        self.available=sorted(versoes())[-15:]
        self.status='conectando'
        self.last=0
        self.running=False
        self.locked=False
        self.code=''
        self.failed=None
        self.g.timeout_add_seconds(2,self.tick)
        self.g.idle_add(self.start)

    def start(self):
        gravar('pronto',self.boot)
        self.tick()
        return False

    def valid(self):
        return self.status=='active' and time.monotonic()-self.last<20 and not self.locked

    def body(self):
        estado='manutencao' if self.locked else ocupacao(self.app)
        return dict(name=(CONFIG/'terminal').read_text().strip(), state=estado,
                    seat=self.app.seat,boot=self.boot,version=self.version,available=self.available,
                    session=self.app.client.ticket,request_code=not self.code,failed=self.failed)

    def text(self):
        if self.code:
            return 'Parear na Central     '+self.code[:5]+'-'+self.code[5:]
        if self.status=='revoked':
            return 'Terminal revogado pela Central'
        if self.locked:
            return 'Manutenção autorizada'
        if self.valid():
            return 'Central conectada     ·     '+self.app.seat
        return 'Aguardando a Central     ·     '+self.app.seat

    def update_ui(self):
        self.app.linklabel.set_text(self.text())
        if self.app.page=='Início':
            self.app.metodos()
        if self.app.client.ticket and not self.valid():
            self.app.interromper()

    def tick(self):
        if not self.locked:
            self.update_ui()
            if not self.running:
                body=self.body()
                self.send(body,lambda res:self.received(res,body['session']))
        return True

    def send(self,body,done):
        self.running=True
        def task():
            try:
                res=consulta(body)
            except Exception:
                res={}
            self.g.idle_add(done,res)
        Thread(target=task,daemon=True).start()

    def received(self,res,ticket=None):
        self.running=False
        if res:
            self.last=time.monotonic()
            self.status=res['status']
            if self.status=='active':
                self.code=''
                self.methods=res.get('methods',[])
                if 'members' in res:
                    self.members=res['members']
                if ticket and ticket==self.app.client.ticket and not res.get('valid'):
                    self.app.interromper()
                self.app.seat=res['seat']
                nome=res['profile'].get('nome')
                if nome:
                    self.app.house=nome
                    self.app.house_label.set_text(nome)
            elif res.get('code'):
                self.code=res['code']
        self.update_ui()
        if getattr(self.app,'frente',None):
            if not res or not self.valid():
                self.app.frente.atualizar(self.app.house,self.app.seat,None)
            elif ticket == self.app.client.ticket and (not ticket or res.get('valid')):
                self.app.publicar(self.app.pid_publico)
        job=res.get('job')
        if not job or not self.valid():
            return False
        op=job['action']
        ok=ocupacao(self.app)=='livre' and (op in ('poweroff','restart') or
           (op=='update' and job['version'] in self.available and job['version']!=self.version))
        self.locked=ok
        if ok:
            self.app.w.set_sensitive(False)
            self.app.message.set_text('Comando de manutenção da Central. Aguarde…')
        self.send(dict(self.body(),ack=job['id'],accept=ok),lambda r:self.commit(job,r))
        return False

    def commit(self,job,r):
        self.running=False
        if self.locked and r.get('execute')==job['id'] and ocupacao(self.app)=='livre':
            if job['action']=='poweroff':
                aviso=self.app.preparar_desligamento()
                if subprocess.call(['/usr/bin/sudo','-n','/usr/bin/systemctl','poweroff'])==0:
                    return False
                if aviso is not None:
                    aviso.destroy()
                self.failed=job['id']
            else:
                if job['action']=='update':
                    gravar('proxima',job['version'])
                from gi.repository import Gtk
                Gtk.main_quit()
                return False
        self.locked=False
        self.app.w.set_sensitive(True)
        self.app.message.set_text('Comando de manutenção não executado.')
        return False
