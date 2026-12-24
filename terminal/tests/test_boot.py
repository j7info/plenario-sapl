"""Verifica as opções e o fallback sem tocar no GRUB da máquina de testes."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"infra"
THEME=ROOT/"boot"


class Inicializacao(unittest.TestCase):
    def test_console_e_opcoes_do_xorg(self):
        # Executa a seleção de argumentos com arquivos temporários e sem iniciar X.
        script=(ROOT/'iniciar').read_text().split('vt="vt7"',1)[1]
        script='set -eu\ntimeout() { :; }\nXAUTHORITY=teste\nvt="vt7"'+script.replace('exec xinit','printf "%s\\n"')
        with tempfile.TemporaryDirectory() as tmp:
            for original,nome in [('/proc/cmdline','cmdline'),
                    ('/run/plenario-quadro','sinal'), ('/run/plenario-video-iniciado','tentativa'),
                    ('/etc/systemd/system/getty@tty1.service.d/plenario.conf','console'),
                    ('/sys/class/drm/card0/device/','')]:
                script=script.replace(original,tmp+'/'+nome)
            def executar(cmdline,vendor):
                Path(tmp,'cmdline').write_text(cmdline)
                Path(tmp,'vendor').write_text(vendor)
                Path(tmp,'device').write_text('0x1111')
                return subprocess.check_output(['sh','-c',script],text=True).splitlines()
            self.assertIn('vt7',executar('quiet splash','0x1234'))
            Path(tmp,'console').touch()
            virtual=executar('quiet splash','0x1234')
            self.assertIn('vt1',virtual)
            self.assertIn('GLX',virtual)
            self.assertIn('-quiet',virtual)
            self.assertIn('vt7',executar('quiet','0x1234'))
            fisico=executar('quiet splash','0x8086')
            self.assertNotIn('GLX',fisico)
            self.assertIn('vt1',fisico)
            self.assertNotIn('-sharevts',virtual)
            Path(tmp,'sinal').touch()
            self.assertNotIn('-sharevts',executar('quiet splash','0x8086'))
            self.assertNotIn('-sharevts',executar('quiet','0x1234'))
            Path(tmp,'modalias').write_text('pci:v00001AF4d00001000sv00001AF4')
            self.assertNotIn('-sharevts',executar('quiet splash','0x1af4'))
            Path(tmp,'modalias').write_text('pci:v00001AF4d00001050sv00001AF4sd00001100bc03sc00i00')
            self.assertNotIn('-sharevts',executar('quiet','0x1af4'))
            self.assertIn('-sharevts',executar('quiet splash','0x1af4'))
            Path(tmp,'tentativa').rmdir()
            Path(tmp,'modalias').unlink()
            self.assertIn('-sharevts',executar('quiet splash','0x1234'))
            self.assertNotIn('-sharevts',executar('quiet splash','0x1234'))
            self.assertEqual(Path(tmp,'sinal').read_text().strip(),'falha')

    def test_limpeza_so_no_boot_grafico_com_console_reservado(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            script=(THEME/'preparar').read_text()
            for original,nome in [('/proc/cmdline','cmdline'),('/dev/tty1','console'),
                    ('/etc/systemd/system/getty@tty1.service.d/plenario.conf','reserva'),
                    ('/sys/class/drm/card0/device/','')]:
                script=script.replace(original,str(base)+'/'+nome)
            console=base/'console'
            console.write_text('teste')
            (base/'cmdline').write_text('quiet splash')
            subprocess.run(['sh','-c',script],check=True)
            self.assertEqual(console.read_text(),'teste')
            (base/'reserva').touch()
            (base/'cmdline').write_text('quiet')
            subprocess.run(['sh','-c',script],check=True)
            self.assertEqual(console.read_text(),'teste')
            (base/'cmdline').write_text('quiet splash')
            subprocess.run(['sh','-c',script],check=True)
            self.assertEqual(console.read_bytes(),bytes([27])+b'[2J'+bytes([27])+b'[H')

    def test_virtio_so_prepara_troca_com_uma_tela_no_modo_testado(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            script = (THEME/'preparar').read_text().split('cat /usr/lib/xorg/Xorg')[0]
            for original in ('/proc/cmdline','/dev/tty1','/dev/fb0',
                    '/etc/systemd/system/getty@tty1.service.d/plenario.conf',
                    '/usr/lib/xorg/modules/drivers/fbdev_drv.so','/usr/local/lib/plenario/fbdev.conf',
                    '/sys/class/graphics/fb0/virtual_size'):
                local = base / Path(original).name
                local.touch()
                script = script.replace(original, str(local))
            script = script.replace('/sys/class/drm/card0/device/',tmp+'/').replace('/sys/class/drm/',tmp+'/')
            script = 'plymouth() { return 0; }\ninstall() { echo pronto; }\n' + script.replace('test -c ', 'test -f ')
            (base/'cmdline').write_text('quiet splash')
            (base/'modalias').write_text('pci:v00001AF4d00001050sv00001AF4sd00001100bc03sc00i00')
            for i in (1,2):
                (base/f'card0-Virtual-{i}').mkdir()
            (base/'card0-Virtual-1/status').write_text('connected')
            for modo, segunda, esperado in [('1280,800','disconnected','pronto'),
                    ('1280,800','connected',''), ('1920,1080','disconnected','')]:
                (base/'virtual_size').write_text(modo)
                (base/'card0-Virtual-2/status').write_text(segunda)
                self.assertEqual(subprocess.check_output(['sh','-c',script],text=True).strip(),esperado)

    def test_aceleracao_automatica_preservada_fora_da_vga_virtual(self):
        conf=(ROOT/'kiosk.conf').read_text().split('Section "OutputClass"')
        self.assertEqual(len(conf),2)
        self.assertNotIn('AccelMethod',conf[0])
        self.assertIn('MatchDriver "bochs|bochs-drm"',conf[1])
        self.assertIn('Option "AccelMethod" "none"',conf[1])

    def test_preserva_opcoes_e_retira_debug_serial(self):
        script="""set -eu
GRUB_CMDLINE_LINUX='console=tty0 console=ttyS0,115200 earlyprintk=ttyS0,115200 consoleblank=0'
GRUB_CMDLINE_LINUX_DEFAULT='parametro=manter'
. "$1"
echo "$GRUB_CMDLINE_LINUX $GRUB_CMDLINE_LINUX_DEFAULT"
"""
        cmd=subprocess.check_output(['sh','-c',script,'teste',str(THEME/"grub.cfg")],text=True).split()
        for item in ["console=tty0","consoleblank=0","parametro=manter","quiet","splash","systemd.show_status=false"]:
            self.assertIn(item,cmd)
        self.assertFalse(any('ttyS0' in item or 'earlyprintk' in item for item in cmd))

    def test_transicao_nao_depende_da_central_e_tem_limite(self):
        script=(THEME/'entregar').read_text()
        with tempfile.TemporaryDirectory() as tmp:
            sinal=Path(tmp,'quadro')
            script=script.replace('/run/plenario-quadro',str(sinal)).replace('sleep 0.1',':')
            for estado in (None, '', 'ok', 'falha'):
                if estado is not None:
                    sinal.write_text(estado)
                result=subprocess.run(['sh','-c',script,'teste','echo','liberado'],
                                      check=True,capture_output=True,text=True,timeout=2)
                self.assertEqual(result.stdout.strip(),'liberado')
                self.assertEqual('limite' in result.stderr,estado=='')
                self.assertEqual('Login desenhado' in result.stderr,estado=='ok')
                self.assertEqual('driver padrão' in result.stderr,estado=='falha')
                self.assertFalse(sinal.exists())

    def test_instalacao_e_ativos(self):
        for path in (ROOT/'cliente',ROOT/'iniciar',THEME/'instalar',THEME/'preparar',THEME/'entregar'):
            subprocess.run(["sh","-n",str(path)],check=True)
        self.assertIn('ConditionKernelCommandLine=!splash',(THEME/'console.conf').read_text())
        self.assertIn('--retain-splash',(THEME/'transicao.conf').read_text())
        self.assertIn('plymouth-quit.service',(ROOT/'plenario-terminal.service').read_text())
        self.assertIn('vt="vt7"',(ROOT/'iniciar').read_text())
        script=(THEME/'plenario.script').read_text()
        for nome in ('mensagem','desligar','reiniciar'):
            self.assertIn(nome+'.png',script)
            self.assertIn('"'+nome+'"',(THEME/'arte.py').read_text())
        compile((THEME/'arte.py').read_text(),'arte.py','exec')
