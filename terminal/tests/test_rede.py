import unittest
from unittest.mock import patch
import central_link as cl


class Descoberta(unittest.TestCase):
    def test_sem_ip_configurado(self):
        self.assertEqual(cl.destino_central("auto"), ("plenario-central.local","plenario-central"))
        self.assertEqual(cl.destino_central("central.invalid"),("central.invalid","central.invalid"))

    def test_resolver_nao_substitui_certificado(self):
        with patch("central_link.socket.create_connection") as dial,patch("central_link.ssl.SSLContext.wrap_socket") as tls:
            c=cl.Canal("auto",8443,context=cl.ssl.SSLContext(cl.ssl.PROTOCOL_TLS_CLIENT),timeout=5)
            c.connect()
            self.assertEqual(dial.call_args.args[0],("plenario-central.local",8443))
            self.assertEqual(tls.call_args.kwargs["server_hostname"],"plenario-central")
            self.assertTrue(c._context.check_hostname)
            c.close()

    def test_pdf_https_da_mesma_origem(self):
        import sapl
        with patch.object(sapl,'URL','https://sapl.invalid'),patch.object(sapl,'HOST','sapl.invalid'):
            path='/media/sapl/public/teste.pdf'
            self.assertEqual(sapl.original('https://sapl.invalid'+path),path)
            self.assertIsNone(sapl.original('http://sapl.invalid'+path))
            self.assertIsNone(sapl.original('https://outro.invalid'+path))

    def test_api_https(self):
        import sapl
        with patch.object(sapl,'URL','https://sapl.invalid'),patch.object(sapl,'DESTINO','sapl.invalid'),patch('sapl.HTTPSConnection') as tls:
            con=tls.return_value
            con.getresponse.return_value.status=200
            con.getresponse.return_value.read.return_value=b'{"results":[],"pagination":{"next_page":null}}'
            client=sapl.SAPL()
            client.logado=True
            client.cookies["sessionid"]="teste"
            self.assertEqual(client.sessoes(),[])
            tls.assert_called_once_with('sapl.invalid',timeout=10)
