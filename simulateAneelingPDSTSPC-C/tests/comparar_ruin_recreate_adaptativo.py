"""Teste pareado do ruin-and-recreate adaptativo contra o perfil regret-2."""
import csv
import hashlib
import json
import statistics as stats
import subprocess
from pathlib import Path
from comparar_bb5 import ROOT, validar

OUT = ROOT/'resultados/experimento_ruin_recreate_adaptativo_20261127'
INSTANCIAS = ['24-rc-c','67-c-c','99-rc-c','105-rc-e','126-r-c','144-rc-c','187-rc-e','200-r-e']
SEMENTES = [11,29,47]


def main():
    OUT.mkdir(exist_ok=False)
    exe=ROOT/'tmp/benchmark_ruin_recreate.exe'
    subprocess.run(['gcc','-O2','-std=c11','-Wall','-Wextra','-pedantic','-I.',
                    'tests/benchmark_perturbacao.c','SA.c','cv.c','lerInstancias.c',
                    '-lm','-o',str(exe)],cwd=ROOT,check=True)
    files=['SA.c','SA.h','cv.c','cv.h','tests/benchmark_perturbacao.c',
           'tests/comparar_ruin_recreate_adaptativo.py','tests/comparar_bb5.py']
    meta=dict(instancias=INSTANCIAS,sementes=SEMENTES,tratamentos={
        'atual':'modo 8, regret-2; parametros de producao',
        'ruin_recreate_adaptativo':'modo 10; escolha adaptativa greedy/regret-2; ate 6 ativacoes; '
        'gatilho apos 10 niveis sem melhora em T<=0.30*T0; 0.50 s por ativacao; teto total 30 s'},
        protocolo='pares por instancia/semente, ordem alternada, mesmo executavel e validacao externa',
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
        hash_binario=hashlib.sha256(exe.read_bytes()).hexdigest())
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    refs={r['instance']:float(r['ub_2025']) for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    rows=[]
    jobs=[(n,s) for n in INSTANCIAS for s in SEMENTES]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as raw:
        for i,(name,seed) in enumerate(jobs):
            variants=[('atual',8),('ruin_recreate_adaptativo',10)]
            if i%2: variants.reverse()
            group='small' if int(name.split('-')[0])<=30 else 'large'
            for label,mode in variants:
                proc=subprocess.run([str(exe),group,name,str(seed),str(mode)],cwd=ROOT,
                                    capture_output=True,text=True,check=True,timeout=90)
                r=json.loads(proc.stdout)
                validar(group,name,r)
                r.update(instancia=name,seed=seed,tratamento=label,referencia=refs[name],
                         gap=100*(r['makespan']/refs[name]-1),validada=True)
                assert r['terminou_por_tempo'] is False or r['segundos'] <= 30.1
                if mode==10:
                    assert r['tentativas']<=6
                    assert r['escolhas_greedy']+r['escolhas_regret2']==r['tentativas']
                rows.append(r);raw.write(json.dumps(r)+'\n');raw.flush()
            pair=rows[-2:]
            print(f'{i+1}/{len(jobs)} {name} seed={seed}: '
                  f'{[(r["tratamento"],r["makespan"],round(r["segundos"],2)) for r in pair]}',flush=True)
    fields=['instancia','seed','tratamento','makespan','referencia','gap','segundos','avaliacoes',
            'tentativas','perturbacoes','rr_kicks','escolhas_greedy','escolhas_regret2',
            'recompensas_greedy','recompensas_regret2','terminou_por_tempo','validada']
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    groups={v:{(r['instancia'],r['seed']):r for r in rows if r['tratamento']==v}
            for v in ['atual','ruin_recreate_adaptativo']}
    base,new=groups.values()
    summary={}
    for label,rs in groups.items():
        values=list(rs.values())
        summary[label]=dict(gap_medio=stats.mean(r['gap'] for r in values),
            gap_mediano=stats.median(r['gap'] for r in values),
            tempo_medio=stats.mean(r['segundos'] for r in values),
            avaliacoes_medias=stats.mean(r['avaliacoes'] for r in values),
            gaps_zero=sum(r['makespan']<=r['referencia']+1e-7 for r in values),
            execucoes_no_teto=sum(r['terminou_por_tempo'] for r in values))
    summary['comparacao_pareada']=dict(melhores=sum(new[k]['makespan']<base[k]['makespan']-1e-7 for k in base),
        iguais=sum(abs(new[k]['makespan']-base[k]['makespan'])<=1e-7 for k in base),
        piores=sum(new[k]['makespan']>base[k]['makespan']+1e-7 for k in base))
    per=[]
    for name in INSTANCIAS:
        ent={'instancia':name}
        for label,rs in groups.items():
            arr=[r for (n,_),r in rs.items() if n==name]
            ent[label+'_gap_medio']=stats.mean(r['gap'] for r in arr)
            ent[label+'_melhor']=min(r['makespan'] for r in arr)
        per.append(ent)
    summary['por_instancia']=per
    (OUT/'resumo.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__': main()
