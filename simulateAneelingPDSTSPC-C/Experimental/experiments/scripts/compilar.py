"""Compila o motor experimental e cria os lancadores em experiments/bin.

Uso: python experiments/scripts/compilar.py [--cc gcc] [--flags "-O2 ..."]
Funciona em Linux, macOS e Windows (MinGW-w64). Registra compilador, flags e
hashes em experiments/bin/build_info.json."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys

from comum import BIN, EXP, FONTES_ALGORITMO, FONTES_MOTOR, MOTOR, RAIZ, agora_iso, sha256_arquivo

FLAGS_PADRAO = ['-O2', '-std=c11', '-Wall', '-Wextra', '-pedantic']
CATEGORIAS = ['validacao', 'instancias', 'construtivos', 'calibracao', 'comparacao', 'branch_bound',
              'ablacao', 'vizinhancas', 'convergencia', 'sensibilidade']


def lancadores() -> list[str]:
    """Cria executar_experimentos e exp_<categoria> (sh e .cmd)."""
    criados = []
    alvos = {'executar_experimentos': ''}
    for c in CATEGORIAS:
        alvos[f'exp_{c}'] = f' --only {c}'
    alvos['exp_estatistica'] = ' --consolidate-only'
    for nome, extra in alvos.items():
        sh = BIN / nome
        sh.write_text('#!/bin/sh\n# Lancador gerado por compilar.py\nDIR="$(cd "$(dirname "$0")" && pwd)"\n'
                      'PY="${PYTHON:-$(command -v python3 || command -v python)}"\n'
                      f'exec "$PY" "$DIR/../scripts/executar_experimentos.py"{extra} "$@"\n', encoding='utf-8')
        sh.chmod(sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        cmd = BIN / f'{nome}.cmd'
        cmd.write_text('@echo off\r\nREM Lancador gerado por compilar.py\r\n'
                       f'python "%~dp0..\\scripts\\executar_experimentos.py"{extra} %*\r\n', encoding='utf-8')
        criados += [sh.name, cmd.name]
    return criados


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cc', default=os.environ.get('CC', 'gcc'))
    ap.add_argument('--flags', default=None, help='flags de compilacao (padrao: %s)' % ' '.join(FLAGS_PADRAO))
    args = ap.parse_args()
    cc = shutil.which(args.cc)
    if not cc:
        print(f'Compilador {args.cc} nao encontrado no PATH.', file=sys.stderr)
        return 2
    flags = args.flags.split() if args.flags else FLAGS_PADRAO
    BIN.mkdir(parents=True, exist_ok=True)
    fontes_c = ['experiments/src/pdstspc_exp.c', 'experiments/src/exp_util.c', 'experiments/src/exp_validador.c',
                'SA.c', 'cv.c', 'lerInstancias.c']
    comando = [cc, *flags, '-I.', '-Iexperiments/include', *fontes_c, '-lm', '-o', str(MOTOR)]
    print('Compilando:', ' '.join(comando))
    proc = subprocess.run(comando, cwd=RAIZ, capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    if proc.returncode != 0:
        print('Falha na compilacao.', file=sys.stderr)
        return proc.returncode
    versao = subprocess.run([cc, '--version'], capture_output=True, text=True).stdout.splitlines()
    info = {
        'compilado_em': agora_iso(),
        'compilador': cc, 'versao_compilador': versao[0] if versao else None,
        'flags': flags, 'comando': ' '.join(comando[:-2] + ['-o', MOTOR.name]),
        'avisos_compilacao': [l for l in proc.stderr.splitlines() if 'warning' in l],
        'fontes': {f: sha256_arquivo(RAIZ / f) for f in FONTES_ALGORITMO + FONTES_MOTOR},
        'binario': MOTOR.name, 'sha256_binario': sha256_arquivo(MOTOR),
    }
    (BIN / 'build_info.json').write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding='utf-8')
    criados = lancadores()
    print(f'Motor: {MOTOR}')
    print(f'Lancadores: {len(criados)} arquivos em {BIN}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, str(EXP / 'scripts'))
    sys.exit(main())
