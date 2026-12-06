"""Analise pareada por instancia do experimento fatorial atual."""
import csv
import json
import random
import statistics as stats
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'resultados' / 'experimento_fatorial_atual_20261202'
SEEDS = (11, 29, 47, 71, 101)
CELLS = ((0, 0), (0, 1), (1, 0), (1, 1))


def mean(xs):
    return stats.mean(xs)


def ci(xs, iterations=20000):
    rng = random.Random(20261202)
    samples = [mean(rng.choices(xs, k=len(xs))) for _ in range(iterations)]
    samples.sort()
    return [samples[int(.025 * iterations)], samples[int(.975 * iterations)]]


def main():
    rows = [json.loads(line) for line in
            (OUT / 'execucoes.jsonl').open(encoding='utf-8')]
    refs = {r['instance']: r for r in csv.DictReader(
        (ROOT / 'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    names = sorted(refs)
    by_key = {(r['instancia'], r['seed'], r['regret2'], r['bb_periodico']): r
              for r in rows}
    assert len(rows) == 1200 and len(by_key) == 1200
    assert all(r['validada'] for r in rows)
    assert all((name, seed, regret, bb) in by_key
               for name in names for seed in SEEDS for regret, bb in CELLS)

    def gap(r):
        return 100 * (r['makespan'] / r['referencia'] - 1)

    def vals(name, seed, key):
        return {cell: key(by_key[(name, seed, *cell)]) for cell in CELLS}

    def contrast(v, label):
        if label == 'regret_sem_bb':
            return v[1, 0] - v[0, 0]
        if label == 'regret_com_bb':
            return v[1, 1] - v[0, 1]
        if label == 'bb_sem_regret':
            return v[0, 1] - v[0, 0]
        if label == 'bb_com_regret':
            return v[1, 1] - v[1, 0]
        if label == 'interacao':
            return (v[1, 1] - v[1, 0]) - (v[0, 1] - v[0, 0])
        raise ValueError(label)

    labels = ('regret_sem_bb', 'regret_com_bb', 'bb_sem_regret',
              'bb_com_regret', 'interacao')
    result = {'instances': len(names), 'seeds': list(SEEDS), 'runs': len(rows),
              'cells': {}, 'contrasts': {}, 'by_instance': {}}
    for cell in CELLS:
        subset = [by_key[(name, seed, *cell)] for name in names for seed in SEEDS]
        result['cells'][f'{cell[0]}{cell[1]}'] = {
            'gap_mean_percent': mean([gap(r) for r in subset]),
            'makespan_mean': mean([r['makespan'] for r in subset]),
            'runtime_mean_s': mean([r['segundos'] for r in subset]),
            'runtime_median_s': stats.median([r['segundos'] for r in subset]),
            'time_limit_stops': sum(r['terminou_por_tempo'] for r in subset),
            'rr_calls': sum(r['rr_chamadas'] for r in subset),
            'bb_calls': sum(r['bb_elite_chamadas'] for r in subset),
            'bb_direct_global_improvements': sum(r['bb_elite_globais'] for r in subset),
            'bb_nodes': sum(r['bb_elite_nos'] for r in subset),
        }
    for label in labels:
        per_instance_gap, per_instance_time, per_instance_makespan = [], [], []
        wins = ties = losses = 0
        for name in names:
            gd, td, md = [], [], []
            for seed in SEEDS:
                dv = contrast(vals(name, seed, lambda r: r['makespan']), label)
                gd.append(contrast(vals(name, seed, gap), label))
                td.append(contrast(vals(name, seed, lambda r: r['segundos']), label))
                md.append(dv)
                if label != 'interacao':
                    wins += dv < -1e-7
                    ties += abs(dv) <= 1e-7
                    losses += dv > 1e-7
            per_instance_gap.append(mean(gd))
            per_instance_time.append(mean(td))
            per_instance_makespan.append(mean(md))
            result['by_instance'].setdefault(name, {})[label] = {
                'gap_pp': mean(gd), 'makespan_min': mean(md), 'runtime_s': mean(td),
                'customers': int(refs[name]['customers'])}
        result['contrasts'][label] = {
            'gap_pp': mean(per_instance_gap),
            'gap_pp_ci95_cluster': ci(per_instance_gap),
            'makespan_min': mean(per_instance_makespan),
            'makespan_min_ci95_cluster': ci(per_instance_makespan),
            'runtime_s': mean(per_instance_time),
            'wins': wins, 'ties': ties, 'losses': losses,
            'instances_improved': sum(v < -1e-7 for v in per_instance_makespan),
            'instances_tied': sum(abs(v) <= 1e-7 for v in per_instance_makespan),
            'instances_worse': sum(v > 1e-7 for v in per_instance_makespan),
            'leave_one_out_gap_pp': [
                min(mean([v for j, v in enumerate(per_instance_gap) if j != i])
                    for i in range(len(names))),
                max(mean([v for j, v in enumerate(per_instance_gap) if j != i])
                    for i in range(len(names)))],
        }
    (OUT / 'resumo.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    with (OUT / 'por_instancia.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['instancia', 'clientes', 'contraste', 'gap_pp',
                         'makespan_min', 'tempo_s'])
        for name in names:
            for label in labels:
                r = result['by_instance'][name][label]
                writer.writerow([name, r['customers'], label, r['gap_pp'],
                                 r['makespan_min'], r['runtime_s']])
    print(json.dumps({'cells': result['cells'], 'contrasts': result['contrasts']},
                     indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
