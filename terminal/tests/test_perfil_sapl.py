import unittest
from datetime import date
from unittest.mock import patch

from perfil_sapl import consultar, caminho_foto, baixar, PerfilSessao


ORIGEM = 'https://sapl.invalid'
FOTO = '/media/sapl/public/parlamentar/42/perfil.png'
HOJE = date(2026,12,24)


class PerfilSAPL(unittest.TestCase):
    def setUp(self):
        self.pessoa = dict(id=42, ativo=True, nome_parlamentar='Perfil', fotografia=ORIGEM+FOTO)
        self.atual = dict(parlamentar=42,partido=5,data='2026-01-01',data_desfiliacao=None)
        self.filiacoes = [dict(self.atual,partido=2,data_desfiliacao='2026-11-03'), self.atual,
                          dict(self.atual,partido=3,data='2027-02-01')]
        self.imagem = b'\x89PNG\r\n\x1a\nfoto'
        self.pedidos = []

    def resposta(self, host, path, imagem=False):
        self.assertEqual(host,'sapl.invalid')
        self.pedidos.append(path)
        if path==FOTO and imagem:
            return self.imagem
        if path=='/api/parlamentares/parlamentar/42/':
            return self.pessoa
        if path=='/api/parlamentares/filiacao/?parlamentar=42':
            return dict(results=self.filiacoes,pagination=dict(total_entries=len(self.filiacoes),page=1,next_page=None))
        if path=='/api/parlamentares/partido/5/':
            return dict(id=5,sigla='LAB')
        self.fail(path)

    def ler(self):
        with patch('perfil_sapl.baixar',side_effect=self.resposta):
            return consultar(42,'Perfil',ORIGEM,HOJE)

    def test_somente_filiacao_vigente(self):
        self.assertEqual(self.ler(),('Perfil','LAB',self.imagem))
        self.assertEqual(len(self.pedidos),4)

    def test_proxy_anuncia_http_mas_a_foto_usa_a_conexao_https_configurada(self):
        self.pessoa['fotografia']='http://sapl.invalid'+FOTO
        self.assertEqual(self.ler(),('Perfil','LAB',self.imagem))
        self.assertEqual(self.pedidos[-1],FOTO)

    def test_identidade_divergente_ou_inativa(self):
        for valores in [dict(id=99),dict(nome_parlamentar='Outro'),dict(ativo=False)]:
            with self.subTest(valores=valores),patch.dict(self.pessoa,valores):
                self.pedidos.clear()
                self.assertEqual(self.ler(),('Perfil','',None))
                self.assertEqual(len(self.pedidos),1)

    def test_ambiguidade_e_ausencia(self):
        self.filiacoes=[self.atual,dict(self.atual,partido=6)]
        self.assertEqual(self.ler(),('Perfil','',self.imagem))
        self.filiacoes=[]
        self.pessoa['fotografia']=None
        self.assertEqual(self.ler(),('Perfil','',None))

    def test_foto_invalida_nao_perde_partido(self):
        self.pessoa['fotografia']='https://fora.invalid'+FOTO
        self.assertEqual(self.ler(),('Perfil','LAB',None))
        self.assertNotIn(FOTO,self.pedidos)
        for caminho in ('//fora.invalid'+FOTO, FOTO.replace('/42/','/41/'), FOTO+'?x',
                        FOTO.replace('perfil','%2e%2e/x'), '/media/privado/a.jpg',
                        'http://outro.invalid'+FOTO, 'https://sapl.invalid@fora.invalid'+FOTO):
            self.assertIsNone(caminho_foto(caminho,'sapl.invalid',42))

    @patch('perfil_sapl.HTTPSConnection')
    def test_sem_credenciais_e_limite_de_resposta(self,https):
        cliente=https.return_value
        r=cliente.getresponse.return_value
        r.status=200
        r.read.return_value=b'X'*(4*1024*1024+1)
        with self.assertRaises(ValueError):
            baixar('sapl.invalid',FOTO,True)
        self.assertEqual(cliente.request.call_args.args,('GET',FOTO))
        cliente.close.assert_called_once()

    def test_resposta_atrasada_apos_troca_ou_saida(self):
        perfil=PerfilSessao()
        a,b=object(),object()
        pendentes=[]
        def guardar(fn):
            pendentes.append(fn)
        with patch('perfil_sapl.consultar',return_value=('A','LAB',self.imagem)):
            self.assertEqual(perfil.obter(a,42,'A',ORIGEM,guardar),('A','',None))
            perfil.obter(a,42,'A',ORIGEM,guardar)
            self.assertEqual(len(pendentes),1)
            perfil.obter(b,43,'B',ORIGEM,guardar)
            pendentes[0]()
            self.assertEqual(perfil.obter(b,43,'B',ORIGEM,guardar),('B','',None))
            perfil.limpar()
            pendentes[1]()
            self.assertIsNone(perfil.dados)

    def test_paginacao_incompleta_ou_de_outro_parlamentar(self):
        from perfil_sapl import partido_atual
        def pagina(numero, linha):
            return dict(results=[linha],pagination=dict(page=numero,total_entries=2,
                        next_page=2 if numero==1 else None))
        primeira = pagina(1,self.filiacoes[0])
        segunda = pagina(2,self.atual)
        with patch('perfil_sapl.baixar',side_effect=[primeira,segunda,dict(id=5,sigla='LAB')]) as rede:
            self.assertEqual(partido_atual('sapl.invalid',42,HOJE),'LAB')
            self.assertEqual(rede.call_args_list[1].args[1],'/api/parlamentares/filiacao/?parlamentar=42&page=2')
        for alterada in [pagina(2,dict(self.atual,parlamentar=43)),
                         dict(segunda,results=[]),primeira]:
            with patch('perfil_sapl.baixar',side_effect=[primeira,alterada]):
                self.assertEqual(partido_atual('sapl.invalid',42,HOJE),'')

    def test_nao_repete_consulta_e_recarrega_no_novo_login(self):
        perfil=PerfilSessao()
        with patch('perfil_sapl.consultar',return_value=('Perfil','LAB',self.imagem)) as consulta:
            for sessao in ('s1','s1','s1','s2'):
                self.assertEqual(perfil.obter(sessao,42,'Perfil',ORIGEM,lambda fn:fn()),
                                 ('Perfil','LAB',self.imagem))
            self.assertEqual(consulta.call_count,2)

    def test_falhas_independentes_na_foto_e_na_filiacao(self):
        pag=dict(results=[self.atual],pagination=dict(page=1,total_entries=1,next_page=None))
        with patch('perfil_sapl.baixar',side_effect=[self.pessoa,TimeoutError(),self.imagem]):
            self.assertEqual(consultar(42,'Perfil',ORIGEM,HOJE),('Perfil','',self.imagem))
        with patch('perfil_sapl.baixar',side_effect=[self.pessoa,pag,dict(id=5,sigla='LAB'),TimeoutError()]):
            self.assertEqual(consultar(42,'Perfil',ORIGEM,HOJE),('Perfil','LAB',None))
