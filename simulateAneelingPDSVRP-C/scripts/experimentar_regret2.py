"""Remocao e reparo: base, greedy e regret-2; sementes pareadas e validacao independente."""
import argparse
import concurrent.futures
import csv
import json
import os
from pathlib import Path
import statistics
import subprocess
import threading
import time

from executar_benchmark import ROOT, catalogo, validar, dados_instancia


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=float, default=2)
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--output', type=Path, default=ROOT/'output/experimento_regret2')
    parser.add_argument('--summarize', action='store_true', help='Recalcular tabelas a partir de runs.jsonl completo')
    args = parser.parse_args()
    if args.seconds <= 0 or args.repetitions < 1 or args.workers < 1:
        parser.error('Limites devem ser positivos')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.summarize:
        rows = [r for r in catalogo() if not int(r['proven'])]
        runs = [json.loads(line) for line in (out/'runs.jsonl').read_text(encoding='utf-8').splitlines()]
        expected={(r['instance'],int(r['trucks']),rep+1,mode) for r in rows
                  for rep in range(args.repetitions) for mode in ('base','greedy','regret2')}
        actual={(r['instance'],r['trucks'],r['repetition'],r['metric']) for r in runs}
        if actual != expected or len(runs)!=len(expected):
            raise RuntimeError('Registro incompleto ou duplicado; aguarde o termino do experimento')
    else:
        binaries = {}
        for mode, metric in enumerate(('base', 'greedy', 'regret2')):
            binary = out/(metric + ('.exe' if os.name == 'nt' else ''))
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Wpedantic', '-Werror', '-O2',
                            f'-DSA_REGRET_MODE={mode}', 'main.c', 'lerInstancias.c', 'cv.c',
                            'drone_bb.c', 'SA.c', '-o', os.path.relpath(binary, ROOT), '-lm'], cwd=ROOT, check=True)
            binaries[metric] = binary
        for name in ('main.c','main.h','cv.c','cv.h','SA.c','SA.h','drone_bb.c','lerInstancias.c','lerInstancias.h'):
            (out/name).write_bytes((ROOT/name).read_bytes())
        rows = [r for r in catalogo() if not int(r['proven'])]
        # Pre-carrega dados: o validador independente nao depende da matriz do C.
        for row in rows:
            dados_instancia(row['instance'])
        tasks = [(r, repetition, metric) for r in rows for repetition in range(args.repetitions)
                 for metric in binaries]

        def run(task):
            row, repetition, metric = task
            name, trucks = row['instance'], int(row['trucks'])
            seed = (42 + int(name.split('-')[0])*10 + trucks + repetition*1000003) % 2**32
            command = [str(binaries[metric]), f'instances/benchmark/large/{name}.txt',
                       f'instances/drone_times/tau_kj_{name}.txt', str(trucks), str(seed)]
            started = time.perf_counter()
            best, count = None, 0
            timed_out = threading.Event()
            with subprocess.Popen(command, cwd=ROOT, env=dict(os.environ, PDSVRP_WORKER='1'),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
                def stop():
                    if process.poll() is None:
                        timed_out.set()
                        process.kill()
                timer = threading.Timer(args.seconds, stop)
                timer.start()
                try:
                    for line in process.stdout:
                        if line.startswith('CHECKPOINT '):
                            cert = json.loads(line[len('CHECKPOINT '):])
                            validar(cert, name, trucks)
                            count += 1
                            if best is None or cert['makespan'] < best['makespan']:
                                best = cert
                    process.wait()
                    error = process.stderr.read()
                finally:
                    timer.cancel()
                    timer.join()
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            if best is None or (process.returncode and not timed_out.is_set()):
                raise RuntimeError(f'{name}/{trucks}/{metric}: {error}; checkpoints={count}')
            return dict(instance=name, trucks=trucks, metric=metric, seed=seed,
                        repetition=repetition+1, seconds=time.perf_counter()-started,
                        status='timeout' if timed_out.is_set() else 'completed',
                        checkpoints=count, best=best)

        runs = []
        with (out/'runs.jsonl').open('w', encoding='utf-8') as log:
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
                for result in pool.map(run, tasks):
                    runs.append(result)
                    log.write(json.dumps(result, allow_nan=False)+'\n')
                    log.flush()
                    if len(runs) % 40 == 0:
                        print(f'{len(runs)}/{len(tasks)} execucoes validadas', flush=True)
    comparison = []
    for row in rows:
        name, trucks = row['instance'], int(row['trucks'])
        for repetition in range(args.repetitions):
            group = {r['metric']: r['best']['makespan'] for r in runs
                     if r['instance']==name and r['trucks']==trucks and r['repetition']==repetition+1}
            comparison.append(dict(instance=name, trucks=trucks, repetition=repetition+1, **group))
    with (out/'comparison.csv').open('w', newline='', encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(comparison[0]));writer.writeheader();writer.writerows(comparison)
    summary=dict(configurations=len(rows), runs=len(runs), repetitions=args.repetitions,
                 seconds_per_run=args.seconds, workers=args.workers, checkpoints=sum(r['checkpoints'] for r in runs))
    for mode in ('greedy','regret2'):
        for control in (('base',) if mode=='greedy' else ('base','greedy')):
            summary[mode+'_vs_'+control]=dict(
                wins=sum(r[mode]<r[control]-1e-7 for r in comparison),
                ties=sum(abs(r[mode]-r[control])<=1e-7 for r in comparison),
                losses=sum(r[mode]>r[control]+1e-7 for r in comparison),
                mean_reduction_pct=statistics.mean(100*(r[control]-r[mode])/r[control] for r in comparison))
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    report = ['# Remocao e regret-2 no PDSVRP-C', '',
              'Data: 22/11/2026. Tempos em minutos; menor makespan e melhor.', '',
              f"{len(rows)} configuracoes grandes, {args.repetitions} sementes, {args.seconds:g} segundos por execucao e {args.workers} workers.",
              'Sementes pareadas: (42 + 10*n + S + 1000003*repeticao) modulo 2^32.', '',
              'Base: SA atual. Greedy e regret-2: substituem uma tentativa apos 500 tentativas sem melhora global, '
              'removendo de 5% a 15% dos clientes da solucao atual. Selecao equiprovavel: aleatoria, '
              'proximidade Manhattan ou contribuicao (economia de arestas; carga k*t/frota para drones). '
              'Aceitacao por Metropolis; calibracao e BB iguais entre versoes.', '',
              'Adaptado de reconstruirParcialRegretCV do projeto irmao PDSTSP-C. '
              'Regret = diferenca entre a melhor insercao em qualquer rota de caminhao e a melhor missao drone '
              'entre todos os k viaveis. Clientes sem alternativa drone tem prioridade. '
              'O controle greedy usa ordem aleatoria e as mesmas alternativas. '
              'Diferencas desta adaptacao: varias rotas, desempates deterministas e sem polimento 2-opt adicional no reparo.', '',
              'Cada checkpoint foi validado integralmente em C e independentemente em Python. '
              'O executavel principal e results/best.json foram preservados.', '',
              '| Comparacao por configuracao/semente | Vitorias | Empates | Derrotas | Reducao media |',
              '| --- | ---: | ---: | ---: | ---: |']
    for label in ('greedy_vs_base','regret2_vs_base','regret2_vs_greedy'):
        v=summary[label]
        report.append(f"| {label} | {v['wins']} | {v['ties']} | {v['losses']} | {v['mean_reduction_pct']:.3f}% |")
    report += ['', f"Checkpoints validados: {summary['checkpoints']}.", '',
               'Reducao positiva favorece a primeira versao. Media aritmetica dos percentuais por '
               'configuracao/semente. Orcamento curto, concorrencia e ausencia de teste estatistico '
               'limitam a conclusao; este ensaio nao demonstra superioridade geral nem otimo. '
               'Os perfis permanecem experimentais (SA_REGRET_MODE=0/1/2); padrao 0.', '',
               'Reproducao: `python scripts/experimentar_regret2.py --seconds 2 --repetitions 3 --workers 4`.',
               'Artefatos: runs.jsonl com certificados, comparison.csv, summary.json e copias dos fontes.']
    (out/'relatorio.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__':
    main()
