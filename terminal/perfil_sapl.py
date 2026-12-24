"""Dados públicos para a segunda tela. Não utiliza a sessão de votação."""
import json
from datetime import date
from http.client import HTTPSConnection, HTTPException
from urllib.parse import unquote, urlsplit


FALHAS = (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError, OverflowError)
BASE = '/api/parlamentares/'


def baixar(host, caminho, imagem=False):
    limite = (4096 if imagem else 256) * 1024
    conexao = HTTPSConnection(host, timeout=5)
    try:
        conexao.request('GET', caminho)
        resposta = conexao.getresponse()
        if resposta.status != 200:
            raise ValueError('Recurso público indisponível')
        dados = resposta.read(limite + 1)
        if len(dados) > limite:
            raise ValueError('Resposta muito grande')
        if imagem:
            if not dados.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')):
                raise ValueError('Formato de foto indisponível')
            return dados
        return json.loads(dados)
    finally:
        conexao.close()


def caminho_foto(url, host, pid):
    if not isinstance(url, str) or not url or url.startswith('//'):
        return None
    u = urlsplit(url)
    # O proxy do laboratório publica http na representação JSON. Só usamos
    # o caminho da própria Casa e a conexão HTTPS da instalação.
    if u.scheme or u.netloc:
        if u.scheme not in ('http','https') or u.netloc != host or u.username is not None:
            return None
    caminho = unquote(u.path, errors='strict')
    prefixo = f'/media/sapl/public/parlamentar/{pid}/'
    if (u.query or u.fragment or not caminho.startswith(prefixo)
            or not caminho.lower().endswith(('.png','.jpg','.jpeg'))
            or any(c in caminho for c in ('..','\\','%','?','#'))
            or not caminho.isprintable()):
        return None
    return u.path


def partido_atual(host, pid, hoje):
    vinculos = []
    for pagina in range(1, 11):
        url = BASE + f'filiacao/?parlamentar={pid}'
        if pagina > 1:
            url += f'&page={pagina}'
        dados = baixar(host, url)
        info = dados['pagination']
        if info['page'] != pagina or not isinstance(dados['results'],list):
            return ''
        vinculos.extend(dados['results'])
        if info['next_page'] is None:
            if len(vinculos) != info['total_entries']:
                return ''
            break
        if info['next_page'] != pagina + 1:
            return ''
    else:
        return ''
    atuais = []
    for f in vinculos:
        if f['parlamentar'] != pid:
            return ''
        fim = f['data_desfiliacao']
        if date.fromisoformat(f['data']) <= hoje and (fim is None or hoje <= date.fromisoformat(fim)):
            atuais.append(f['partido'])
    if len(atuais) != 1 or type(atuais[0]) is not int or atuais[0] <= 0:
        return ''
    partido = baixar(host, BASE + f'partido/{atuais[0]}/')
    sigla = partido['sigla'].strip()
    if partido['id'] != atuais[0] or not sigla.isprintable() or len(sigla) > 20:
        return ''
    return sigla


def consultar(pid, nome, origem, hoje=None):
    vazio = nome, '', None
    try:
        u = urlsplit(origem)
        if (type(pid) is not int or pid <= 0 or not nome or u.scheme != 'https' or
                not u.hostname or u.username is not None or u.path or u.query or u.fragment):
            return vazio
        host = u.netloc
        pessoa = baixar(host, BASE + f'parlamentar/{pid}/')
        if (pessoa['id'] != pid or pessoa['ativo'] is not True or
                pessoa['nome_parlamentar'].strip() != nome):
            return vazio
    except FALHAS:
        return vazio
    try:
        sigla = partido_atual(host, pid, hoje or date.today())
    except FALHAS:
        sigla = ''
    try:
        caminho = caminho_foto(pessoa.get('fotografia'), host, pid)
        foto = baixar(host, caminho, True) if caminho else None
    except FALHAS:
        foto = None
    return nome, sigla, foto


class PerfilSessao:
    """Cada acesso recebe seu próprio resultado, inclusive ao voltar ao mesmo PDV."""
    def __init__(self):
        self.limpar()

    def limpar(self):
        self.chave = None
        self._resultado = [None]

    @property
    def dados(self):
        return self._resultado[0]

    def obter(self, sessao, pid, nome, origem, executar):
        chave = sessao, pid, nome
        if chave != self.chave:
            self.chave = chave
            resultado = self._resultado = [(nome,'',None)]

            def carregar():
                # Ao encerrar a sessão, a interface perde a referência a esta lista.
                resultado[0] = consultar(pid, nome, origem)

            executar(carregar)
        return self.dados
