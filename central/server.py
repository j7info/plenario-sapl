"""Administração via loopback SSH e protocolo de terminal sobre TLS."""
import json
import os
import ssl
import sys
import threading
import time
from http.client import HTTPConnection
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
LOCK = threading.Lock()
ATTEMPTS = []


def leitura(path, status=200, image=False):
    conn = HTTPConnection(ROUTE,80,timeout=7)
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
    result=dict(time=int(time.time()),ok=False,private=False,logo=False,url="http://"+HOST)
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
    if action=="pin":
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
            self.send_header("Set-Cookie","plenario="+cookie+"; HttpOnly; SameSite=Strict; Path=/"+("" if cookie else "; Max-Age=0"))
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
                require(post and self.path in ("/terminal","/identificar","/validar","/sair"),status=404)
                auth=self.headers.get("Authorization","")
                require(auth.startswith("Bearer "),status=403)
                with banco() as db:
                    if self.path in ("/validar","/sair"):
                        response={"valid":c.validar(db,d,auth[7:],self.path=="/sair")}
                    else:
                        response=(c.identificar if self.path=="/identificar" else c.heartbeat)(db,d,auth[7:])
                return self.reply(response)
            require(self.headers.get("Host")==urlsplit(ORIGIN).netloc,"Origem não permitida.",403)
            if post:
                require(self.headers.get("Origin")==ORIGIN and self.headers.get("X-Plenario")=="central",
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
    ThreadingHTTPServer(("127.0.0.1",ADMIN_PORT),Handler).serve_forever()


if __name__=="__main__":
    run()
