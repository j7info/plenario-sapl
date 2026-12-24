import json
from pathlib import Path
import tempfile
import unittest

from frontal import identidade, conferir_saidas


class Frontal(unittest.TestCase):
    def test_perfil_so_com_identificacao_confirmada(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta/'42.json').write_text(json.dumps(dict(nome="Pessoa A", partido="LAB")))
            (pasta/'42.png').write_bytes(b'foto')
            self.assertIsNone(identidade(pasta, None, "Pessoa A", True))
            self.assertIsNone(identidade(pasta, 42, "Pessoa A", False))
            self.assertEqual(identidade(pasta, 42, "Pessoa A", True),
                             ("Pessoa A", "LAB", pasta/'42.png'))
            self.assertEqual(identidade(pasta, 42, "Pessoa B", True), ("Pessoa B","",None))
            (pasta/'42.json').write_text('incompleto')
            self.assertEqual(identidade(pasta, 42, "Pessoa A", True), ("Pessoa A","",None))
            self.assertIsNone(identidade(pasta, "../42", "Pessoa A", True))

    def test_recusa_espelho_troca_de_conectores_e_desconexao(self):
        perfil = 'Virtual-1 1280x800 Virtual-2 1280x720'
        principal = 'Virtual-1 connected primary 1280x800+0+0 (normal)'
        frente = 'Virtual-2 connected 1280x720+1280+0 (normal)'
        self.assertEqual(conferir_saidas(perfil, principal+'\n'+frente), (1280,800,1280,720))
        for errada in (frente.replace('+1280','+0'), frente.replace('720','800'), '',
                       frente.replace('Virtual-2','HDMI'), frente+'\nHDMI connected 640x480+0+0'):
            self.assertIsNone(conferir_saidas(perfil, principal+'\n'+errada))

    def test_sem_contato_limpa_e_resposta_antiga_nao_republica(self):
        from unittest.mock import Mock
        from central_link import Vinculo
        link=Vinculo.__new__(Vinculo)
        link.app=Mock(seat='Terminal 02',house='Câmara',pid_publico=42)
        link.app.client.ticket='atual'
        link.locked=False
        link.update_ui=Mock()
        ok=dict(status='active',valid=True,seat='Terminal 02',profile={})
        link.received(ok,'anterior')
        link.app.publicar.assert_not_called()
        link.received(ok,'atual')
        link.app.publicar.assert_called_once_with(42)
        link.received({},'atual')
        link.app.frente.atualizar.assert_called_once_with('Câmara','Terminal 02',None)
        link.received(dict(ok,valid=False),'atual')
        link.app.interromper.assert_called_once()
        self.assertEqual(link.app.publicar.call_count,1)
