"""Repete o perfil atual em 144-rc-c sem alterar recordes de producao."""
import collections
import csv
import hashlib
import json
import statistics
import subprocess
from comparar_bb5 import ROOT, validar


def main():
    out = ROOT / 'resultados/variacao_144_20261121'
    out.mkdir(parents=True, exist_ok=False)
    exe = ROOT / 'tmp/benchmark_variacao_144.exe'
    seeds = [11, 29, 47] + list(range(1001, 1018))
    files = ['SA.c', 'SA.h', 'cv.c', 'cv.h', 'main.h',
             'lerInstancias.c', 'lerInstancias.h',
             'tests/benchmark_perturbacao.c', 'tests/repetir_144.py']
    meta = dict(instancia='144-rc-c', modo=8, teto_segundos=30,
                sementes=seeds, execucao='sequencial',
                tempo='calibracao e busca; exclui leitura e construcao inicial',
                hashes={f: hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
                hash_binario=hashlib.sha256(exe.read_bytes()).hexdigest())
    (out/'proveniencia.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    rows = []
    with (out/'execucoes.jsonl').open('w', encoding='utf-8') as stream:
        for seed in seeds:
            proc = subprocess.run([str(exe), 'large', '144-rc-c', str(seed), '8'],
                                  cwd=ROOT, capture_output=True, text=True, check=True, timeout=60)
            r = json.loads(proc.stdout)
            validar('large', '144-rc-c', r)
            r.update(seed=seed, validada=True, gap_percentual=100*(r['makespan']/124-1))
            rows.append(r)
            stream.write(json.dumps(r)+'\n')
            stream.flush()
            print(f'{len(rows)}/20 seed={seed}: makespan={r["makespan"]}, gap={r["gap_percentual"]:.2f}%, tempo={r["segundos"]:.3f}s', flush=True)
    fields = ['seed', 'makespan', 'gap_percentual', 'caminhao', 'drone', 'segundos', 'avaliacoes', 'terminou_por_tempo', 'validada']
    with (out/'execucoes.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    values = [r['makespan'] for r in rows]
    summary = dict(execucoes=len(rows), minimo=min(values), maximo=max(values),
                   media=statistics.mean(values), mediana=statistics.median(values),
                   desvio_padrao_amostral=statistics.stdev(values),
                   frequencias=dict(sorted(collections.Counter(values).items())),
                   gap_medio=statistics.mean(r['gap_percentual'] for r in rows),
                   segundos_medios=statistics.mean(r['segundos'] for r in rows),
                   segundos_totais=sum(r['segundos'] for r in rows),
                   limite_tempo_atingido=sum(r['terminou_por_tempo'] for r in rows))
    (out/'resumo.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
