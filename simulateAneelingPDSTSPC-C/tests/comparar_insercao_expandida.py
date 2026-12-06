"""Compara regret-2 atual com insercao drone exaustiva para reparos pequenos."""
import csv
import hashlib
import json
import statistics as stats
import subprocess
from pathlib import Path
from comparar_bb5 import ROOT, validar

OUT=ROOT/'resultados/experimento_insercao_expandida_20261127'
INSTANCIAS=['24-rc-c','67-c-c','99-rc-c','105-rc-e','126-r-c','144-rc-c','187-rc-e','200-r-e']
SEMENTES=[11,29,47]


def main():
    OUT.mkdir(exist_ok=False)
    exe=ROOT/'tmp/benchmark_insercao_expandida.exe'
    subprocess.run(['gcc','-O2','-std=c11','-Wall','-Wextra','-pedantic','-I.',
                    'tests/benchmark_perturbacao.c','SA.c','cv.c','lerInstancias.c',
                    '-lm','-o',str(exe)],cwd=ROOT,check=True)
    files=['SA.c','SA.h','cv.c','cv.h','tests/benchmark_perturbacao.c',
           'tests/comparar_insercao_expandida.py','tests/comparar_bb5.py']
    meta=dict(instancias=INSTANCIAS,sementes=SEMENTES,tratamentos={
        'atual':'modo 8; regret-2; remocao e reparo atuais',
        'insercao_expandida':'modo 11; mesma selecao de remocao; alvo removido limitado a 5; '
        'regret-2 testa todos os slots de drones e quantidades viaveis'},
        parametros_comuns='perfil atual; maximo 2 ativacoes; gatilho 20 niveis sem melhora e T<=0.15*T0; ate 1 s por ativacao; teto total 30 s',
        protocolo='24 pares; sementes pareadas; ordem alternada; validacao externa',
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
        hash_binario=hashlib.sha256(exe.read_bytes()).hexdigest())
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    refs={r['instance']:float(r['ub_2025']) for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    rows=[];jobs=[(n,s) for n in INSTANCIAS for s in SEMENTES]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as raw:
        for i,(name,seed) in enumerate(jobs):
            treatments=[('atual',8),('insercao_expandida',11)]
            if i%2: treatments.reverse()
            group='small' if int(name.split('-')[0])<=30 else 'large'
            for label,mode in treatments:
                proc=subprocess.run([str(exe),group,name,str(seed),str(mode)],cwd=ROOT,
                                    capture_output=True,text=True,check=True,timeout=90)
                r=json.loads(proc.stdout);validar(group,name,r)
                r.update(instancia=name,seed=seed,tratamento=label,referencia=refs[name],
                         gap=100*(r['makespan']/refs[name]-1),validada=True)
                if mode==11:
                    assert r['rr_removidos_c']+r['rr_removidos_d']<=15*r['tentativas']
                rows.append(r);raw.write(json.dumps(r)+'\n');raw.flush()
            pair=rows[-2:]
            print(f'{i+1}/24 {name} seed={seed}: '+
                  str([(r['tratamento'],r['makespan'],round(r['segundos'],2),r['rr_avaliacoes']) for r in pair]),flush=True)
    fields=['instancia','seed','tratamento','makespan','referencia','gap','segundos','avaliacoes',
            'tentativas','perturbacoes','rr_kicks','rr_avaliacoes','rr_removidos_c','rr_removidos_d',
            'rr_interrompidos','terminou_por_tempo','validada']
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    groups={v:{(r['instancia'],r['seed']):r for r in rows if r['tratamento']==v}
            for v in ['atual','insercao_expandida']}
    base,new=groups.values();summary={}
    for label,rs in groups.items():
        a=list(rs.values())
        summary[label]=dict(gap_medio=stats.mean(r['gap'] for r in a),gap_mediano=stats.median(r['gap'] for r in a),
            tempo_medio=stats.mean(r['segundos'] for r in a),avaliacoes_medias=stats.mean(r['avaliacoes'] for r in a),
            avaliacoes_insercao_medias=stats.mean(r['rr_avaliacoes'] for r in a),
            gaps_zero=sum(r['makespan']<=r['referencia']+1e-7 for r in a),
            execucoes_no_teto=sum(r['terminou_por_tempo'] for r in a))
    summary['comparacao_pareada']=dict(melhores=sum(new[k]['makespan']<base[k]['makespan']-1e-7 for k in base),
        iguais=sum(abs(new[k]['makespan']-base[k]['makespan'])<=1e-7 for k in base),
        piores=sum(new[k]['makespan']>base[k]['makespan']+1e-7 for k in base))
    per=[]
    for name in INSTANCIAS:
        z={'instancia':name}
        for label,rs in groups.items():
            a=[r for (n,_),r in rs.items() if n==name]
            z[label+'_gap_medio']=stats.mean(r['gap'] for r in a)
            z[label+'_melhor']=min(r['makespan'] for r in a)
        per.append(z)
    summary['por_instancia']=per
    (OUT/'resumo.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
