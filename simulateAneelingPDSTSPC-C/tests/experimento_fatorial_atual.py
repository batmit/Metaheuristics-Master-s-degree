"""Ablacao fatorial pareada: regret-2 x B&B periodico, codigo atual."""
import csv
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from comparar_bb5 import validar

OUT = ROOT / 'resultados' / 'experimento_fatorial_atual_20261202'
EXE = ROOT / 'tmp' / 'benchmark_fatorial_atual.exe'
SEEDS = (11, 29, 47, 71, 101)
TREATMENTS = ((0, 0), (0, 1), (1, 0), (1, 1))  # regret-2, B&B periodico
SOURCES = ('SA.c', 'SA.h', 'cv.c', 'cv.h', 'lerInstancias.c',
           'lerInstancias.h', 'tests/benchmark_perturbacao.c',
           'tests/experimento_fatorial_atual.py', 'tests/comparar_bb5.py',
           'instances/pdstsp-c/referencias.csv')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if not EXE.is_file():
        raise FileNotFoundError(EXE)
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / 'execucoes.jsonl'
    if raw.exists():
        raise FileExistsError(f'Preservando lote existente: {raw}')
    refs = list(csv.DictReader(
        (ROOT / 'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig')))
    assert len(refs) == 60
    jobs = [(r, seed) for r in refs for seed in SEEDS]
    inputs = {}
    for ref in refs:
        name = ref['instance']
        group = 'small' if int(ref['customers']) <= 30 else 'large'
        for path in ((ROOT / 'instances/pdstsp-c' / group / (name + '.txt')),
                     (ROOT / 'instances/pdstsp-c' / group / ('tau_kj_' + name + '.txt'))):
            inputs[str(path.relative_to(ROOT))] = sha(path)
    provenance = {
        'design': '60 instancias x 5 sementes x 4 tratamentos; 30 s de parede '
                  'incluindo calibracao; parada natural permitida; ordem rotativa '
                  'por bloco; execucao sequencial; sem B&B final',
        'seeds': SEEDS, 'treatments': TREATMENTS,
        'platform': platform.platform(), 'processor': platform.processor(),
        'python': platform.python_version(),
        'gcc': subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0],
        'binary_sha256': sha(EXE),
        'source_sha256': {p: sha(ROOT / p) for p in SOURCES},
        'input_sha256': inputs,
    }
    (OUT / 'proveniencia.json').write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False), encoding='utf-8')
    with raw.open('w', encoding='utf-8') as stream:
        for index, (ref, seed) in enumerate(jobs):
            name = ref['instance']
            group = 'small' if int(ref['customers']) <= 30 else 'large'
            order = TREATMENTS[index % 4:] + TREATMENTS[:index % 4]
            for regret, bb in order:
                proc = subprocess.run(
                    [str(EXE), group, name, str(seed), str(8 if regret else 0),
                     '0', '0', str(bb)],
                    cwd=ROOT, capture_output=True, text=True, check=True, timeout=45)
                result = json.loads(proc.stdout)
                validar(group, name, result)
                trail = result['trilha']
                assert trail and abs(trail[-1][2] - result['makespan']) < 1e-7
                assert all(trail[i][2] <= trail[i-1][2] + 1e-7
                           for i in range(1, len(trail)))
                assert result['segundos'] <= 31
                assert not bb or result['bb_final_chamadas'] == 0
                assert regret or result['rr_chamadas'] == 0
                assert bb or result['bb_elite_chamadas'] == 0
                result.update(instancia=name, seed=seed, regret2=regret,
                              bb_periodico=bb, referencia=float(ref['ub_2025']),
                              validada=True)
                stream.write(json.dumps(result, ensure_ascii=False) + '\n')
                stream.flush()
            print(f'{index + 1}/{len(jobs)} {name} semente={seed}', flush=True)
    print('Concluido: 1200 certificados validados.', flush=True)


if __name__ == '__main__':
    main()
