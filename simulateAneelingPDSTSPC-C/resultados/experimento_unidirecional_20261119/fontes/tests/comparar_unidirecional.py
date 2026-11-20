"""Perturbacao apenas C->D com BB imediato ou somente BB final preexistente."""
import csv
import hashlib
import json
import platform
import shutil
import statistics
import subprocess
import time
from comparar_bb5 import ROOT, validar
from comparar_perturbacao import checar_trilha

OUT=ROOT/'resultados/experimento_unidirecional_20261119'
EXE=ROOT/'tmp/benchmark_unidirecional.exe'
NOMES=['base_original','controle_sem_macros','caminhao_para_drone','caminhao_para_drone_bb_imediato']
MODOS=[0,0,5,6]


def resumir(rows):
    grupos=[{(r['instancia'],r['seed']):r for r in rows if r['variante']==v} for v in range(4)]
    assert all(g.keys()==grupos[0].keys() for g in grupos)
    s={'quadras':len(grupos[0])}
    somas=['perturbacoes','perturbacoes_recursos','clientes_para_drones','clientes_para_caminhao',
           'bb_pos_chamadas','bb_pos_nos','bb_pos_melhorias_drone','bb_pos_melhorias_makespan',
           'bb_final_chamadas','bb_final_nos','bb_final_melhorias','avaliacoes_reparo','reparos_interrompidos']
    for v,g in enumerate(grupos):
        rs=list(g.values());tempo=sum(r['segundos'] for r in rs)
        s[NOMES[v]]=dict(tempo_medio=statistics.mean(r['segundos'] for r in rs),
            tempo_mediana=statistics.median(r['segundos'] for r in rs),
            gap_medio=statistics.mean(100*(r['makespan']/r['referencia']-1) for r in rs),
            avaliacoes_medias=statistics.mean(r['avaliacoes'] for r in rs),
            execucoes_com_kick=sum(r['perturbacoes_recursos']>0 for r in rs),
            segundos_kicks=sum(r['segundos_perturbacao'] for r in rs),
            fracao_tempo_kicks=sum(r['segundos_perturbacao'] for r in rs)/tempo,
            segundos_bb_pos=sum(r['bb_pos_segundos'] for r in rs),
            segundos_bb_final=sum(r['bb_final_segundos'] for r in rs),
            fracao_tempo_bb_pos=sum(r['bb_pos_segundos'] for r in rs)/tempo,
            final_frio=sum(r['final_frio'] for r in rs),
            elite_monotona=sum(r['elite_monotona'] for r in rs),
            terminou_por_tempo=sum(r['terminou_por_tempo'] for r in rs),
            maior_grupo=max(r['maior_grupo'] for r in rs),
            **{k:sum(r[k] for r in rs) for k in somas})
    for a,b in [(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]:
        ga,gb=grupos[a],grupos[b]
        s[NOMES[b]+'_vs_'+NOMES[a]]=dict(
            melhores=sum(gb[k]['makespan']<ga[k]['makespan']-1e-7 for k in ga),
            iguais=sum(abs(gb[k]['makespan']-ga[k]['makespan'])<=1e-7 for k in ga),
            piores=sum(gb[k]['makespan']>ga[k]['makespan']+1e-7 for k in ga),
            razao_tempo_mediana=statistics.median(gb[k]['segundos']/ga[k]['segundos'] for k in ga))
    return s


def validar_execucao(r,nome,seed,v,referencia):
    grupo='small' if int(nome.split('-')[0])<=30 else 'large'
    validar(grupo,nome,r)
    r.update(instancia=nome,seed=seed,variante=v,modo_sa=MODOS[v],referencia=referencia,validada=True)
    checar_trilha(r);assert r['reaquecimentos']==0
    if v>=1:
        assert r['macro_trocas']==r['macro_reconstrucoes']==r['retomadas_originais']==0
        assert all(r['trilha'][i][1]<=r['trilha'][i-1][1]+1e-8 for i in range(1,len(r['trilha'])))
    if v<2: assert r['perturbacoes_recursos']==0
    else:
        assert r['clientes_para_caminhao']==0
        assert r['clientes_para_drones']>=2*r['perturbacoes_recursos']
    if v<3: assert r['bb_pos_chamadas']==0
    else: assert r['bb_pos_chamadas']>=r['perturbacoes_recursos']


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    refs={r['instance']:r for r in csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    nomes=['18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
           '126-r-c','144-rc-c','154-c-c','165-r-c','181-r-e','200-r-e']
    fontes=['SA.c','SA.h','cv.c','cv.h','main.h','lerInstancias.c','lerInstancias.h',
            'tests/benchmark_perturbacao.c','tests/comparar_unidirecional.py',
            'tests/comparar_perturbacao.py','tests/comparar_bb5.py','tests/test_perturbacao_recursos.c']
    meta=dict(plataforma=platform.platform(),cpu=platform.processor(),
        gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in fontes},
        hash_binario=hashlib.sha256(EXE.read_bytes()).hexdigest(),modos=MODOS,tratamentos=NOMES,
        parametros=dict(niveis_estagnados=20,max_tentativas=2,fracao_T0_gatilho=.15,
                        folga_kick=.10,segundos_por_gatilho=1,segundos_SA=30,
                        nos_bb_imediato=10000,segundos_bb_imediato=.02),
        protocolo='36 quadras, ordens rotativas e reversas, sementes pareadas; base original '
                  'preservada; outros tres sem macros ou retomadas antigas; vizinhancas normais '
                  'bidirecionais; kick somente C->D; BB imediato antes do filtro de aceitacao; '
                  'BB final original mantido em todos; sem BB periodico ou reaquecimento novo',
        politica_anomalia='tempo nativo >31 s para teto 30: repetir quadra inteira uma vez, '
                          'preservando tentativas. Se persistir, interromper para investigar.')
    for f in fontes:
        destino=OUT/'fontes'/f;destino.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/f,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    ordens=[tuple((i+j)%4 for j in range(4)) for i in range(4)]
    ordens += [tuple(reversed(x)) for x in ordens[:]]
    rows=[];repeticoes=[];jobs=[(n,s) for n in nomes for s in [11,29,47]]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as saida, (OUT/'tentativas.jsonl').open('w',encoding='utf-8') as bruto:
        for indice,(nome,seed) in enumerate(jobs):
            grupo='small' if int(refs[nome]['customers'])<=30 else 'large'
            for tentativa in range(2):
                quadra=[]
                for v in ordens[indice%8]:
                    inicio=time.perf_counter()
                    p=subprocess.run([str(EXE),grupo,nome,str(seed),str(MODOS[v]),str(int(v>=1))],
                        cwd=ROOT,text=True,capture_output=True,check=True,timeout=90)
                    parede=time.perf_counter()-inicio;r=json.loads(p.stdout)
                    validar_execucao(r,nome,seed,v,float(refs[nome]['ub_2025']))
                    r.update(segundos_processo_python=parede,tentativa_quadra=tentativa)
                    quadra.append(r);bruto.write(json.dumps(r)+'\n');bruto.flush()
                if all(r['segundos']<=31 for r in quadra): break
                repeticoes.append(dict(instancia=nome,seed=seed,tentativa=tentativa,
                    excessos=[dict(variante=r['variante'],segundos=r['segundos']) for r in quadra if r['segundos']>31]))
                assert tentativa==0, 'Excesso temporal persistente; investigar antes de continuar.'
                print('Repetindo quadra por excesso temporal:',repeticoes[-1],flush=True)
            rows.extend(quadra)
            for r in quadra: saida.write(json.dumps(r)+'\n')
            saida.flush()
            quadra.sort(key=lambda r:r['variante'])
            print(f'{indice+1}/{len(jobs)} {nome} seed={seed} '
                  f'resultados={[(r["variante"],r["makespan"],r["perturbacoes_recursos"],r["bb_pos_chamadas"]) for r in quadra]}',flush=True)
    campos=[k for k in rows[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in rows)
    s=resumir(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    meta['repeticoes']=repeticoes;meta['execucoes_comparativo']=len(rows)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
