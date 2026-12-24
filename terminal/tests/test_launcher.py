import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import launcher as l


class Transicao(unittest.TestCase):
    def test_primeiro_quadro_so_depois_de_sincronizar(self):
        with tempfile.TemporaryDirectory() as tmp:
            sinal=Path(tmp)/'quadro'
            sinal.touch()
            janela=Mock()
            relogio=janela.get_frame_clock.return_value
            janela.get_display.return_value.sync.side_effect=lambda:self.assertEqual(sinal.read_bytes(),b'')
            l.avisar_primeiro_quadro(janela,sinal)
            evento,callback=relogio.connect.call_args.args
            self.assertEqual(evento,'after-paint')
            self.assertEqual(sinal.read_bytes(),b'')
            callback(relogio)
            self.assertEqual(sinal.read_bytes(),b'')
            janela.queue_draw.assert_called_once()
            callback(relogio)
            relogio.disconnect.assert_called_once_with(relogio.connect.return_value)
            self.assertEqual(janela.get_display.return_value.sync.call_count,2)
            self.assertEqual(sinal.read_bytes(),b'ok')
            repintar=janela.add_tick_callback.call_args.args[0]
            self.assertTrue(repintar(janela,relogio))
            sinal.unlink()
            self.assertFalse(repintar(janela,relogio))
            janela.queue_draw.assert_called()

    def test_sem_tema_ou_espera_expirada(self):
        with tempfile.TemporaryDirectory() as tmp:
            sinal=Path(tmp)/'quadro'
            janela=Mock()
            l.avisar_primeiro_quadro(janela,sinal)
            janela.get_frame_clock.assert_not_called()
            sinal.touch()
            l.avisar_primeiro_quadro(janela,sinal)
            sinal.unlink()
            relogio=janela.get_frame_clock.return_value
            relogio.connect.call_args.args[1](relogio)
            relogio.connect.call_args.args[1](relogio)
            self.assertFalse(sinal.exists())


class Versoes(unittest.TestCase):
    @patch('launcher.subprocess.Popen')
    def test_falha_antes_da_interface_volta_para_estavel(self, launch):
        with tempfile.TemporaryDirectory() as tmp, patch.object(l,'STATE',Path(tmp)), \
                patch.object(l,'versoes',return_value={'1.3.1':Path(tmp),l.DEFAULT:l.BASE}), \
                patch.object(l.os,'geteuid',return_value=1001), \
                patch.object(l.time,'monotonic',side_effect=[1,2,6,6]):
            ruim=Mock()
            ruim.poll.return_value=1
            estavel=Mock()
            estavel.poll.return_value=None
            estavel.wait.return_value=0
            def run(*args,**kw):
                if kw['env']['PLENARIO_VERSION']=='1.3.1':
                    return ruim
                l.gravar('pronto','ok')
                return estavel
            launch.side_effect=run
            l.gravar('proxima','1.3.1')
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
