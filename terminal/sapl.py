"""Cliente do terminal para o SAPL de treinamento. Sem cache de votos."""
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, urlencode, unquote
import json

from configparser import ConfigParser
from pathlib import Path

CONFIG=Path('/etc/plenario')
def carregar_configuracao(pasta):
    config=ConfigParser(interpolation=None)
    config.read(pasta/'terminal.ini',encoding='utf-8')
    return config


settings=carregar_configuracao(CONFIG)
HOST=settings.get('sapl','host',fallback='sapl.invalid')
DESTINO=settings.get('sapl','destino',fallback=HOST)
CENTRAL=settings.get('central','host',fallback='central.invalid')
ENSAIO=settings.getint('ensaio','id',fallback=0)
VOTOS = ('Sim','Não','Abstenção')
NOME=settings.get('ensaio','nome',fallback='Perfil de treinamento')
LOGIN=settings.get('ensaio','usuario',fallback='')

class Falha(Exception):
    pass

def original(url):
    u = urlsplit(url or '')
    if u.netloc and (u.netloc != HOST or u.scheme != 'http'):
        return None
    p = unquote(u.path)
    if (p.startswith('/media/sapl/public/') and p.lower().endswith('.pdf')
            and not any(c in p for c in ('..','\\','%','?','#','\n','\r'))):
        return u.path

def resumo(item):
    texto=item['__str__']
    prefixo=f"Ordem do Dia/Expediente: {item['numero_ordem']} - "
    if texto.startswith(prefixo):
        return texto[len(prefixo):].rsplit(' em ',1)[0]
    return texto

def chamada(e, item, sid, oid, mid):
    return bool(sid and oid and mid and e.get('materia_id') == mid
                and 'error_message' in e and not e['error_message']
                and 'voto_parlamentar' in e and not e['voto_parlamentar']
                and item.get('id') == oid and item.get('sessao_plenaria') == sid
                and item.get('materia') == mid and item.get('tipo_votacao') == 2
                and item.get('votacao_aberta') is True and item.get('registro_aberto') is False)

class SAPL:
    def __init__(self, sid=0, oid=0, mid=0):
        self.sid,self.oid,self.mid=sid,oid,mid
        self.cookies={}
        self.logado=False
        self.incerto=False
        self.nome=NOME
        self.leitura=False
        self.ticket=''
        self.validar=None

    def vincular(self,perfil,consulta):
        self.nome=perfil['name']
        self.ticket=perfil['session']
        self.validar=consulta
        self.leitura=not perfil['native']
        self.logado=self.leitura

    def conferir(self):
        if self.validar:
            try:
                ok=self.validar(dict(session=self.ticket),'/validar').get('valid')
            except Exception:
                ok=False
            if not ok:
                raise Falha('Sessão encerrada. Identifique-se novamente.')

    def req(self, caminho, dados=None, pdf=False):
        if self.leitura:
            if not (self.logado and self.ticket and self.validar and dados is None and
                    caminho.startswith(('/api/sessao/','/api/materia/','/media/sapl/public/'))):
                raise Falha('O acesso por PIN permite somente a leitura da pauta.')
        elif caminho!='/login/' and not (self.logado and self.cookies.get('sessionid')):
            raise Falha('Entre no terminal para consultar o SAPL.')
        if caminho!='/logout/':
            self.conferir()
        if not caminho.startswith('/') or caminho.startswith('//'):
            raise Falha('Endereço indisponível.')
        h={'Host':HOST,'Accept-Encoding':'identity','Connection':'close'}
        if self.cookies:
            h['Cookie']='; '.join(f'{k}={v}' for k,v in self.cookies.items())
        body=None
        if dados is not None:
            if not self.cookies.get('csrftoken'):
                raise Falha('A sessão expirou. Entre novamente.')
            h['Content-Type']='application/x-www-form-urlencoded'
            h['Referer']='http://'+HOST+caminho
            body=urlencode(dict(dados,csrfmiddlewaretoken=self.cookies['csrftoken']))
        conn=HTTPConnection(DESTINO,80,timeout=10)
        try:
            conn.request('POST' if body else 'GET',caminho,body,headers=h)
            r=conn.getresponse()
            for k,v in r.getheaders():
                if k.lower()=='set-cookie':
                    for nome,cookie in SimpleCookie(v).items():
                        if nome in ('csrftoken','sessionid'):
                            self.cookies[nome]=cookie.value
            if self.logado and not self.leitura and caminho!='/logout/' and (
                    not self.cookies.get('sessionid') or r.status in (401,403)
                    or (r.status==302 and not body)):
                self.logado=False
                self.cookies.clear()
                raise Falha('Sessão expirada. Entre novamente.')
            if r.status != (302 if body else 200):
                if r.status in (302,401,403):
                    raise Falha('Acesso indisponível. Encerre a sessão e entre novamente.')
                raise Falha('Resposta inesperada do SAPL. Confira a conexão.')
            cap=16*1024*1024 if pdf else 2*1024*1024
            data=r.read(cap+1)
            if len(data)>cap:
                raise Falha('Arquivo acima do limite de leitura.')
            if pdf and not data.startswith(b'%PDF-'):
                raise Falha('O original não está disponível em PDF.')
            return data
        finally:
            conn.close()

    def post(self, caminho, dados):
        self.req(caminho,dados)

    def json(self, caminho):
        return json.loads(self.req(caminho))

    def lista(self, caminho):
        pagina, itens = 1, []
        while pagina <= 50:
            sep='&' if '?' in caminho else '?'
            d=self.json(caminho+(sep+'page='+str(pagina) if pagina>1 else ''))
            itens.extend(d['results'])
            if not d['pagination']['next_page']:
                return itens
            pagina+=1
        raise Falha('Pauta muito extensa. Consulte a Mesa.')

    def sessoes(self):
        return self.lista('/api/sessao/sessaoplenaria/')

    def pauta(self,sid):
        itens=[]
        for fase,rota in [('Expediente','expedientemateria'),('Ordem do Dia','ordemdia')]:
            dados=self.lista(f'/api/sessao/{rota}/?sessao_plenaria={int(sid)}')
            for i in sorted(dados,key=lambda x:x['numero_ordem']):
                if i['sessao_plenaria']==sid:
                    itens.append(dict(i,fase=fase))
        return itens

    def materia(self,mid):
        m=self.json(f'/api/materia/materialegislativa/{int(mid)}/')
        if m['id']!=mid:
            raise Falha('Matéria divergente. Atualize a pauta.')
        return m

    def entrar(self,senha):
        if not self.sid:
            raise Falha('Conta de treinamento indisponível.')
        self.req('/login/')
        self.post('/login/',dict(username=LOGIN,password=senha))
        if not self.cookies.get('sessionid'):
            raise Falha('O SAPL recusou o acesso de ensaio.')
        self.logado=True
        return self.estado()

    def estado(self):
        return self.json('/voto-individual/status')

    def item(self):
        return self.json(f'/api/sessao/ordemdia/{self.oid}/')

    def disponivel(self,e):
        return (self.logado and not self.leitura and not self.incerto and e.get('materia_id')==self.mid
                and chamada(e,self.item(),self.sid,self.oid,self.mid))

    def votar(self,escolha):
        if self.leitura or not self.logado or escolha not in VOTOS or not self.disponivel(self.estado()):
            raise Falha('Chamada indisponível. Verifique a situação com a Mesa.')
        self.incerto=True
        try:
            self.post('/voto-individual/',{'voto':escolha})
            e=self.estado()
            if (e.get('materia_id')==self.mid and e.get('voto_parlamentar')==escolha
                    and not e.get('error_message')):
                self.incerto=False
                return escolha
        except Exception:
            pass
        raise Falha('Sem confirmação. Confira com a Mesa antes de qualquer nova tentativa.')

    def sair(self):
        try:
            if self.ticket:
                try:
                    self.validar(dict(session=self.ticket),"/sair")
                except Exception:
                    pass
                self.ticket=""
            if self.logado and not self.leitura:
                self.post('/logout/',{})
                if self.cookies.get('sessionid'):
                    return False
            return True
        except Exception:
            return False
        finally:
            self.logado=False
            self.cookies.clear()
