"""Base preservada: regret-2 versus bloco critico de drones."""
import csv
import hashlib
import itertools
import json
import platform
import shutil
import statistics
import subprocess
import time
from comparar_bb5 import ROOT, validar
from comparar_perturbacao import checar_trilha

OUT=ROOT/'resultados/experimento_bloco_drone_20261120'
EXE=ROOT/'tmp/benchmark_bloco_drone.exe'
NOMES=['base_original','remocao_regret2','bloco_critico_drone']
MODOS=[0,8,9]


def resumir(rows):
    grupos=[{(r['instancia'],r['seed']):r for r in rows if r['variante']==v} for v in range(3)]
    assert all(g.keys()==grupos[0].keys() for g in grupos)
    s={'triplas':len(grupos[0])}
    for v,g in enumerate(grupos):
        a=list(g.values());tempo=sum(r['segundos'] for r in a)
        s[NOMES[v]]=dict(tempo_medio=statistics.mean(r['segundos'] for r in a),
            tempo_mediana=statistics.median(r['segundos'] for r in a),
            gap_medio=statistics.mean(100*(r['makespan']/r['referencia']-1) for r in a),
            avaliacoes_medias=statistics.mean(r['avaliacoes'] for r in a),
            execucoes_com_kick=sum(r['rr_kicks']>0 for r in a),
            tempo_direto=sum(r['segundos_perturbacao'] for r in a),
            fracao_tempo_operador=sum(r['segundos_perturbacao'] for r in a)/tempo,
            elite_monotona=sum(r['elite_monotona'] for r in a),final_frio=sum(r['final_frio'] for r in a),
            terminou_por_tempo=sum(r['terminou_por_tempo'] for r in a),
            **{k:sum(r[k] for r in a) for k in ['tentativas','rr_chamadas','rr_avaliacoes','rr_kicks',
                'rr_removidos_c','rr_removidos_d','rr_interrompidos','clientes_para_drones','clientes_para_caminhao','bloco_melhorias_drone','bloco_melhorias_makespan']})
    for a,b in [(0,1),(0,2),(1,2)]:
        ga,gb=grupos[a],grupos[b]
        s[NOMES[b]+'_vs_'+NOMES[a]]=dict(
            melhores=sum(gb[k]['makespan']<ga[k]['makespan']-1e-7 for k in ga),
            iguais=sum(abs(gb[k]['makespan']-ga[k]['makespan'])<=1e-7 for k in ga),
            piores=sum(gb[k]['makespan']>ga[k]['makespan']+1e-7 for k in ga),
            razao_tempo_mediana=statistics.median(gb[k]['segundos']/ga[k]['segundos'] for k in ga))
    return s


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    refs={r['instance']:r for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    nomes=['18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
           '126-r-c','144-rc-c','154-c-c','165-r-c','181-r-e','200-r-e']
    arquivos=['SA.c','SA.h','cv.c','cv.h','main.h','lerInstancias.c','lerInstancias.h',
              'tests/benchmark_perturbacao.c','tests/comparar_bloco_drone.py','tests/comparar_perturbacao.py',
              'tests/comparar_bb5.py','tests/test_bloco_drone.c']
    meta=dict(plataforma=platform.platform(),cpu=platform.processor(),
        gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in arquivos},
        hash_binario=hashlib.sha256(EXE.read_bytes()).hexdigest(),modos=MODOS,tratamentos=NOMES,
        parametros=dict(niveis_sem_melhora=20,gatilho_T0=.15,max_tentativas=2,
                        fracao_removida=[.05,.15],folga_kick=.10,segundos_por_gatilho=1,teto_sa=30),
        protocolo='base e mecanismos antigos preservados; regret-2 modo 8 versus bloco drone modo 9; '
                  'bloco apenas se drones >= caminhao e ao menos duas missoes; 2..5 removidas; '
                  'primeira termina por ultimo; demais por termino+inicio+ruido de ate 25% Cmax; '
                  'ordem removida embaralhada; todos slots e k viaveis; menor makespan, '
                  'desempate menor Cmax drone e menor k*t da insercao, depois sorteio; '
                  'sem BB extra nem calor; seis ordens ciclicas, sementes pareadas',
        anomalias='tempo nativo >31s: repetir a tripla inteira uma vez, preservar tentativas; '
                  'se persistir, interromper para investigar',
        referencia='https://doi.org/10.1287/trsc.2022.1192; operador e adaptacao propria')
    for f in arquivos:
        destino=OUT/'fontes'/f;destino.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/f,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    ordens=list(itertools.permutations(range(3)));rows=[];repeticoes=[]
    jobs=[(n,s) for n in nomes for s in [11,29,47]]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as saida, (OUT/'tentativas.jsonl').open('w',encoding='utf-8') as bruto:
        for indice,(nome,seed) in enumerate(jobs):
            grupo='small' if int(refs[nome]['customers'])<=30 else 'large'
            for tentativa in range(2):
                tripla=[]
                for v in ordens[indice%6]:
                    inicio=time.perf_counter()
                    p=subprocess.run([str(EXE),grupo,nome,str(seed),str(MODOS[v])],cwd=ROOT,
                                     text=True,capture_output=True,check=True,timeout=90)
                    parede=time.perf_counter()-inicio;r=json.loads(p.stdout);validar(grupo,nome,r)
                    r.update(instancia=nome,seed=seed,variante=v,modo_sa=MODOS[v],
                             referencia=float(refs[nome]['ub_2025']),validada=True,
                             segundos_processo_python=parede,tentativa_tripla=tentativa)
                    checar_trilha(r);assert r['reaquecimentos']==0
                    assert r['rr_kicks']<=r['perturbacoes'] and r['rr_kicks']<=2
                    if v==0: assert r['rr_chamadas']==0
                    if v==2: assert r['rr_removidos_c']==0 and r['clientes_para_drones']==0 and r['clientes_para_caminhao']==0
                    tripla.append(r);bruto.write(json.dumps(r)+'\n');bruto.flush()
                if all(r['segundos']<=31 for r in tripla): break
                repeticoes.append(dict(instancia=nome,seed=seed,tentativa=tentativa,
                    excessos=[dict(variante=r['variante'],segundos=r['segundos']) for r in tripla if r['segundos']>31]))
                assert tentativa==0,'Anomalia temporal persistente; investigar.'
                print('Repetindo tripla:',repeticoes[-1],flush=True)
            rows.extend(tripla)
            for r in tripla: saida.write(json.dumps(r)+'\n')
            saida.flush();tripla.sort(key=lambda r:r['variante'])
            print(f'{indice+1}/{len(jobs)} {nome} seed={seed} '
                  f'resultados={[(r["variante"],r["makespan"],r["rr_kicks"],r["rr_interrompidos"]) for r in tripla]}',flush=True)
    campos=[k for k in rows[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in rows)
    s=resumir(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    meta['repeticoes']=repeticoes;meta['execucoes_comparativo']=len(rows)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
