"""Triagem e confirmacao isoladas de remocao/reinsercao no PDSVRP-C."""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import threading
import time
from executar_benchmark import ROOT, catalogo, validar, dados_instancia

# modo SA, remocao, reparo. Controles sao recompilados no mesmo ensaio.
PROFILES = {
    'base': (0, -2, 0), 'mista_greedy': (1, -1, 0),
    'aleatoria_greedy': (1, 0, 0), 'proximidade_greedy': (1, 1, 0),
    'contribuicao_greedy': (1, 2, 0), 'critica_greedy': (1, 3, 0),
    'segmento_greedy': (1, 4, 0), 'critica_global': (1, 3, 2),
    'critica_regret2_rotas': (1, 3, 3), 'critica_regret3_rotas': (1, 3, 4),
    'critica_ruido': (1, 3, 5),
}
SOURCES = ('main.c','main.h','cv.c','cv.h','SA.c','SA.h','drone_bb.c','lerInstancias.c','lerInstancias.h')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def summary(runs, manifest, out):
    modes=manifest['variants']; rows=manifest['configurations']; reps=manifest['repetitions']
    expected={(r['instance'],r['trucks'],rep+1,m) for r in rows for rep in range(reps) for m in modes}
    actual={(r['instance'],r['trucks'],r['repetition'],r['variant']) for r in runs}
    if expected!=actual or len(runs)!=len(expected):
        raise RuntimeError(f'Ensaio incompleto/duplicado: {len(runs)} de {len(expected)}')
    # Revalidar inclusive os certificados recuperados de disco.
    for r in runs:
        validar(r['best'],r['instance'],r['trucks'])
        if r['seed'] != (manifest['seed_base']+10*int(r['instance'].split('-')[0])+r['trucks']+(r['repetition']-1)*1000003)%2**32:
            raise RuntimeError('Semente inconsistente')
    paired=[]
    for row in rows:
        for rep in range(1,reps+1):
            g={r['variant']:r['best']['makespan'] for r in runs if r['instance']==row['instance'] and r['trucks']==row['trucks'] and r['repetition']==rep}
            paired.append(dict(instance=row['instance'],trucks=row['trucks'],repetition=rep,**g))
    with (out/'comparison.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(paired[0]));writer.writeheader();writer.writerows(paired)
    comparisons={}
    for mode in modes:
        comparisons[mode]={}
        for control in ('base','mista_greedy'):
            if mode==control or control not in modes: continue
            diffs=[100*(r[control]-r[mode])/r[control] for r in paired]
            wins=sum(r[mode]<r[control]-1e-7 for r in paired)
            losses=sum(r[mode]>r[control]+1e-7 for r in paired)
            decisive=wins+losses
            # Teste bilateral de sinais: efeito descritivo; sem correcao multipla.
            p=min(1.,2*sum(math.comb(decisive,k) for k in range(min(wins,losses)+1))/2**decisive) if decisive else 1.
            comparisons[mode][control]=dict(wins=wins,ties=len(paired)-wins-losses,losses=losses,
                mean_reduction_pct=statistics.mean(diffs),median_reduction_pct=statistics.median(diffs),sign_test_p=p)
    metrics={}
    for mode in modes:
        g=[r for r in runs if r['variant']==mode]
        metrics[mode]=dict(completed=sum(r['status']=='completed' for r in g),
            runs_with_repairs=sum(r['repairs']>0 for r in g),repairs=sum(r['repairs'] for r in g),
            improving_repairs=sum(r['improving_repairs'] for r in g),removed=sum(r['removed'] for r in g),
            checkpoints=sum(r['checkpoints'] for r in g),mean_seconds=statistics.mean(r['seconds'] for r in g))
    candidates=[m for m in modes if m not in ('base','mista_greedy')]
    winner=max(candidates,key=lambda m:(comparisons[m]['mista_greedy']['mean_reduction_pct'],comparisons[m]['mista_greedy']['wins']-comparisons[m]['mista_greedy']['losses'])) if candidates else None
    result=dict(runs=len(runs),configurations=len(rows),pairs=len(paired),repetitions=reps,seconds_per_run=manifest['seconds'],
                checkpoints=sum(r['checkpoints'] for r in runs),comparisons=comparisons,metrics=metrics,selected=winner)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    report=['# Remocao e reinsercao: '+manifest['phase'],'',
        f"{len(rows)} configuracoes; {reps} sementes; {manifest['seconds']:g}s por execucao; {manifest['workers']} workers.",
        f"Semente base {manifest['seed_base']}; semente efetiva = base + 10*n + S + 1000003*repeticao, modulo 2^32.",
        '', 'Todos os perfis usam os mesmos dados Manhattan e tempos oficiais dos drones, calibracao e BB. '
        'Apos 500 tentativas sem melhora global, o reparo substitui uma tentativa local da solucao atual, '
        'remove ceil(fracao*(n-1)) clientes (fracao uniforme 5%-15%) e passa por Metropolis com o custo real.', '',
        'Remocoes: aleatoria uniforme sem reposicao; proximidade ao cliente ancora; contribuicao por economia '
        'de arestas/carga minima k*t/frota; critica prioriza a rota mais longa ou missoes drone quando drones '
        'dominam; segmento retira clientes consecutivos de uma rota sorteada (ordem ciclica), '
        'completando por contribuicao se necessario. Contribuicoes sao medidas no estado anterior a remocao.', '',
        'Reparos: greedy usa clientes em ordem aleatoria e melhor insercao; global escolhe o cliente de menor '
        'makespan resultante a cada passo; regret-2/3 usa melhores custos por rota de caminhao e um recurso '
        'drone (melhor k), somando c_i-c_1; ruido adiciona uniforme +/-5% do makespan anterior somente '
        'ao ranqueamento das insercoes. Todos os k viaveis e todas as posicoes de caminhao sao considerados. '
        'Nao ha polimento extra nem adaptacao dos pesos (nao e ALNS completo).', '',
        '| Variante | Controle | Vitorias | Empates | Derrotas | Reducao media |',
        '| --- | --- | ---: | ---: | ---: | ---: |']
    for mode,controls in comparisons.items():
        for control,v in controls.items():
            report.append(f"| {mode} | {control} | {v['wins']} | {v['ties']} | {v['losses']} | {v['mean_reduction_pct']:.3f}% |")
    report+=['','Reducao positiva favorece a variante. Medias aritmeticas por configuracao/semente. '
        'Tempo inclui carga e calibracao; custo dos reparos entra no orcamento. As contagens REPAIR incluem '
        'somente reparos concluidos antes do corte e melhorias relativas ao estado atual, nao necessariamente '
        'ao melhor global. Resultados curtos nao estabelecem superioridade geral. Teste de sinais descritivo '
        'em summary.json, sem correcao para selecao/multiplas comparacoes; configuracoes e sementes nao sao '
        'amostras necessariamente independentes.', '',
        'Selecao por maior reducao media contra mista_greedy na triagem. A confirmacao usa novas sementes, '
        'todas as 120 configuracoes grandes e orcamento maior; inclui configuracoes vistas na triagem, '
        'portanto nao e validacao independente de instancias.', '',
        'Cada checkpoint foi conferido integralmente em C e recalculado em Python. '
        'O resumo revalida todos os melhores certificados. results/best.json e o executavel principal sao preservados.', '',
        'Artefatos: manifest.json (parametros e hashes), fontes/, runs.jsonl (certificados), comparison.csv e summary.json.', '',
        'Referencias metodologicas: [Ropke e Pisinger, 2006](https://doi.org/10.1287/trsc.1050.0135); '
        '[Hemmelmayr et al., 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3587400/). '
        'Os operadores sao adaptacoes para PDSVRP-C e nao reproducoes integrais desses algoritmos.']
    report+=['','| Variante | Execucoes com reparo | Reparos concluidos | Reparos que melhoraram estado atual |',
             '| --- | ---: | ---: | ---: |']
    for mode,v in metrics.items(): report.append(f"| {mode} | {v['runs_with_repairs']} | {v['repairs']} | {v['improving_repairs']} |")
    (out/'relatorio.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('screen','confirm'),default='screen')
    parser.add_argument('--seconds',type=float,default=2)
    parser.add_argument('--repetitions',type=int,default=2)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--seed-base',type=int,default=42)
    parser.add_argument('--variants',default=','.join(PROFILES))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--summarize',action='store_true')
    args=parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds<=0 or args.repetitions<1 or args.workers<1:
        parser.error('Limites devem ser positivos e finitos')
    modes=args.variants.split(',')
    if len(set(modes))!=len(modes) or any(m not in PROFILES for m in modes) or not {'base','mista_greedy'}.issubset(modes):
        parser.error('Variantes invalidas; inclua base e mista_greedy')
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    if args.summarize:
        manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
        runs=[json.loads(s) for s in (out/'runs.jsonl').read_text(encoding='utf-8').splitlines()]
        return summary(runs,manifest,out)
    rows=[dict(instance=r['instance'],trucks=int(r['trucks'])) for r in catalogo() if not int(r['proven'])]
    if args.phase=='screen':
        names=sorted({r['instance'] for r in rows},key=lambda n:(int(n.split('-')[0]),n))
        selected={names[round(i*(len(names)-1)/7)] for i in range(8)}
        rows=[r for r in rows if r['instance'] in selected and r['trucks'] in (2,5)]
    hashes={n:digest(ROOT/n) for n in SOURCES}
    hashes['scripts/experimentar_lns.py']=digest(Path(__file__))
    manifest=dict(phase=args.phase,seconds=args.seconds,repetitions=args.repetitions,workers=args.workers,
                  seed_base=args.seed_base,variants=modes,configurations=rows,sha256=hashes,
                  profiles={m:PROFILES[m] for m in modes})
    # JSON normaliza tuplas do manifesto para possibilitar retomada exata.
    manifest=json.loads(json.dumps(manifest))
    file=out/'manifest.json'
    if file.exists():
        previous=json.loads(file.read_text(encoding='utf-8'))
        if not args.resume or previous!=manifest: raise RuntimeError('Destino ja existe; use --resume com fontes/parametros identicos ou outro --output')
    else:
        file.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    source=out/'fontes';source.mkdir(exist_ok=True)
    for n in SOURCES: (source/n).write_bytes((ROOT/n).read_bytes())
    (source/'experimentar_lns.py').write_bytes(Path(__file__).read_bytes())
    binaries={}
    for mode in modes:
        sa,rm,rp=PROFILES[mode]
        binary=out/(mode+('.exe' if os.name=='nt' else ''))
        command=['gcc','-std=c11','-Wall','-Wextra','-Wpedantic','-Werror','-O2',
                 f'-DSA_REGRET_MODE={sa}',f'-DSA_LNS_REMOVAL={rm}',f'-DSA_LNS_REPAIR={rp}','-DSA_LNS_TRACE=1']
        command += [os.path.relpath(source/n,ROOT) for n in SOURCES if n.endswith('.c')]
        subprocess.run([*command,'-o',os.path.relpath(binary,ROOT),'-lm'],cwd=ROOT,check=True)
        binaries[mode]=binary
    for r in rows: dados_instancia(r['instance'])
    logpath=out/'runs.jsonl'
    runs=[json.loads(s) for s in logpath.read_text(encoding='utf-8').splitlines()] if args.resume and logpath.exists() else []
    done={(r['instance'],r['trucks'],r['repetition'],r['variant']) for r in runs}
    tasks=[(row,rep,mode) for row in rows for rep in range(args.repetitions) for mode in modes
           if (row['instance'],row['trucks'],rep+1,mode) not in done]
    def run(task):
        row,rep,mode=task;name=row['instance'];trucks=row['trucks']
        seed=(args.seed_base+10*int(name.split('-')[0])+trucks+rep*1000003)%2**32
        cmd=[str(binaries[mode]),f'instances/benchmark/large/{name}.txt',f'instances/drone_times/tau_kj_{name}.txt',str(trucks),str(seed)]
        best=None;count=repairs=improving=removed=0;expired=threading.Event()
        started=time.perf_counter()
        with subprocess.Popen(cmd,cwd=ROOT,env=dict(os.environ,PDSVRP_WORKER='1'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as proc:
            def stop():
                if proc.poll() is None: expired.set();proc.kill()
            timer=threading.Timer(args.seconds,stop);timer.start()
            try:
                for line in proc.stdout:
                    if line.startswith('CHECKPOINT '):
                        cert=json.loads(line[11:]);validar(cert,name,trucks);count+=1
                        if best is None or cert['makespan']<best['makespan']:best=cert
                    elif line.startswith('REPAIR '):
                        fields=line.split()
                        if len(fields)!=5 or fields[1]!='1':raise RuntimeError('Falha no reparo: '+line)
                        repairs+=1;removed+=int(fields[2]);improving+=float(fields[4])<float(fields[3])-1e-7
                proc.wait();error=proc.stderr.read()
            finally:
                timer.cancel();timer.join()
                if proc.poll() is None:proc.kill()
                proc.wait()
        if best is None or (proc.returncode and not expired.is_set()):raise RuntimeError(f'{name}/{trucks}/{mode}: {error}; checkpoints={count}')
        return dict(instance=name,trucks=trucks,variant=mode,repetition=rep+1,seed=seed,
                    seconds=time.perf_counter()-started,status='timeout' if expired.is_set() else 'completed',
                    repairs=repairs,improving_repairs=improving,removed=removed,checkpoints=count,best=best)
    with logpath.open('a' if args.resume else 'w',encoding='utf-8') as log:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for result in pool.map(run,tasks):
                runs.append(result);log.write(json.dumps(result,allow_nan=False)+'\n');log.flush()
                if len(runs)%32==0:print(f'{len(runs)}/{len(rows)*args.repetitions*len(modes)} validadas',flush=True)
    summary(runs,manifest,out)

if __name__=='__main__':main()
