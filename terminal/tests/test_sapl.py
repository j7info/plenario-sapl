import unittest
from unittest.mock import Mock
from sapl import HOST, SAPL, Falha, chamada, original

ITEM = dict(id=44, sessao_plenaria=3, materia=50, tipo_votacao=2, votacao_aberta=True, registro_aberto=False)
ESTADO = dict(materia_id=50, voto_parlamentar=None, error_message=None)

class Teste(unittest.TestCase):
    def setUp(self):
        self.c = SAPL(3, 44, 50)
        self.c.logado = True
        self.c.estado = Mock(return_value=ESTADO)
        self.c.item = Mock(return_value=ITEM)
        self.c.post = Mock()

    def test_recusa(self):
        for campo, valor in dict(id=43, sessao_plenaria=2, materia=52, tipo_votacao=1,
                                 votacao_aberta=False, registro_aberto=True).items():
            with self.subTest(campo=campo):
                self.c.item.return_value = dict(ITEM, **{campo: valor})
                with self.assertRaises(Falha):
                    self.c.votar('Sim')
        self.c.post.assert_not_called()

    def test_privado(self):
        for e in [dict(ESTADO,error_message='Ausente'), dict(ESTADO,materia_id=40),
                  dict(ESTADO,voto_parlamentar='Não'), {}]:
            self.assertFalse(chamada(e,ITEM,3,44,50))
        self.c.logado=False
        with self.assertRaises(Falha): self.c.votar('Sim')
        self.c.post.assert_not_called()

    def test_voto(self):
        self.c.estado.side_effect=[ESTADO,dict(ESTADO,voto_parlamentar='Sim')]
        self.assertEqual(self.c.votar('Sim'),'Sim')
        self.c.post.assert_called_once_with('/voto-individual/', {'voto':'Sim'})

    def test_incerteza_sem_reenvio(self):
        with self.assertRaises(Falha): self.c.votar('Sim')
        self.c.post.assert_called_once()
        with self.assertRaises(Falha): self.c.votar('Sim')
        self.c.post.assert_called_once()

    def test_timeout(self):
        self.c.post.side_effect=TimeoutError()
        with self.assertRaises(Falha): self.c.votar('Sim')
        self.c.post.assert_called_once()

    def test_escolha(self):
        with self.assertRaises(Falha): self.c.votar('Talvez')
        self.c.post.assert_not_called()

    def test_documentos(self):
        self.assertEqual(original(f'http://{HOST}/media/sapl/public/a.pdf'),'/media/sapl/public/a.pdf')
        for v in ['http://outro/media/sapl/public/a.pdf','//outro/test.pdf','/admin/a.pdf',
                  '/media/sapl/public/%2e%2E/a.pdf','/media/sapl/public/a.doc',None]:
            self.assertIsNone(original(v))

    def test_paginacao(self):
        self.c.json=Mock(side_effect=[
            {'pagination':{'next_page':2},'results':[1]},
            {'pagination':{'next_page':None},'results':[2]}])
        self.assertEqual(self.c.lista('/api/sessao/ordemdia/?sessao_plenaria=3'),[1,2])
        self.c.json.assert_called_with('/api/sessao/ordemdia/?sessao_plenaria=3&page=2')

    def test_logout_offline(self):
        self.c.post.side_effect=OSError()
        self.c.cookies['sessionid']='teste'
        self.assertFalse(self.c.sair())
        self.assertFalse(self.c.logado)
        self.assertFalse(self.c.cookies)

    def test_configuracao_local_opcional(self):
        import tempfile
        from pathlib import Path
        from sapl import carregar_configuracao
        with tempfile.TemporaryDirectory() as pasta:
            raiz=Path(pasta)
            self.assertEqual(carregar_configuracao(raiz).sections(),[])
            (raiz/'terminal.ini').write_text('[central]\nhost=central.invalid\n[sapl]\nhost=sapl.invalid\n',encoding='utf-8')
            config=carregar_configuracao(raiz)
            self.assertEqual(config['central']['host'],'central.invalid')
            self.assertEqual(config['sapl']['host'],'sapl.invalid')
            self.assertNotIn('ensaio',config)
