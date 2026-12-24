import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import launcher as l


class Versoes(unittest.TestCase):
    @patch('launcher.subprocess.Popen')
    def test_falha_antes_da_interface_volta_para_estavel(self, launch):
        with tempfile.TemporaryDirectory() as tmp, patch.object(l,'STATE',Path(tmp)), \
                patch.object(l,'versoes',return_value={'1.2.1':Path(tmp),l.DEFAULT:l.BASE}), \
                patch.object(l.os,'geteuid',return_value=1001), \
                patch.object(l.time,'monotonic',side_effect=[1,2,6,6]):
            ruim=Mock()
            ruim.poll.return_value=1
            estavel=Mock()
            estavel.poll.return_value=None
            estavel.wait.return_value=0
            def run(*args,**kw):
                if kw['env']['PLENARIO_VERSION']=='1.2.1':
                    return ruim
                l.gravar('pronto','ok')
                return estavel
            launch.side_effect=run
            l.gravar('proxima','1.2.1')
            self.assertEqual(l.start(),0)
            self.assertEqual(launch.call_count,2)
            self.assertEqual((l.STATE/'atual').read_text(),l.DEFAULT)
            self.assertEqual((l.STATE/'proxima').read_text(),'')

    def test_nao_listar_versao_anterior_ao_bloqueio(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(l,'RELEASES',Path(tmp)):
            antigo=l.RELEASES/'1.0.0'
            antigo.mkdir()
            for f in ('app.py','sapl.py','central_link.py','launcher.py','terminal.css','brasao.png'):
                (antigo/f).touch()
            self.assertNotIn('1.0.0',l.versoes())
