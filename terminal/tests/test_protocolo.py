import unittest
from unittest.mock import patch, Mock
from sapl import SAPL, Falha, resumo, HOST, DESTINO

def resposta(status, body, *cookies):
    r=Mock(status=status)
    r.read.return_value=body
    r.getheaders.return_value=[('Set-Cookie',x) for x in cookies]
    return r

@patch('sapl.HTTPConnection')
class Protocolo(unittest.TestCase):
    def usuario(self):
        s=SAPL()
        s.logado=True
        s.cookies['sessionid']='teste'
        return s

    def test_sem_login_nao_consulta(self,con):
        s=SAPL()
        for fn in (s.sessoes,lambda:s.pauta(3),lambda:s.materia(11),
                   lambda:s.req('/media/sapl/public/arquivo.pdf',pdf=True)):
            with self.assertRaises(Falha):fn()
        con.assert_not_called()

    def test_login_e_logout(self,con):
        s=SAPL(3,4,11)
        con.return_value.getresponse.side_effect=[
            resposta(200,b'', 'csrftoken=inicial; Path=/'),
            resposta(302,b'', 'csrftoken=novo; Path=/', 'sessionid=exemplo; Path=/; HttpOnly'),
            resposta(200,b'{"materia_id":null}'),
            resposta(302,b'', 'sessionid=""; Max-Age=0; Path=/')]
        self.assertIsNone(s.entrar('ficticia')['materia_id'])
        self.assertTrue(s.logado)
        self.assertTrue(s.sair())
        self.assertFalse(s.cookies)
        with self.assertRaises(Falha):s.sessoes()
        self.assertEqual(con.call_count,4)
        con.assert_called_with(DESTINO,80,timeout=10)
        chamadas=con.return_value.request.call_args_list
        self.assertEqual(chamadas[0].kwargs['headers']['Host'],HOST)
        self.assertIn('csrfmiddlewaretoken=inicial',chamadas[1].args[2])
        self.assertIn('sessionid=exemplo',chamadas[2].kwargs['headers']['Cookie'])
        self.assertIn('csrfmiddlewaretoken=novo',chamadas[3].args[2])

    def test_nao_segue_redirecionamento(self,con):
        con.return_value.getresponse.return_value=resposta(302,b'')
        with self.assertRaises(Falha): self.usuario().sessoes()
        self.assertEqual(con.call_count,1)

    def test_original_incorreto(self,con):
        con.return_value.getresponse.return_value=resposta(200,b'<html>')
        with self.assertRaises(Falha): self.usuario().req('/media/sapl/public/exemplo.pdf',pdf=True)
        self.assertEqual(con.call_count,1)

    def test_sem_csrf(self,con):
        with self.assertRaises(Falha): SAPL().post('/login/',{})
        con.assert_not_called()

    def test_rotulo(self,con):
        i=dict(numero_ordem=1,__str__='Ordem do Dia/Expediente: 1 - PL 2/2026 em 1ª Sessão')
        self.assertEqual(resumo(i),'PL 2/2026')
        self.assertEqual(resumo(dict(i,__str__='PL 2/2026')),'PL 2/2026')

    def test_perda_de_sessao_bloqueia_pauta(self,con):
        for r in (resposta(302,b''),resposta(401,b''),resposta(403,b''),resposta(200,b'{}','sessionid=""; Max-Age=0; Path=/')):
            s=self.usuario()
            con.return_value.getresponse.return_value=r
            with self.assertRaises(Falha):s.estado()
            self.assertFalse(s.logado)
            self.assertFalse(s.cookies)
            with self.assertRaises(Falha):s.sessoes()
        self.assertEqual(con.call_count,4)

    def test_perfil_importado_so_leitura(self,con):
        from unittest.mock import Mock
        check=Mock(return_value={'valid':True})
        s=SAPL(3,4,11)
        s.vincular(dict(native=False,name='Perfil fictício',session='teste'),check)
        con.return_value.getresponse.return_value=resposta(200,b'{"results":[],"pagination":{"next_page":null}}')
        self.assertEqual(s.sessoes(),[])
        with self.assertRaises(Falha):s.votar('Sim')
        with self.assertRaises(Falha):s.req('/voto-individual/status')
        with self.assertRaises(Falha):s.entrar('invalida')
        check.return_value={'valid':False}
        with self.assertRaises(Falha):s.sessoes()
        self.assertEqual(con.call_count,1)
        self.assertTrue(s.sair())
        self.assertEqual(check.call_args.args[1],'/sair')
        with self.assertRaises(Falha):s.sessoes()

    def test_voto_nativo_exige_sessao_corrente(self,con):
        s=self.usuario()
        s.vincular(dict(native=True,name='Teste',session='teste'),lambda *_:{'valid':False})
        with self.assertRaises(Falha):s.post('/voto-individual/',{'voto':'Sim'})
        con.assert_not_called()
