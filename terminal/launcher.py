"""Seleção de versões já instaladas pela TI. Executado sem privilégios."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time

BASE=Path('/opt/plenario-terminal')
STATE=Path('/var/lib/plenario-terminal')
RELEASES=Path('/opt/plenario-versoes')
DEFAULT='1.3.0'


def avisar_primeiro_quadro(janela, sinal=Path('/run/plenario-quadro')):
    """Libera o tema após o desenho local, sem depender da rede ou do watchdog."""
    if not sinal.exists():
        return
    relogio=janela.get_frame_clock()
    if relogio is None:
        return

    # Na devolução do framebuffer o kernel pode invalidar toda a superfície.
    # Redesenhe durante a troca e uma vez depois que o Plymouth sair.
    primeiro=True
    limite=0

    def repintar(widget, clock):
        widget.queue_draw()
        return sinal.exists() and time.monotonic()<limite

    def apresentar(clock):
        nonlocal primeiro, limite
        janela.get_display().sync()
        if primeiro:
            # Confirma uma pintura completa após o mapeamento inicial da janela.
            primeiro=False
            janela.queue_draw()
            return
        clock.disconnect(handler)
        limite=time.monotonic()+3
        try:
            # O arquivo só existe enquanto o serviço de boot espera a janela.
            with sinal.open('r+b') as arquivo:
                arquivo.write(b'ok')
        except FileNotFoundError:
            return
        janela.add_tick_callback(repintar)

    handler=relogio.connect('after-paint',apresentar)


def gravar(nome, valor):
    p=STATE/(nome+'.tmp')
    p.write_text(valor)
    p.replace(STATE/nome)


def versoes():
    result={DEFAULT:BASE}
    if RELEASES.is_dir():
        for d in RELEASES.iterdir():
            if (not d.is_symlink() and d.is_dir() and re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}',d.name)
                    and d.stat().st_uid==0 and not d.stat().st_mode & 0o022
                    and tuple(map(int,d.name.split('.')))>tuple(map(int,DEFAULT.split('.')))
                    and all((d/n).is_file() for n in ('app.py','sapl.py','launcher.py','central_link.py','terminal.css'))):
                result[d.name]=d
    return result


def start():
    assert os.geteuid()!=0
    builds=versoes()
    def read(name,default):
        p=STATE/name
        return p.read_text().strip() if p.is_file() else default
    stable=read('atual',DEFAULT)
    if stable not in builds:
        stable=DEFAULT
    version=read('proxima',stable)
    gravar('proxima','')
    if version not in builds:
        version=stable
    for v in dict.fromkeys((version,stable,DEFAULT)):
        ready=STATE/'pronto'
        ready.unlink(missing_ok=True)
        proc=subprocess.Popen([sys.executable,'-EBs',str(builds[v]/'app.py')],
                              cwd=builds[v],env=dict(os.environ,PLENARIO_VERSION=v))
        start_time=time.monotonic()
        while proc.poll() is None and time.monotonic()-start_time<25:
            if ready.exists() and time.monotonic()-start_time>=3:
                gravar('atual',v)
                return proc.wait()
            time.sleep(.25)
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
    return 1


if __name__=='__main__':
    sys.exit(start())
