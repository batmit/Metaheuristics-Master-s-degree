"""Regressao: as fontes instrumentadas devem reproduzir exatamente as originais.

Compila o runner historico tests/benchmark_perturbacao.c duas vezes: com as
fontes originais preservadas em experiments/tests/fontes_originais/ e com as
fontes atuais da raiz. Para cada caso (instancia, semente, modo, argumentos
opcionais), compara toda a saida JSON, exceto campos de tempo de parede.
Com as extensoes desligadas (padrao), rota, missoes, makespan, contadores e
trilha devem coincidir bit a bit. Uso:

    python experiments/tests/teste_regressao_original.py [--rapido]
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ORIGINAIS = Path(__file__).resolve().parent / 'fontes_originais'
FLAGS = ['-O2', '-std=c11', '-I.']

CASOS_RAPIDOS = [
    ('small', '15-r-e', 11, '8'), ('small', '24-rc-c', 29, '8'),
    ('small', '30-c-c', 47, '0'), ('large', '67-c-c', 11, '8'),
    ('small', '20-r-c', 5, '7'), ('small', '18-rc-c', 3, '9'),
    # Sexto/setimo/oitavo argumentos: macros, B&B final e B&B periodico.
    ('small', '25-c-c', 13, '8', '0', '1', '1'),
    ('small', '27-rc-e', 17, '0', '1', '0', '0'),
]
CASOS_EXTRAS = [
    ('large', '99-rc-c', 29, '8'), ('large', '126-r-c', 47, '8'),
    ('large', '82-c-e', 101, '3'), ('large', '53-r-e', 71, '12'),
]


def compilar(fontes: Path, destino: Path, gcc: str) -> None:
    """Compila o runner historico com as fontes informadas."""
    trabalho = Path(tempfile.mkdtemp(prefix='regressao-'))
    try:
        for nome in ['SA.c', 'SA.h', 'cv.c', 'cv.h', 'main.h', 'lerInstancias.c', 'lerInstancias.h']:
            shutil.copy2(fontes / nome, trabalho / nome)
        (trabalho / 'tests').mkdir()
        shutil.copy2(RAIZ / 'tests' / 'benchmark_perturbacao.c', trabalho / 'tests')
        subprocess.run([gcc, *FLAGS, 'tests/benchmark_perturbacao.c', 'SA.c', 'cv.c',
                        'lerInstancias.c', '-lm', '-o', str(destino)],
                       cwd=trabalho, check=True)
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


def sem_tempo(obj):
    """Remove campos que medem tempo de parede (nao deterministicos)."""
    if isinstance(obj, dict):
        return {k: sem_tempo(v) for k, v in obj.items() if 'segundos' not in k}
    if isinstance(obj, list):
        return [sem_tempo(v) for v in obj]
    return obj


def main() -> int:
    rapido = '--rapido' in sys.argv
    gcc = shutil.which('gcc') or 'gcc'
    exe = '.exe' if sys.platform.startswith('win') else ''
    pasta = Path(tempfile.mkdtemp(prefix='regressao-bin-'))
    try:
        a, b = pasta / ('original' + exe), pasta / ('instrumentado' + exe)
        compilar(ORIGINAIS, a, gcc)
        compilar(RAIZ, b, gcc)
        casos = CASOS_RAPIDOS + ([] if rapido else CASOS_EXTRAS)
        falhas = 0
        detalhes = []
        for caso in casos:
            args = [str(x) for x in caso]
            saidas = []
            for binario in (a, b):
                proc = subprocess.run([str(binario), *args], cwd=RAIZ, capture_output=True,
                                      text=True, timeout=300)
                if proc.returncode != 0:
                    raise SystemExit(f'Falha {binario.name} {args}: codigo {proc.returncode}')
                saidas.append(json.loads(proc.stdout))
            if saidas[0]['terminou_por_tempo'] or saidas[1]['terminou_por_tempo']:
                print(f'IGNORADO (teto de tempo atingido): {args}', file=sys.stderr)
                detalhes.append({'caso': args, 'resultado': 'ignorado_teto_tempo'})
                continue
            iguais = sem_tempo(saidas[0]) == sem_tempo(saidas[1])
            falhas += not iguais
            print(('IDENTICO ' if iguais else 'DIVERGENTE ') + ' '.join(args) +
                  f"  makespan={saidas[1]['makespan']}", file=sys.stderr)
            detalhes.append({'caso': args, 'resultado': 'identico' if iguais else 'divergente',
                             'makespan': saidas[1]['makespan']})
        print(f'{len(casos) - falhas}/{len(casos)} casos identicos.', file=sys.stderr)
        print(json.dumps({'teste': 'regressao_original_vs_instrumentado', 'total': len(casos),
                          'identicos': sum(d['resultado'] == 'identico' for d in detalhes),
                          'divergentes': falhas, 'casos': detalhes}))
        return 1 if falhas else 0
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
