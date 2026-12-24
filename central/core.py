"""Central do laboratório. Somente a sessão individual do SAPL registra votos."""
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

DATA = Path(os.environ.get("PLENARIO_DATA", str(Path.home()/".local/share/plenario")))
CONECTOR=os.getenv('PLENARIO_VOTO_HOST','')
ONLINE = 35
TTL = 45
COMMANDS = {"poweroff": "Desligar", "restart": "Reabrir aplicativo", "update": "Atualizar aplicativo"}
STATES = ("livre", "ocupado", "autenticado", "manutencao")
VERSION = r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}"


class Erro(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def require(ok, msg="Operação inválida.", status=400):
    if not ok:
        raise Erro(msg, status)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def password(text, salt):
    return hashlib.scrypt(text.encode(), salt=salt, n=2**15, r=8, p=3,
                          maxmem=64*1024*1024, dklen=32)


def field(value, limit=60):
    require(isinstance(value, str) and value.strip() and len(value) <= limit and value.isprintable())
    return value.strip()


@contextmanager
def banco():
    db = sqlite3.connect(DATA/"central.sqlite", timeout=8)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def log(db, text, actor="Central"):
    db.execute("INSERT INTO events VALUES(?,?,?)", (int(time.time()), actor, text))


def init():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with banco() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS admins(
          name TEXT PRIMARY KEY, salt BLOB, secret BLOB, role TEXT, active INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(
          key TEXT PRIMARY KEY, name TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS devices(
          id TEXT PRIMARY KEY, token TEXT, code TEXT, until INTEGER, seat TEXT,
          name TEXT, status TEXT, seen INTEGER DEFAULT 0, state TEXT DEFAULT 'ocupado',
          person TEXT DEFAULT '', version TEXT DEFAULT '', available TEXT DEFAULT '',
          boot TEXT DEFAULT '', synced TEXT DEFAULT '');
        CREATE UNIQUE INDEX IF NOT EXISTS seats ON devices(seat COLLATE NOCASE) WHERE status='active';
        CREATE TABLE IF NOT EXISTS jobs(
          id TEXT PRIMARY KEY, device TEXT, action TEXT, version TEXT, issued INTEGER,
          state TEXT, boot TEXT, actor TEXT);
        CREATE TABLE IF NOT EXISTS events(ts INTEGER, actor TEXT, text TEXT);
        CREATE TABLE IF NOT EXISTS members(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, active INTEGER NOT NULL,
          pin TEXT DEFAULT '', attempts INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS cards(member INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS logins(
          member INTEGER PRIMARY KEY, device TEXT UNIQUE NOT NULL, ticket TEXT UNIQUE NOT NULL,
          boot TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY, v TEXT);
        """)
        db.execute("BEGIN IMMEDIATE")
        if 'ip' not in {r[1] for r in db.execute('PRAGMA table_info(devices)')}:
            db.execute("ALTER TABLE devices ADD COLUMN ip TEXT NOT NULL DEFAULT ''")
        if 'por_cartao' not in {r[1] for r in db.execute('PRAGMA table_info(logins)')}:
            db.execute('ALTER TABLE logins ADD COLUMN por_cartao INTEGER NOT NULL DEFAULT 0')
        if 'por_pin' not in {r[1] for r in db.execute('PRAGMA table_info(logins)')}:
            db.execute('ALTER TABLE logins ADD COLUMN por_pin INTEGER NOT NULL DEFAULT 0')
        for dev in db.execute("SELECT id,seat FROM devices WHERE status='active' ORDER BY rowid").fetchall():
            if not re.fullmatch(r'Terminal [0-9]{2,4}',dev['seat']):
                db.execute("UPDATE devices SET seat=? WHERE id=?",(proximo(db),dev['id']))


def config(db, key, default=""):
    row = db.execute("SELECT v FROM config WHERE k=?", (key,)).fetchone()
    return row[0] if row else default


def save(db, key, value):
    db.execute("INSERT OR REPLACE INTO config VALUES (?,?)", (key, value))


def ativacao():
    with banco() as db:
        if db.execute("SELECT 1 FROM admins").fetchone():
            return ""
        code = secrets.token_urlsafe(16)
        save(db, "setup", digest(code))
        save(db, "until", str(int(time.time())+900))
        return code


def nova_senha(db, name, pw, role):
    require(isinstance(pw, str) and 14 <= len(pw) <= 128 and pw.strip() == pw,
            "Use de 14 a 128 caracteres, sem espaços nas extremidades.")
    salt = secrets.token_bytes(16)
    db.execute("INSERT OR REPLACE INTO admins VALUES(?,?,?,?,1)", (name,salt,password(pw,salt),role))
    db.execute("DELETE FROM sessions WHERE name=?", (name,))


def login(db, name, pw, new=""):
    now = int(time.time())
    if not db.execute("SELECT 1 FROM admins").fetchone():
        require(name == "admin" and now < int(config(db,"until","0")) and
                hmac.compare_digest(config(db,"setup"),digest(pw)),
                "Código inicial inválido ou expirado. Gere outro código no servidor da Central.",403)
        require(new != pw, "Defina uma senha pessoal.")
        nova_senha(db, name, new, "admin")
        db.execute("DELETE FROM config WHERE k IN ('setup','until')")
        log(db,"Primeiro acesso concluído.",name)
    else:
        a = db.execute("SELECT * FROM admins WHERE name=? AND active=1",(name,)).fetchone()
        candidate = password(pw,a["salt"] if a else bytes(16))
        require(a and hmac.compare_digest(a["secret"],candidate),"Usuário ou senha inválidos.",403)
    key = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(key),name,now+1800))
    log(db,"Acesso à central.",name)
    return key


def sessao(db, key):
    a = db.execute("""SELECT a.* FROM admins a JOIN sessions s ON s.name=a.name
                      WHERE a.active=1 AND s.key=? AND s.expires>?""",
                   (digest(key),int(time.time()))).fetchone()
    require(a, "Entre para continuar.",401)
    return a


def perfil(db):
    return {"nome":config(db,"nome"),"municipio":config(db,"municipio"),"ambiente":"Treinamento"}


def proximo(db):
    usados={row[0] for row in db.execute("SELECT seat FROM devices WHERE status='active'")}
    for n in range(1,10000):
        if f'Terminal {n:02}' not in usados:
            return f'Terminal {n:02}'
    raise Erro('Não há números disponíveis.')


def numero(valor):
    m=re.fullmatch(r'(?:Terminal )?([0-9]{1,4})',field(valor,16))
    require(m and int(m[1])>0,'Informe um número de terminal entre 1 e 9999.')
    return f'Terminal {int(m[1]):02}'


def cadastro(db, d, actor):
    code = field(d.get("code"),12).replace("-","").upper()
    require(re.fullmatch("[A-F0-9]{10}",code), "Código inválido.")
    seat = numero(d["seat"]) if d.get("seat") else proximo(db)
    now = int(time.time())
    dev = db.execute("SELECT * FROM devices WHERE status='pending' AND code=? AND until>?",
                     (digest(code),now)).fetchone()
    require(dev, "Código inválido, utilizado ou expirado.")
    require(not db.execute("SELECT 1 FROM devices WHERE lower(seat)=lower(?) AND status='active'",
                           (seat,)).fetchone(),"Este número de terminal já está em uso.")
    db.execute("UPDATE devices SET seat=?,status='active',code=NULL WHERE id=?", (seat,dev["id"]))
    log(db,dev["name"]+" autorizado em "+seat+".",actor)


def fim(db,job,state):
    db.execute("UPDATE jobs SET state=? WHERE id=?", (state,job["id"]))
    dev = db.execute("SELECT seat FROM devices WHERE id=?", (job["device"],)).fetchone()
    log(db,f'{dev[0]} · {COMMANDS[job["action"]]} · {state}.')


def expirar(db, now):
    for job in db.execute("""SELECT * FROM jobs WHERE (state IN ('pendente','enviado') AND issued<?)
                          OR (state='aceito' AND action!='poweroff' AND issued<?)""",
                          (now-TTL,now-120)).fetchall():
        fim(db,job,"expirado" if job["state"]=="pendente" else "sem confirmação")


def operacao(db, d, actor):
    now = int(time.time())
    expirar(db,now)
    dev = db.execute("SELECT * FROM devices WHERE id=? AND status='active'", (d.get("id"),)).fetchone()
    require(dev,"Terminal sem autorização.")
    kind = d["action"]
    if kind=="revoke":
        db.execute("DELETE FROM logins WHERE device=?",(dev["id"],))
        db.execute("""UPDATE devices SET status='revoked',person='',code=NULL WHERE id=?""",(dev["id"],))
        db.execute("UPDATE jobs SET state='cancelado' WHERE device=? AND state IN ('pendente','enviado')",(dev["id"],))
        log(db,dev["seat"]+" teve autorização revogada.",actor)
        return
    if kind=="rename":
        seat=numero(d.get("seat"))
        require(not db.execute("SELECT 1 FROM devices WHERE lower(seat)=lower(?) AND status='active'",(seat,)).fetchone(),
                "Número de terminal já cadastrado.")
        require(dev["state"]=="livre" and now-dev["seen"]<=ONLINE,"Aguarde o terminal ficar livre.")
        db.execute("UPDATE devices SET seat=? WHERE id=?",(seat,dev["id"]))
        log(db,dev["seat"]+" renomeada para "+seat+".",actor)
        return
    require(kind in COMMANDS)
    require(dev["state"]=="livre" and now-dev["seen"]<=ONLINE,"Terminal em uso ou sem comunicação.")
    require(not db.execute("""SELECT 1 FROM jobs WHERE device=? AND
        (state IN ('pendente','enviado') OR (state='aceito' AND issued>?))""",
        (dev["id"],now-120)).fetchone(),"Já existe um comando em andamento.")
    version = ""
    if kind=="update":
        version=field(d.get("version"),20)
        require(version in dev["available"].split(",") and version!=dev["version"],"Versão não preparada.")
    db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",
               (secrets.token_hex(16),dev["id"],kind,version,now,"pendente",dev["boot"],actor))
    log(db,f'{dev["seat"]} · {COMMANDS[kind]} solicitado.',actor)


def heartbeat(db, d, token, peer=""):
    now=int(time.time())
    require(re.fullmatch("[0-9a-f]{64}",token),"Credencial inválida.",403)
    key=digest(token)
    dev=db.execute("SELECT * FROM devices WHERE id=?",(key[:24],)).fetchone()
    if not dev or (dev["status"]=="pending" and dev["until"]<=now):
        code=secrets.token_hex(5).upper()
        name=field(d.get("name"),40)
        db.execute("DELETE FROM devices WHERE status='pending' AND until<=?",(now,))
        require(db.execute("SELECT count(*) FROM devices WHERE status='pending'").fetchone()[0]<64,
                "Limite de cadastros pendentes.",429)
        db.execute("INSERT INTO devices(id,token,code,until,name,ip,seen,status) VALUES(?,?,?,?,?,?,?,'pending')",
                   (key[:24],key,digest(code),now+600,name,peer,now))
        return {"status":"pending","code":code}
    require(hmac.compare_digest(dev["token"],key),"Credencial inválida.",403)
    if dev["status"]=="pending":
        db.execute("UPDATE devices SET ip=?,seen=? WHERE id=?",(peer,now,dev["id"]))
    if dev["status"]!="active":
        if dev["status"]=="pending" and d.get("request_code"):
            code=secrets.token_hex(5).upper()
            db.execute("UPDATE devices SET code=?,until=? WHERE id=?",(digest(code),now+600,dev["id"]))
            return {"status":"pending","code":code}
        return {"status":dev["status"]}
    state=d["state"]
    require(state in STATES)
    boot=field(d["boot"],64)
    valid=False
    person=""
    if "session" in d:
        valid=validar(db,d,token) if boot==dev["boot"] and d["session"] else False
        if valid:
            person=db.execute("SELECT name FROM members JOIN logins ON member=id WHERE device=?",(dev["id"],)).fetchone()[0]
            state="autenticado"
        elif state=="autenticado":
            state="ocupado"
    elif state=="autenticado" and not config(db,"roster"):
        person=field(d["person"],80)
    elif state=="autenticado":
        state="ocupado"
    version=field(d["version"],20)
    available=d["available"]
    require(isinstance(available,list) and len(available)<=15 and
            all(re.fullmatch(VERSION,v) for v in [version]+available))
    if now-dev["seen"]>ONLINE:
        log(db,dev["name"]+" ("+dev["seat"]+") ficou online.")
    db.execute("""UPDATE devices SET seen=?,state=?,person=?,version=?,available=?,boot=?,ip=?,synced=?
                  WHERE id=?""",(now,state,person,version,",".join(available),boot,peer,
                  str(d.get("seat",""))[:40],dev["id"]))
    expirar(db,now)
    response={"status":"active","seat":dev["seat"],"profile":perfil(db),
              "methods":[m for m in ("pin","senha","cartao") if config(db,m)]}
    if "session" in d:
        response["valid"]=valid
        if d["state"]!="autenticado":
            response["members"]=membros(db,enabled_only=True)
            if response["members"] and "pin" not in response["methods"]:
                response["methods"].append("pin")
        if not ensaio_ativo(db):
            response["methods"]=[m for m in response["methods"] if m=="pin" and response.get("members")]
    job=db.execute("""SELECT * FROM jobs WHERE device=? AND state IN ('pendente','enviado','aceito')
                      ORDER BY rowid DESC LIMIT 1""",(dev["id"],)).fetchone()
    if not job:
        return response
    if job["boot"]!=boot:
        if job["state"]=="aceito":
            ok=job["action"]!="update" or version==job["version"]
            fim(db,job,"reiniciado" if job["action"]=="poweroff" else "concluído" if ok else "revertido")
        else:
            fim(db,job,"cancelado")
    elif job["state"]=="pendente":
        if state!="livre":
            fim(db,job,"recusado")
        else:
            fim(db,job,"enviado")
            response["job"]={k:job[k] for k in ("id","action","version")}
    elif job["state"]=="enviado" and d.get("ack")==job["id"]:
        if d.get("accept") is True and state=="manutencao":
            fim(db,job,"aceito")
            response["execute"]=job["id"]
        else:
            fim(db,job,"recusado")
    elif job["state"]=="aceito" and d.get("failed")==job["id"]:
        fim(db,job,"falhou")
    return response


def resumo(db,a):
    now=int(time.time())
    expirar(db,now)
    devices=[]
    for row in db.execute("SELECT * FROM devices WHERE status='active' ORDER BY seat"):
        dev={k:row[k] for k in ("id","name","seat","state","seen","version","synced","ip")}
        dev["online"]=now-row["seen"]<=ONLINE
        dev["person"]=row["person"] if dev["online"] else ""
        dev["available"]=[x for x in row["available"].split(",") if x and x!=dev["version"]]
        job=db.execute("SELECT action,state,issued,version FROM jobs WHERE device=? ORDER BY rowid DESC LIMIT 1",
                       (row["id"],)).fetchone()
        dev["job"]=dict(job) if job else None
        devices.append(dev)
    admins=[dict(x) for x in db.execute("SELECT name,role,active FROM admins ORDER BY name")] if a["role"]=="admin" else []
    methods={k:bool(config(db,k)) for k in ("pin","senha","cartao")}
    pending=[]
    if a["role"]=="admin":
        pending=[dict(x) for x in db.execute(
            "SELECT name,ip FROM devices WHERE status='pending' AND until>? AND seen>=? ORDER BY name",
            (now,now-ONLINE))]
    return dict(pending=pending,integrado=bool(CONECTOR),members=membros(db) if a["role"]=="admin" else [],next=proximo(db),
                roster=int(config(db,"roster","0")),methods=methods,user=a["name"],role=a["role"],devices=devices,admins=admins,profile=perfil(db),
                presenca=json.loads(config(db,"presenca") or "null"),
                sapl=json.loads(config(db,"sapl","{}")),
                events=[dict(x) for x in db.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT 100")])

def definir_acesso(db,d,actor):
    """Um vínculo fictício no laboratório, independente das contas de administração."""
    method=d.get("method")
    require(method in ("pin","senha","cartao"))
    if method=="cartao":
        save(db,"cartao","1" if d.get("enabled") is True else "")
    else:
        text=d.get("value","")
        if text:
            if method=="pin":
                validar_pin(text)
            else:
                require(12<=len(text)<=96 and text==text.strip(),"Use de 12 a 96 caracteres.")
            salt=secrets.token_bytes(16)
            save(db,method,salt.hex()+":"+password(text,salt).hex())
        else:
            save(db,method,"")
    save(db,"tentativas","0")
    save(db,"espera","0")
    invalidar(db,ENSAIO)
    log(db,"Opção de acesso de ensaio alterada · "+method+".",actor)


def autenticar(db,d,token):
    row=db.execute("SELECT status FROM devices WHERE token=?",(digest(token),)).fetchone()
    require(row and row["status"]=="active","Terminal sem autorização.",403)
    method=d["method"]
    require(method in ("pin","senha","cartao"))
    now=int(time.time())
    if method=="cartao":
        return {"ok":config(db,"cartao")=="1","msg":"Simulação de cartão desabilitada na Central."}
    if int(config(db,"espera","0"))>now:
        return {"ok":False,"msg":"Acesso temporariamente bloqueado. Procure a TI ou aguarde cinco minutos."}
    data=config(db,method)
    if not data:
        return {"ok":False,"msg":"Método não configurado. Procure a TI da Câmara."}
    salt,expected=data.split(":")
    text=d["value"]
    require(isinstance(text,str) and len(text)<=96)
    if hmac.compare_digest(password(text,bytes.fromhex(salt)).hex(),expected):
        save(db,"tentativas","0")
        return {"ok":True}
    n=int(config(db,"tentativas","0"))+1
    save(db,"tentativas",str(n%5))
    if n>=5:
        save(db,"espera",str(now+300))
        log(db,"Acesso por teclado bloqueado por cinco minutos.")
    return {"ok":False,"msg":"Acesso inválido." if n<5 else "Limite atingido. Aguarde cinco minutos."}

# A votação de ensaio exige um perfil fictício explicitamente configurado.
ENSAIO=int(os.getenv("PLENARIO_ENSAIO_ID") or "0")
ENSAIO_NOME=os.getenv("PLENARIO_ENSAIO_NOME","")
PRAZO=20


def ensaio_ativo(db):
    return bool(ENSAIO>0 and ENSAIO_NOME and db.execute("SELECT 1 FROM members WHERE active AND id=? AND name=?",
                           (ENSAIO,ENSAIO_NOME)).fetchone())


def invalidar(db,pid):
    db.execute("""UPDATE devices SET state='ocupado',person=''
                  WHERE id IN (SELECT device FROM logins WHERE member=?)""",(pid,))
    db.execute("DELETE FROM logins WHERE member=?",(pid,))


def importar(db,ativos,actor):
    require(ativos,"O SAPL não retornou parlamentares ativos. Cadastro preservado.")
    for row in db.execute("SELECT id FROM members WHERE active").fetchall():
        if row[0] not in ativos:
            invalidar(db,row[0])
            db.execute("DELETE FROM cards WHERE member=?",(row[0],))
            db.execute("UPDATE members SET active=0,pin='',attempts=0,blocked=0 WHERE id=?",(row[0],))
    for pid,nome in ativos.items():
        db.execute("""INSERT INTO members(id,name,active) VALUES(?,?,1)
                      ON CONFLICT(id) DO UPDATE SET name=excluded.name,active=1""",(pid,nome))
    if not ensaio_ativo(db):
        invalidar(db,ENSAIO)
        for method in ('pin','senha','cartao'):
            save(db,method,'')
    save(db,"roster",str(int(time.time())))
    log(db,f"SAPL · {len(ativos)} parlamentares ativos sincronizados.",actor)


def membros(db,enabled_only=False):
    result=[]
    cards={x[0] for x in db.execute('SELECT member FROM cards')} if CONECTOR else set()
    for row in db.execute("SELECT id,name,pin!='' AS enabled FROM members WHERE active ORDER BY name COLLATE NOCASE,id"):
        native=row['id']==ENSAIO and ensaio_ativo(db)
        enabled=bool(config(db,'pin') if native else row['enabled'])
        if not enabled_only or enabled:
            result.append(dict(id=row['id'],name=row['name'],enabled=enabled,native=native))
            if row['id'] in cards:
                result[-1]['card']=True
    return result


def pin_individual(db,pid,value,actor):
    require(type(pid) is int and db.execute("SELECT 1 FROM members WHERE active AND id=?",(pid,)).fetchone(),
            "Parlamentar indisponível. Atualize a lista.")
    require(isinstance(value,str))
    if pid==ENSAIO:
        require(ensaio_ativo(db))
        return definir_acesso(db,dict(method="pin",value=value),actor)
    encoded=""
    if value:
        validar_pin(value)
        salt=secrets.token_bytes(16)
        encoded=salt.hex()+":"+password(value,salt).hex()
    if not encoded:
        db.execute("DELETE FROM cards WHERE member=?",(pid,))
    db.execute("UPDATE members SET pin=?,attempts=0,blocked=0 WHERE id=?",(encoded,pid))
    invalidar(db,pid)
    log(db,f"PIN {'definido' if value else 'desativado'} · SAPL #{pid}.",actor)


def cartao_individual(db,pid,value,actor):
    require(CONECTOR and type(pid) is int and pid!=ENSAIO and isinstance(value,str))
    require(db.execute("SELECT 1 FROM members WHERE id=? AND active AND pin!=''",(pid,)).fetchone(),
            'Ative o PIN de contingência antes de vincular o cartão.')
    if value:
        require(re.fullmatch('[A-Za-z0-9]{8,64}',value),'Use o leitor do cartão de treinamento.')
        if not config(db,'card_salt'):
            save(db,'card_salt',secrets.token_hex(16))
        code=password(value,bytes.fromhex(config(db,'card_salt'))).hex()
        require(not db.execute('SELECT 1 FROM cards WHERE code=? AND member!=?',(code,pid)).fetchone(),
                'Cartão já vinculado a outra pessoa.')
        db.execute('INSERT INTO cards VALUES(?,?) ON CONFLICT(member) DO UPDATE SET code=excluded.code',(pid,code))
    else:
        db.execute('DELETE FROM cards WHERE member=?',(pid,))
    invalidar(db,pid)
    log(db,f"Cartão {'vinculado' if value else 'revogado'} · SAPL #{pid}.",actor)


def conferir_credencial(db,row,method,value,token):
    pid=row['id']
    if pid==ENSAIO and ensaio_ativo(db) and method!='leitor':
        return autenticar(db,dict(method=method,value=value),token)
    denied=dict(ok=False,msg='Acesso inválido.')
    if not row['pin'] or method not in ('pin','leitor'):
        return denied
    now=int(time.time())
    if row['blocked']>now:
        return dict(ok=False,msg='Aguarde cinco minutos e tente novamente.')
    require(isinstance(value,str) and len(value)<=96)
    if method=='leitor':
        card=db.execute('SELECT code FROM cards WHERE member=?',(pid,)).fetchone()
        if not CONECTOR or not card or not re.fullmatch('[A-Za-z0-9]{8,64}',value):
            return denied
        salt,expected=config(db,'card_salt'),card[0]
    else:
        salt,expected=row['pin'].split(':')
    if not hmac.compare_digest(password(value,bytes.fromhex(salt)).hex(),expected):
        n=row['attempts']+1
        db.execute('UPDATE members SET attempts=?,blocked=? WHERE id=?',(n%5,now+300 if n>=5 else 0,pid))
        if n>=5:
            log(db,f'Acesso bloqueado por cinco minutos · SAPL #{pid}.')
            return dict(ok=False,msg='Limite atingido. Aguarde cinco minutos.')
        return denied
    db.execute('UPDATE members SET attempts=0,blocked=0 WHERE id=?',(pid,))
    return dict(ok=True)


def identificar(db,d,token):
    dev=db.execute("SELECT * FROM devices WHERE status='active' AND token=?",(digest(token),)).fetchone()
    require(dev and dev["boot"] and dev["boot"]==d.get("boot") and time.time()-dev["seen"]<=ONLINE,
            "Terminal sem autorização.",403)
    method=d["method"]
    pid=d.get("pid")
    require(type(pid) is int and method in ('pin','senha','cartao','leitor'))
    row=db.execute("SELECT * FROM members WHERE active AND id=?",(pid,)).fetchone()
    denied=dict(ok=False,msg="Acesso inválido.")
    if not row:
        return denied
    now=int(time.time())
    native=pid==ENSAIO and ensaio_ativo(db)
    result=conferir_credencial(db,row,method,d.get('value'),token)
    if not result["ok"]:
        return result
    individual=method in ("pin","leitor")
    # A transação BEGIN IMMEDIATE serializa duas entradas simultâneas para a mesma pessoa.
    old=db.execute("SELECT seat FROM devices JOIN logins ON device=id WHERE member=?",(pid,)).fetchone()
    invalidar(db,pid)
    db.execute("DELETE FROM logins WHERE device=?",(dev["id"],))
    key=secrets.token_urlsafe(32)
    db.execute("INSERT INTO logins(member,device,ticket,boot,expires,por_pin,por_cartao) VALUES(?,?,?,?,?,?,?)",
               (pid,dev["id"],digest(key),dev["boot"],now+PRAZO,int(method=="pin"),int(method=="leitor")))
    db.execute("UPDATE devices SET state='autenticado',person=? WHERE id=?",(row["name"],dev["id"]))
    if old and old[0]!=dev['seat']:
        log(db,f"Sessão transferida de {old[0]} para {dev['seat']}.")
    return dict(ok=True,session=key,name=row["name"],native=native and not CONECTOR,
                integrado=bool(CONECTOR) and individual)


def validar(db,d,token,sair=False):
    row=db.execute("""SELECT l.* FROM logins l JOIN devices d ON d.id=l.device
                    JOIN members m ON m.id=l.member WHERE d.token=? AND d.status='active'
                    AND l.boot=d.boot AND m.active AND l.ticket=?""",
                   (digest(token),digest(field(d.get('session'),90)))).fetchone()
    if not row:
        return False
    now=int(time.time())
    if sair or row["expires"]<=now:
        invalidar(db,row["member"])
        return False
    db.execute("UPDATE logins SET expires=? WHERE ticket=?",(now+PRAZO,row["ticket"]))
    return True


def validar_pin(text):
    require(re.fullmatch("[0-9]{6}",text) and len(set(text))>=3 and
            text not in "0123456789012345" and text not in "9876543210987654",
            "Escolha seis números sem sequência simples ou repetição excessiva.")
