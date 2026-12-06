"""Ablacao pareada da chamada adicional de 2-opt durante o SA."""
import csv
import hashlib
import json
import statistics as st
import subprocess
from pathlib import Path
from comparar_bb5 import ROOT, validar

OUT = ROOT / 'resultados/experimento_busca_local_20261127'
NOMES = ['18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
         '108-rc-e','121-rc-e','126-r-c','144-rc-c','154-c-c','165-r-c',
         '173-rc-c','181-r-e','187-rc-e','200-r-e']


def main():
    OUT.mkdir(exist_ok=False)
    fontes = OUT/'fontes'
    fontes.mkdir()
    files = ['SA.c','SA.h','cv.c','cv.h','main.h','lerInstancias.c','lerInstancias.h',
             'tests/benchmark_perturbacao.c','tests/comparar_busca_local.py','tests/comparar_bb5.py']
    for name in files:
        dest = fontes/name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes((ROOT/name).read_bytes())
    sa = (ROOT/'SA.c').read_text(encoding='utf-8')
    marker = 'if (atual.tempoCaminhao > atual.tempoDrones + 1e-9) {'
    assert sa.count(marker) == 1
    (fontes/'SA_sem_busca_local.c').write_text(sa.replace(marker, 'if (0) {'), encoding='utf-8')
    exes = {}
    for mode, source in [('sem_busca_local',fontes/'SA_sem_busca_local.c'),('com_busca_local',fontes/'SA.c')]:
        exe = ROOT/'tmp'/f'comparativo_{mode}.exe'
        subprocess.run(['gcc','-O2','-std=c11','-Wall','-Wextra','-pedantic','-I.',
                        'tests/benchmark_perturbacao.c',str(source),'cv.c','lerInstancias.c','-lm','-o',str(exe)],cwd=ROOT,check=True)
        exes[mode] = exe
    meta = dict(instancias=NOMES, sementes=[11,29,47], teto_segundos=30,
                perfil='regret-2 modo 8; todos os demais mecanismos preservados',
                protocolo='sequencial, ordem alternada por par; tempo inclui calibracao e busca; sem parada por gap zero',
                unica_alteracao='condicao da chamada adicional 2-opt substituida por if(0) no controle',
                hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
                binarios={m:hashlib.sha256(e.read_bytes()).hexdigest() for m,e in exes.items()})
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    refs = {r['instance']:float(r['ub_2025']) for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    rows = []
    jobs = [(n,s) for n in NOMES for s in [11,29,47]]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as stream:
        for i,(nome,seed) in enumerate(jobs):
            modes = list(exes)
            if i%2: modes.reverse()
            for mode in modes:
                grupo = 'small' if int(nome.split('-')[0])<=30 else 'large'
                proc = subprocess.run([str(exes[mode]),grupo,nome,str(seed),'8'],cwd=ROOT,capture_output=True,text=True,check=True,timeout=120)
                r = json.loads(proc.stdout)
                validar(grupo,nome,r)
                r.update(instancia=nome,seed=seed,tratamento=mode,referencia=refs[nome],validada=True,
                         gap=100*(r['makespan']/refs[nome]-1))
                rows.append(r)
                stream.write(json.dumps(r)+'\n'); stream.flush()
            pair = rows[-2:]
            print(f'{i+1}/{len(jobs)} {nome} seed={seed}: '+str([(r['tratamento'],r['makespan'],round(r['segundos'],3)) for r in pair]),flush=True)
    fields = ['instancia','seed','tratamento','makespan','referencia','gap','segundos','avaliacoes','terminou_por_tempo','validada']
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    summary = {}
    for mode in exes:
        rs=[r for r in rows if r['tratamento']==mode]
        summary[mode]=dict(gap_medio=st.mean(r['gap'] for r in rs),tempo_medio=st.mean(r['segundos'] for r in rs),
                           avaliacoes_medias=st.mean(r['avaliacoes'] for r in rs),gap_zero=sum(r['makespan']<=r['referencia']+1e-7 for r in rs),
                           limite_tempo=sum(r['terminou_por_tempo'] for r in rs))
    pairs={m:{(r['instancia'],r['seed']):r for r in rows if r['tratamento']==m} for m in exes}
    a,b=pairs.values()
    summary['comparacao']=dict(melhores=sum(b[k]['makespan']<a[k]['makespan']-1e-7 for k in a),
                              iguais=sum(abs(b[k]['makespan']-a[k]['makespan'])<1e-7 for k in a),
                              piores=sum(b[k]['makespan']>a[k]['makespan']+1e-7 for k in a))
    per=[]
    for nome in NOMES:
        r={'instancia':nome}
        for mode in exes:
            rs=[x for x in rows if x['instancia']==nome and x['tratamento']==mode]
            r[mode+'_gap']=st.mean(x['gap'] for x in rs)
            r[mode+'_melhor']=min(x['makespan'] for x in rs)
        per.append(r)
    summary['por_instancia']=per
    (OUT/'resumo.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__': main()
