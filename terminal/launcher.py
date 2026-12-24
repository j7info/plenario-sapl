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
DEFAULT='1.2.0'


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
