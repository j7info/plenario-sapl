"""Administração via loopback SSH e protocolo de terminal sobre TLS."""
import json
import os
import ssl
import sys
import threading
import time
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import core as c
from core import DATA, Erro, require, banco, log

WEB = Path(__file__).parent/"web"
ADMIN_PORT = int(os.getenv("PLENARIO_PORT","8080"))
ORIGIN = os.getenv("PLENARIO_ORIGIN",f"http://127.0.0.1:{ADMIN_PORT}")
HOST = os.getenv("SAPL_HOST","sapl.invalid")
ROUTE = os.getenv("SAPL_DESTINO",HOST)
SAPL_URL=os.getenv("SAPL_URL","").rstrip("/")
if SAPL_URL:
    base=urlsplit(SAPL_URL)
    if base.scheme!="https" or not base.hostname or base.username is not None or base.path or base.query or base.fragment:
        raise ValueError("SAPL_URL requer uma origem HTTPS sem credenciais")
    HOST=ROUTE=base.netloc
VOTE_PORT=int(os.getenv("PLENARIO_VOTO_PORT","8443"))
LAN=os.getenv("PLENARIO_LAN_IP","")
LOCK = threading.Lock()
ATTEMPTS = []


def conectar_sapl(payload):
    pasta=c.DATA/'voto'
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=str(pasta/'server.crt'))
    ctx.load_cert_chain(pasta/'client.crt',pasta/'client.key')
    conn=HTTPSConnection(c.CONECTOR,VOTE_PORT,timeout=7 if 'voto' in payload else 3,context=ctx)
    try:
        conn.request('POST','/individual',json.dumps(payload),{'Content-Type':'application/json'})
        r=conn.getresponse()
        require(r.status==200,'Conector SAPL indisponível.',503)
        return json.loads(r.read(8192))
    finally:
        conn.close()


def sessoes_presenca():
    require(c.CONECTOR, 'Conector não configurado.')
    rows=conectar_sapl({'listar_presenca':True}).get('sessoes')
    require(isinstance(rows,list), 'Listas do SAPL indisponíveis.',503)
    return rows


def configurar_presenca(db,d,actor):
    sid,fase=d['sessao'],d['fase']
    require(type(sid) is int and sid>=0 and fase=='sessao')
    if sid==0:
        c.save(db,'presenca','')
        log(db,'Chamada de presença encerrada na Central.',actor)
        return
    lista=next((s for s in sessoes_presenca() if s['id']==sid),None)
    require(lista,'Selecione uma sessão iniciada hoje e ainda aberta no SAPL.')
    c.save(db,'presenca',json.dumps(dict(sessao=sid,titulo=lista['titulo'],fase=fase)))
    log(db,f'Chamada de presença aberta · sessão SAPL #{sid} · {fase}.',actor)


def identificar(d,token):
    # O login é confirmado antes da comunicação externa. Nunca manter o bloqueio
    # de escrita do SQLite durante a chamada de presença.
    with banco() as db:
        res=c.identificar(db,d,token)
        chamada=c.config(db,'presenca')
        if not chamada or not res.get('integrado'):
            return res
        lista=json.loads(chamada)
        row=db.execute("""SELECT l.member,d.seat FROM logins l JOIN devices d ON d.id=l.device
                          WHERE l.ticket=? AND (l.por_pin=1 OR l.por_cartao=1)""",(c.digest(res['session']),)).fetchone()
        require(row,status=403)
        pid,seat=row
    sid,fase=lista['sessao'],lista['fase']
    estado=dict(ok=False,sessao=sid,fase=fase)
    evento='sem confirmação'
    try:
        resp=conectar_sapl(dict(pid=pid,nome=res['name'],presenca=sid,fase=fase))
        if (resp.get('ok') is True and resp.get('pid')==pid and resp.get('sessao')==sid
                and resp.get('fase')==fase and type(resp.get('nova')) is bool):
            estado['ok']=True
            evento='registrada' if resp['nova'] else 'já registrada'
    except (OSError,Erro,ValueError,TypeError,AttributeError,HTTPException):
        # Uma queda depois da gravação tem resultado incerto. Não reenviar.
        pass
    with banco() as db:
        log(db,f'Presença {evento} · sessão SAPL #{sid} · {fase} · parlamentar #{pid} · {seat}.')
    return dict(res,presenca=estado)


def votacao(db,path,d,token):
    # A identificação vem exclusivamente da sessão vigente. A transação impede
    # que a troca de terminal se intercale entre a validação e o envio.
    require(c.CONECTOR and path in ('/chamada','/votar'),status=403)
    require(set(d)==({'session'} if path=='/chamada' else {'session','alvo','voto','method','value'}))
    require(c.validar(db,d,token),'Sessão encerrada.',403)
    row=db.execute("""SELECT m.* FROM logins l JOIN members m ON m.id=l.member
                      WHERE ticket=? AND (por_pin=1 OR por_cartao=1) AND m.active=1""",(c.digest(d['session']),)).fetchone()
    require(row,'Use uma credencial individual.',403)
    payload=dict(pid=row['id'],nome=row['name'])
    sid=json.loads(c.config(db,'presenca') or '{}').get('sessao')
    if path=='/chamada' and sid:
        payload['sessao_consulta']=sid
    if path=='/votar':
        require(d['voto'] in ('Sim','Não','Abstenção'))
        alvo=d['alvo']
        require(isinstance(alvo,dict) and set(alvo)=={'fase','item','sessao','materia','revisao'})
        require(alvo['fase'] in ('ordem','expediente') and
                all(type(alvo[k]) is int and alvo[k]>0 for k in ('item','sessao','materia')))
        c.field(alvo['revisao'],80)
        require(not sid or alvo['sessao']==sid,'Chamada de outra sessão.',409)
        require(d['method'] in ('pin','leitor'),'Confirme sua identidade.',403)
        check=c.conferir_credencial(db,row,d['method'],d['value'],token)
        if not check['ok']:
            # Retornar normalmente para persistir o contador de tentativas.
            return dict(ok=False,negado=True)
        payload.update(alvo=alvo,voto=d['voto'])
    res=conectar_sapl(payload)
    require(res.get('pid')==row['id'],'Identidade divergente.',409)
    if sid and res.get('alvo') and res['alvo']['sessao']!=sid:
        return dict(ok=False,error_message='Aguardando votação nesta sessão.')
    return {k:res[k] for k in ('alvo','materia_id','voto_parlamentar','error_message','ok') if k in res}


def leitura(path, status=200, image=False):
    conn = HTTPSConnection(ROUTE,timeout=7) if SAPL_URL else HTTPConnection(ROUTE,80,timeout=7)
    try:
        conn.request("GET",path,headers={"Host":HOST,"Connection":"close"})
        r=conn.getresponse()
        require(r.status==status,"Resposta inesperada do SAPL.")
        if status==302:
            return urlsplit(r.getheader("Location","")).path=="/login/"
        raw=r.read(2097153)
        require(len(raw)<=2097152)
        if image:
            require(raw.startswith(b"\x89PNG\r\n\x1a\n"))
            return raw
        return json.loads(raw)
    finally:
        conn.close()


def lista_parlamentares():
    ativos={}
    vistos=set()
    total=None
    for page in range(1,101):
        base='/api/parlamentares/parlamentar/'
        r=leitura(base if page==1 else base+'?page='+str(page))
        p=r['pagination']
        if total is None:
            total=p['total_entries']
        require(p['page']==page and total==p['total_entries'] and r['results'],
                'Lista incompleta. Cadastro preservado.')
        for item in r['results']:
            pid=item['id']
            require(type(pid) is int and pid>0 and pid not in vistos and type(item['ativo']) is bool,
                    'Cadastro inconsistente no SAPL.')
            vistos.add(pid)
            if item['ativo']:
                ativos[pid]=c.field(item['nome_parlamentar'],100)
        if not p['next_page']:
            require(len(vistos)==total and ativos,'Lista incompleta. Cadastro preservado.')
            return ativos
        require(p['next_page']==page+1)
    raise Erro("Limite de paginação excedido. Cadastro preservado.")


def sincronizar(actor):
    require(LOCK.acquire(False),"Consulta em andamento.",409)
    try:
        ativos=lista_parlamentares()
        with banco() as db:
            c.importar(db,ativos,actor)
    finally:
        LOCK.release()


def diagnostico(actor):
    require(LOCK.acquire(False),"Diagnóstico em andamento.",409)
    result=dict(time=int(time.time()),ok=False,private=False,logo=False,url=SAPL_URL or "http://"+HOST)
    try:
        house=leitura("/api/base/casalegislativa/")
        require(house["pagination"]["total_entries"]==1,"Confira a identificação da Casa.")
        h=house["results"][0]
        for k in ("nome","municipio","uf","sigla","version","codigo"):
            result[k]=str(h.get(k) or "")[:180]
        require(result["nome"] and result["version"])
        result["sessions"]=int(leitura("/api/sessao/sessaoplenaria/")["pagination"]["total_entries"])
        result["ok"]=True
        result["private"]=leitura("/voto-individual/status",302)
        u=urlsplit(h.get("logotipo") or "")
        if u.netloc==HOST and u.path.startswith("/media/") and ".." not in u.path:
            tmp=DATA/"brasao.tmp"
            tmp.write_bytes(leitura(u.path,image=True))
            tmp.replace(DATA/"brasao.png")
            result["logo"]=True
    except Exception:
        result["error"]="Verificação incompleta. Confira a rede e a configuração do SAPL."
    finally:
        LOCK.release()
    with banco() as db:
        c.save(db,"sapl",json.dumps(result))
        log(db,"Integração SAPL · "+("leitura disponível." if result["ok"] else "leitura indisponível."),actor)


def alterar(db, a, d):
    action=d["action"]
    actor=a["name"]
    if action=="senha":
        require(c.hmac.compare_digest(c.password(d["atual"],a["salt"]),a["secret"]),"Senha atual incorreta.")
        require(d["atual"]!=d["nova"],"Escolha uma senha diferente.")
        c.nova_senha(db,actor,d["nova"],a["role"])
        log(db,"Senha alterada. Sessões encerradas.",actor)
        return
    require(a["role"]=="admin","Acesso de consulta.",403)
    if action=="presenca":
        configurar_presenca(db,d,actor)
    elif action=="card":
        c.cartao_individual(db,d["pid"],d["value"],actor)
    elif action=="pin":
        c.pin_individual(db,d["pid"],d["value"],actor)
    elif action=="credential":
        c.definir_acesso(db,d,actor)
    elif action=="approve":
        c.cadastro(db,d,actor)
    elif action=="profile":
        sapl=json.loads(c.config(db,"sapl","{}"))
        require(sapl.get("ok") and sapl["nome"]==d["nome"] and time.time()-sapl["time"]<1800,
                "Teste a integração antes de confirmar a Casa.")
        c.save(db,"nome",sapl["nome"])
        c.save(db,"municipio",c.field(d["municipio"],90))
        log(db,"Identificação local da Câmara confirmada.",actor)
    elif action=="create":
        name=c.field(d["name"],36).lower()
        require(c.re.fullmatch("[a-z][a-z0-9_.-]{2,35}",name) and d["role"] in ("admin","leitura"),
                "Confira o usuário e o perfil.")
        require(not db.execute("SELECT 1 FROM admins WHERE name=?",(name,)).fetchone(),"Usuário já cadastrado.")
        c.nova_senha(db,name,d["password"],d["role"])
        log(db,"Conta criada · "+name,actor)
    elif action=="toggle":
        name=c.field(d["name"])
        require(name!=actor,"Você não pode desativar a própria conta.")
        require(db.execute("UPDATE admins SET active=1-active WHERE name=?",(name,)).rowcount==1)
        db.execute("DELETE FROM sessions WHERE name=?",(name,))
        log(db,"Acesso alterado · "+name,actor)
    else:
        c.operacao(db,d,actor)


class Handler(BaseHTTPRequestHandler):
    device=False
    def log_message(self,*args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def reply(self, data, code=200, cookie=None, mime="application/json"):
        out=data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(out)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        if cookie is not None:
            self.send_header("Set-Cookie","plenario="+cookie+"; HttpOnly; SameSite=Strict; Path=/"+
                             ("; Secure" if getattr(self.server,"origin",ORIGIN).startswith("https://") else "")+("" if cookie else "; Max-Age=0"))
        self.end_headers()
        self.wfile.write(out)

    def dispatch(self,post=False):
        try:
            if post:
                require(self.headers.get_content_type()=="application/json")
                n=int(self.headers.get("Content-Length","0"))
                require(0<n<=8192)
                d=json.loads(self.rfile.read(n))
                require(isinstance(d,dict))
            if self.device:
                require(post and self.path in ("/terminal","/identificar","/validar","/sair","/chamada","/votar"),status=404)
                auth=self.headers.get("Authorization","")
                require(auth.startswith("Bearer "),status=403)
                if self.path=="/identificar":
                    return self.reply(identificar(d,auth[7:]))
                with banco() as db:
                    if self.path in ("/chamada","/votar"):
                        response=votacao(db,self.path,d,auth[7:])
                    elif self.path in ("/validar","/sair"):
                        response={"valid":c.validar(db,d,auth[7:],self.path=="/sair")}
                    else:
                        response=c.heartbeat(db,d,auth[7:],self.client_address[0])
                return self.reply(response)
            origin=getattr(self.server,"origin",ORIGIN)
            require(self.headers.get("Host")==urlsplit(origin).netloc,"Origem não permitida.",403)
            if post:
                require(self.headers.get("Origin")==origin and self.headers.get("X-Plenario")=="central",
                        "Origem não permitida.",403)
            path=urlsplit(self.path).path
            files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript"),
                   "/estilo.css":("estilo.css","text/css")}
            if not post and path in files:
                name,mime=files[path]
                return self.reply((WEB/name).read_bytes(),mime=mime)
            ck=SimpleCookie(self.headers.get("Cookie",""))
            sid=ck["plenario"].value if "plenario" in ck else ""
            if not post and path=="/saude":
                return self.reply({"servico":"central-plenario"})
            if post and path=="/login":
                now=time.monotonic()
                with banco() as db:
                    ATTEMPTS[:]=[x for x in ATTEMPTS if now-x<60]
                    require(len(ATTEMPTS)<8,"Aguarde um minuto para tentar novamente.",429)
                    ATTEMPTS.append(now)
                    key=c.login(db,c.field(d["name"],36),c.field(d["password"],128),d.get("new",""))
                    db.execute("DELETE FROM sessions WHERE key=?",(c.digest(sid),))
                    ATTEMPTS.clear()
                return self.reply({},cookie=key)
            with banco() as db:
                if not post and path=="/inicio":
                    setup=not db.execute("SELECT 1 FROM admins").fetchone()
                    return self.reply({"setup":setup})
                a=c.sessao(db,sid)
                if post and path=="/logout":
                    db.execute("DELETE FROM sessions WHERE key=?",(c.digest(sid),))
                    log(db,"Saída da central.",a["name"])
                    response={}
                elif not post and path=="/estado":
                    response=c.resumo(db,a)
                    if SAPL_URL and response['presenca']:
                        sid_pdf=response['presenca']['sessao']
                        response['presenca']['pdf']=f'{SAPL_URL}/relatorios/{sid_pdf}/sessao-plenaria-pdf'
                elif not post and path=="/presenca":
                    require(a["role"]=="admin",status=403)
                    response=None
                elif not post and path=="/brasao.png":
                    return self.reply((DATA/"brasao.png").read_bytes(),mime="image/png")
                elif post and path=="/admin":
                    if d["action"] in ("test","sync"):
                        require(a["role"]=="admin",status=403)
                    else:
                        alterar(db,a,d)
                    response={}
                else:
                    raise Erro("Rota inválida.",404)
            if not post and path=="/presenca":
                response={"sessoes":sessoes_presenca()}
            if post and path=="/admin" and d["action"] in ("test","sync"):
                (diagnostico if d["action"]=="test" else sincronizar)(a["name"])
            return self.reply(response,cookie="" if path=="/logout" else None)
        except Erro as e:
            self.reply({"erro":str(e)},e.status)
        except (ValueError,KeyError,TypeError,AttributeError):
            self.reply({"erro":"Revise os dados enviados."},400)
        except Exception:
            self.reply({"erro":"Serviço temporariamente indisponível."},503)

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch(True)


class Device(Handler):
    device=True


class SecureServer(ThreadingHTTPServer):
    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(5)
        return self.ctx.wrap_socket(sock,server_side=True,do_handshake_on_connect=False),addr


def lan_server(ip,port):
    from ipaddress import IPv4Address
    addr=IPv4Address(ip)
    if addr.is_unspecified or addr.is_multicast or addr.is_loopback:
        raise ValueError("Informe o IPv4 da interface de administração")
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(DATA/"web.crt",DATA/"web.key")
    web=SecureServer((ip,port),Handler)
    web.ctx=ctx
    web.origin=f"https://{ip}:{web.server_port}"
    return web


def serve_lan():
    # A concessão pode chegar depois da partida do serviço de usuário.
    import errno
    while True:
        try:
            with lan_server(LAN,ADMIN_PORT) as web:
                web.serve_forever()
            return
        except OSError as exc:
            if exc.errno!=errno.EADDRNOTAVAIL:
                raise
            time.sleep(5)


def run():
    os.umask(0o077)
    c.init()
    if len(sys.argv)>1:
        if sys.argv[1]=="ativar":
            code=c.ativacao()
            if code:
                print("Primeiro acesso. Use admin e este código local por até 15 minutos.")
                print(code)
        elif sys.argv[1]=="sincronizar":
            sincronizar("Instalação")
        elif sys.argv[1]=="testar":
            diagnostico("Instalação")
        elif sys.argv[1]=="parear":
            code=sys.stdin.readline().strip()
            require(code,"Código ausente.")
            with banco() as db:
                c.cadastro(db,{"code":code,"seat":sys.argv[2]},"Instalação")
        else:
            raise SystemExit("Comando desconhecido")
        return
    if os.getenv("PLENARIO_TEST")!="1":
        secure=SecureServer(("0.0.0.0",8443),Device)
        secure.ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        secure.ctx.load_cert_chain(DATA/"central.crt",DATA/"central.key")
        threading.Thread(target=secure.serve_forever,daemon=True).start()
        if LAN:
            threading.Thread(target=serve_lan,daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1",ADMIN_PORT),Handler).serve_forever()


if __name__=="__main__":
    run()
