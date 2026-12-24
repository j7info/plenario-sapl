from unittest import TestCase
from unittest.mock import Mock
from sapl import SAPL,Falha
import secrets


class Integracao(TestCase):
    def setUp(self):
        self.cred=('pin','380'+str(100+secrets.randbelow(900)))
        self.remote=Mock()
        self.s=SAPL()
        self.s.vincular(dict(name='Teste',integrado=True,native=False,session='teste'),self.remote)
        self.target=dict(fase='ordem',item=21,materia=3,sessao=2,revisao='42')
        self.status=dict(alvo=self.target,materia_id=3,voto_parlamentar=None,error_message=None)

    def test_confirmacao(self):
        self.remote.return_value=self.status
        self.assertEqual(self.s.preparar(),3)
        self.remote.side_effect=[self.status,dict(self.status,voto_parlamentar='Não',ok=True)]
        self.assertEqual(self.s.votar('Não',*self.cred),'Não')
        self.remote.assert_called_with(dict(session='teste',alvo=self.target,voto='Não',method='pin',value=self.cred[1]),'/votar')
        self.assertFalse(self.s.cookies)

    def test_troca_da_chamada(self):
        self.remote.return_value=self.status
        self.s.preparar()
        self.remote.return_value=dict(self.status,alvo=dict(self.target,revisao='43'))
        with self.assertRaises(Falha):self.s.votar('Sim',*self.cred)
        self.assertNotIn('/votar',[call.args[1] for call in self.remote.call_args_list])

    def test_sem_confirmacao_nao_reenvia(self):
        self.remote.return_value=self.status
        self.s.preparar()
        self.remote.side_effect=[self.status,TimeoutError()]
        for _ in range(2):
            with self.assertRaises(Falha):self.s.votar('Sim',*self.cred)
        self.assertEqual([call.args[1] for call in self.remote.call_args_list].count('/votar'),1)
        self.assertTrue(self.s.incerto)

    def test_recuperar_confirmacao_somente_da_mesma_chamada(self):
        self.remote.return_value=self.status
        self.s.preparar()
        confirmado=dict(self.status,voto_parlamentar='Sim',ok=True)
        self.remote.side_effect=[self.status,TimeoutError(),dict(confirmado,voto_parlamentar='Não'),
                                 dict(confirmado,alvo=dict(self.target,item=22)),confirmado]
        with self.assertRaises(Falha):self.s.votar('Sim',*self.cred)
        self.s.alvo=None  # retorno à pauta
        for _ in range(2):
            self.s.estado()
            self.assertTrue(self.s.incerto)
        self.s.estado()
        self.assertFalse(self.s.incerto)
        self.assertEqual([call.args[1] for call in self.remote.call_args_list].count('/votar'),1)

    def test_nova_identificacao_obrigatoria_e_recusa_sem_incerteza(self):
        self.remote.return_value=self.status
        self.s.preparar()
        self.remote.reset_mock()
        for args in [(),('cartao',''),('pin','12'),('biometria','simulado')]:
            with self.assertRaises(Falha):self.s.votar('Sim',*args)
        self.remote.assert_not_called()
        self.remote.side_effect=[self.status,dict(ok=False,negado=True)]
        with self.assertRaisesRegex(Falha,'recusada'):
            self.s.votar('Sim','leitor',secrets.token_hex(8))
        self.assertFalse(self.s.incerto)
        self.assertIsNone(self.s.alvo)
        self.assertIsNone(self.s.pendente)
