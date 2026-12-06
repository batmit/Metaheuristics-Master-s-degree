"""Compila todos os modulos C no ambiente atual, sem iniciar o algoritmo."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('main.c', 'lerInstancias.c', 'cv.c', 'drone_bb.c', 'SA.c')


def main():
    """Gera ELF no Linux/WSL e PE no Windows; apresenta erros reais do GCC."""
    compiler = shutil.which('gcc')
    if not compiler:
        raise SystemExit('GCC nao encontrado no PATH do ambiente atual.')
    target = ROOT/('pdsvrp_sa.exe' if os.name == 'nt' else 'pdsvrp_sa')
    # Verifica o destino do compilador: no WSL, um GCC Windows nao gera ELF.
    machine = subprocess.run([compiler, '-dumpmachine'], check=True,
                             capture_output=True, text=True).stdout.strip().lower()
    windows = any(tag in machine for tag in ('mingw', 'windows', 'cygwin'))
    if (os.name == 'nt') != windows:
        raise SystemExit(f'GCC {machine} nao corresponde ao ambiente atual. '
                         'Use GCC Linux no WSL ou MinGW GCC no Windows.')
    print('Compilando todos os modulos C...', flush=True)
    # O linker pode truncar/apagar seu destino antes de falhar (Windows/OneDrive).
    # Compila separado e so substitui o executavel publico depois do sucesso.
    with tempfile.TemporaryDirectory(prefix='.build-', dir=ROOT) as directory:
        temporary = Path(directory)/target.name
        command = [compiler, '-std=c11', '-Wall', '-Wextra', '-Wpedantic', '-Werror', '-O2',
                   *SOURCES, '-o', os.path.relpath(temporary, ROOT), '-lm']
        result = subprocess.run(command, cwd=ROOT)
        if result.returncode:
            raise SystemExit(result.returncode)
        for attempt in range(8):
            try:
                temporary.replace(target)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(min(.05*2**attempt, .8))
    print(f'Compilado: {target}')
    print('Para testar: .\\pdsvrp_sa.exe --list' if os.name == 'nt'
          else 'Para testar: ./pdsvrp_sa --list')


if __name__ == '__main__':
    main()
