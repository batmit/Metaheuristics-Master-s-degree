"""Ablação pareada do B&B periódico da elite no código ativo."""
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from comparar_bb5 import validar

OUT = ROOT / 'resultados' / 'experimento_bb_outubro_20261201'
EXE = ROOT / 'tmp' / 'benchmark_outubro.exe'
NOMES = ('18-r-e', '24-rc-c', '30-c-c', '67-c-c', '99-rc-c', '105-rc-e',
         '126-r-c', '144-rc-c', '154-c-c', '165-r-c', '181-r-e', '200-r-e')
SEMENTES = (11, 29)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    refs = {r['instance']: r for r in csv.DictReader(
        (ROOT / 'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    linhas = []
    with (OUT / 'execucoes.jsonl').open('w', encoding='utf-8') as f:
        for indice, (nome, seed) in enumerate((n, s) for n in NOMES for s in SEMENTES):
            grupo = 'small' if int(refs[nome]['customers']) <= 30 else 'large'
            for variante in ((0, 1) if indice % 2 == 0 else (1, 0)):
                proc = subprocess.run([str(EXE), grupo, nome, str(seed), '8', '0', '0', str(variante)],
                                      cwd=ROOT, capture_output=True, text=True, check=True, timeout=40)
                r = json.loads(proc.stdout)
                validar(grupo, nome, r)
                assert r['segundos'] <= 31
                assert all(r['trilha'][j][2] <= r['trilha'][j-1][2] + 1e-7
                           for j in range(1, len(r['trilha'])))
                r.update(instancia=nome, semente=seed, variante=variante,
                         referencia=float(refs[nome]['ub_2025']), validada=True)
                linhas.append(r)
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
                f.flush()
            print(f'{indice+1}/{len(NOMES)*len(SEMENTES)} {nome} semente={seed}', flush=True)
    pares = {(r['instancia'], r['semente']): r for r in linhas if r['variante'] == 0}
    tratamento = {(r['instancia'], r['semente']): r for r in linhas if r['variante'] == 1}
    resumo = dict(pares=len(pares), melhores=0, iguais=0, piores=0)
    for chave, a in pares.items():
        b = tratamento[chave]
        delta = b['makespan'] - a['makespan']
        resumo['melhores' if delta < -1e-7 else 'piores' if delta > 1e-7 else 'iguais'] += 1
    for nome, grupo in [('sem_bb', pares), ('bb_periodico', tratamento)]:
        rs = list(grupo.values())
        resumo[nome] = dict(gap_medio=statistics.mean(100*(r['makespan']/r['referencia']-1) for r in rs),
                            segundos_medios=statistics.mean(r['segundos'] for r in rs),
                            avaliacoes_medias=statistics.mean(r['avaliacoes'] for r in rs),
                            gatilhos=sum(r['bb_elite_gatilhos'] for r in rs),
                            chamadas=sum(r['bb_elite_chamadas'] for r in rs),
                            reutilizacoes=sum(r['bb_elite_reutilizacoes'] for r in rs),
                            nos=sum(r['bb_elite_nos'] for r in rs),
                            melhorias_globais=sum(r['bb_elite_globais'] for r in rs),
                            segundos_bb=sum(r['bb_elite_segundos'] for r in rs))
    (OUT / 'resumo.json').write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding='utf-8')
    arquivos = ['SA.c', 'SA.h', 'cv.c', 'cv.h', 'tests/benchmark_perturbacao.c',
                'tests/experimento_bb_outubro.py']
    meta = dict(plataforma=platform.platform(), python=platform.python_version(),
                gcc=subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0],
                hashes={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in arquivos},
                executavel_sha256=hashlib.sha256(EXE.read_bytes()).hexdigest(),
                protocolo='12 instancias x 2 sementes x 2 tratamentos; 30 s maximo com parada natural; '
                          'ordem alternada; modo regret-2; B&B final desligado; somente B&B periodico varia; '
                          '5 niveis sem melhora, 10000 nos por chamada; validacao independente')
    (OUT / 'proveniencia.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(resumo, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
