"""Double-bridge com/sem reaquecimento, preservacao da elite e trilhas de temperatura."""
import csv
import hashlib
import itertools
import json
import platform
import shutil
import statistics
import subprocess
from comparar_bb5 import ROOT, validar

OUT=ROOT/'resultados/experimento_perturbacao_20261119'
EXE=ROOT/'tmp/benchmark_perturbacao.exe'
NOMES=['base','double_bridge','double_bridge_reaquecido']


def checar_trilha(r):
    t=r['trilha'];assert t
    assert all(t[i][2]<=t[i-1][2]+1e-7 for i in range(1,len(t)))
    assert all(x[2]<=x[3]+1e-7 for x in t)
    assert abs(t[-1][2]-r['makespan'])<1e-7
    assert r['tentativas']<=2 and r['perturbacoes']<=r['tentativas'] and r['reaquecimentos']<=2
    if r['variante']<2: assert r['reaquecimentos']==0
    subidas=[i for i in range(1,len(t)) if t[i][1]>t[i-1][1]+1e-8]
    ultimo=subidas[-1] if subidas else 0
    r['aumentos_temperatura']=len(subidas)
    r['resfriamentos_apos_ultimo_aumento']=sum(t[i][1]<t[i-1][1]-1e-9 for i in range(ultimo+1,len(t)))
    r['fracao_temperatura_final']=r['temperatura_final']/r['temperatura_inicial']
    r['final_frio']=r['fracao_temperatura_final']<=.15+1e-8
    r['elite_monotona']=True


def resumir(rows):
    rs={v:{(r['instancia'],r['seed']):r for r in rows if r['variante']==v} for v in range(3)}
    assert rs[0].keys()==rs[1].keys()==rs[2].keys()
    s={'triplas':len(rs[0])}
    for v in range(3):
        a=list(rs[v].values());tempo=sum(r['segundos'] for r in a)
        s[NOMES[v]]=dict(tempo_medio=statistics.mean(r['segundos'] for r in a),
            gap_medio=statistics.mean(100*(r['makespan']/r['referencia']-1) for r in a),
            avaliacoes_medias=statistics.mean(r['avaliacoes'] for r in a),
            execucoes_com_perturbacao=sum(r['perturbacoes']>0 for r in a),
            perturbacoes=sum(r['perturbacoes'] for r in a),tentativas=sum(r['tentativas'] for r in a),
            reaquecimentos=sum(r['reaquecimentos'] for r in a),
            segundos_perturbacao=sum(r['segundos_perturbacao'] for r in a),
            fracao_tempo_perturbacao=sum(r['segundos_perturbacao'] for r in a)/tempo,
            elite_monotona=sum(r['elite_monotona'] for r in a),
            final_frio=sum(r['final_frio'] for r in a),
            terminou_por_tempo=sum(r['terminou_por_tempo'] for r in a),
            mediana_resfriamentos_pos_aumento=statistics.median(r['resfriamentos_apos_ultimo_aumento'] for r in a))
    for a,b in [(0,1),(0,2),(1,2)]:
        s[NOMES[b]+'_vs_'+NOMES[a]]=dict(
            melhores=sum(rs[b][k]['makespan']<rs[a][k]['makespan']-1e-7 for k in rs[a]),
            iguais=sum(abs(rs[b][k]['makespan']-rs[a][k]['makespan'])<=1e-7 for k in rs[a]),
            piores=sum(rs[b][k]['makespan']>rs[a][k]['makespan']+1e-7 for k in rs[a]),
            razao_tempo_mediana=statistics.median(rs[b][k]['segundos']/rs[a][k]['segundos'] for k in rs[a]))
    return s


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    refs={r['instance']:r for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    nomes=['18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
           '126-r-c','144-rc-c','154-c-c','165-r-c','181-r-e','200-r-e']
    arquivos=['SA.c','SA.h','cv.c','cv.h','main.h','lerInstancias.c','lerInstancias.h',
              'tests/benchmark_perturbacao.c','tests/comparar_perturbacao.py','tests/comparar_bb5.py',
              'tests/test_perturbacao.c']
    meta=dict(plataforma=platform.platform(),cpu=platform.processor(),
        gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in arquivos},
        hash_binario=hashlib.sha256(EXE.read_bytes()).hexdigest(),
        parametros=dict(niveis_sem_melhora=20,max_tentativas=2,cortes_por_tentativa=3,
                        temperatura_gatilho=.15,temperatura_reaquecimento=.30,folga_kick=.10,sa_segundos=30),
        referencias=['https://www.complex-systems.com/abstracts/v05_i03_a03/',
                     'https://iridia.ulb.ac.be/~stuetzle/publications/LouMarStu10.pdf'],
        protocolo='sequencial, seis ordens ciclicas, sementes pareadas; base mantem macros/retomadas originais; '
                  'elite e prazo global nao sao reiniciados; sem BB periodico; opcao experimental desligada no perfil padrao')
    for f in arquivos:
        destino=OUT/'fontes'/f;destino.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/f,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    rows=[];ordens=list(itertools.permutations(range(3)));jobs=[(n,s) for n in nomes for s in [11,29,47]]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as f:
        for indice,(nome,seed) in enumerate(jobs):
            grupo='small' if int(refs[nome]['customers'])<=30 else 'large'
            for v in ordens[indice%6]:
                p=subprocess.run([str(EXE),grupo,nome,str(seed),str(v)],cwd=ROOT,
                                 text=True,capture_output=True,check=True,timeout=90)
                r=json.loads(p.stdout);validar(grupo,nome,r)
                r.update(instancia=nome,seed=seed,variante=v,referencia=float(refs[nome]['ub_2025']),validada=True)
                checar_trilha(r);rows.append(r);f.write(json.dumps(r)+'\n');f.flush()
            trio=[r for r in rows if r['instancia']==nome and r['seed']==seed]
            print(f'{indice+1}/{len(jobs)} {nome} seed={seed} '
                  f'resultados={[(r["variante"],r["makespan"],r["perturbacoes"]) for r in trio]}',flush=True)
    campos=[k for k in rows[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in rows)
    s=resumir(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
