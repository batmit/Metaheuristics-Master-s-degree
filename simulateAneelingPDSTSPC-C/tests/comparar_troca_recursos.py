"""Quatro tratamentos pareados: base, bridge, troca de recursos e combinado."""
import csv
import hashlib
import json
import platform
import shutil
import statistics
import subprocess
from comparar_bb5 import ROOT, validar
from comparar_perturbacao import checar_trilha

OUT=ROOT/'resultados/experimento_troca_recursos_20261119'
EXE=ROOT/'tmp/benchmark_troca_recursos.exe'
NOMES=['base','double_bridge','troca_recursos','troca_mais_bridge']
MODOS=[0,1,3,4]


def resumir(rows):
    rs={v:{(r['instancia'],r['seed']):r for r in rows if r['variante']==v} for v in range(4)}
    assert all(rs[v].keys()==rs[0].keys() for v in range(4))
    s={'quadras':len(rs[0])}
    for v in range(4):
        a=list(rs[v].values());tempo=sum(r['segundos'] for r in a)
        s[NOMES[v]]=dict(tempo_medio=statistics.mean(r['segundos'] for r in a),
            tempo_mediana=statistics.median(r['segundos'] for r in a),
            gap_medio=statistics.mean(100*(r['makespan']/r['referencia']-1) for r in a),
            avaliacoes_medias=statistics.mean(r['avaliacoes'] for r in a),
            execucoes_com_kick=sum(r['perturbacoes']>0 for r in a),
            execucoes_com_troca=sum(r['perturbacoes_recursos']>0 for r in a),
            tempo_direto_perturbacao=sum(r['segundos_perturbacao'] for r in a),
            fracao_tempo_perturbacao=sum(r['segundos_perturbacao'] for r in a)/tempo,
            elite_monotona=sum(r['elite_monotona'] for r in a),
            final_frio=sum(r['final_frio'] for r in a),terminou_por_tempo=sum(r['terminou_por_tempo'] for r in a),
            maior_grupo=max(r['maior_grupo'] for r in a),
            **{k:sum(r[k] for r in a) for k in ['tentativas','perturbacoes','perturbacoes_recursos',
                'clientes_para_drones','clientes_para_caminhao','avaliacoes_reparo','reparos_interrompidos','combinacoes_bridge']})
    for a,b in [(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]:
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
              'tests/benchmark_perturbacao.c','tests/comparar_troca_recursos.py',
              'tests/comparar_perturbacao.py','tests/comparar_bb5.py','tests/test_perturbacao_recursos.c']
    meta=dict(plataforma=platform.platform(),cpu=platform.processor(),
        gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in arquivos},
        hash_binario=hashlib.sha256(EXE.read_bytes()).hexdigest(),modos=MODOS,tratamentos=NOMES,
        parametros=dict(niveis_estagnados=20,max_tentativas=2,fracao_T0_gatilho=.15,
                        folga_kick=.10,segundos_por_gatilho_recursos=1,segundos_SA=30),
        protocolo='sequencial, ordens rotativas e reversas balanceadas; sementes pareadas; '
                  'nenhum reaquecimento adicional; mesmos macros e retomadas originais; '
                  '2..4 clientes com excecao de grupos completos de coordenadas; '
                  'todas as posicoes/k na reinsercao construtiva; retorno opcional de um drone-cliente',
        referencia='https://doi.org/10.1287/trsc.2022.1192')
    for f in arquivos:
        destino=OUT/'fontes'/f;destino.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/f,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    ordens=[tuple((i+j)%4 for j in range(4)) for i in range(4)]
    ordens += [tuple(reversed(x)) for x in ordens[:]]
    rows=[];jobs=[(n,s) for n in nomes for s in [11,29,47]]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as f:
        for indice,(nome,seed) in enumerate(jobs):
            grupo='small' if int(refs[nome]['customers'])<=30 else 'large'
            for v in ordens[indice%len(ordens)]:
                p=subprocess.run([str(EXE),grupo,nome,str(seed),str(MODOS[v])],cwd=ROOT,
                                 text=True,capture_output=True,check=True,timeout=90)
                r=json.loads(p.stdout);validar(grupo,nome,r)
                r.update(instancia=nome,seed=seed,variante=v,modo_sa=MODOS[v],
                         referencia=float(refs[nome]['ub_2025']),validada=True)
                checar_trilha(r);assert r['reaquecimentos']==0
                assert r['clientes_para_drones']>=2*r['perturbacoes_recursos']
                assert r['clientes_para_caminhao']<=r['perturbacoes_recursos']
                if v<2: assert r['perturbacoes_recursos']==0
                rows.append(r);f.write(json.dumps(r)+'\n');f.flush()
            quadra=sorted((r for r in rows if r['instancia']==nome and r['seed']==seed),key=lambda r:r['variante'])
            print(f'{indice+1}/{len(jobs)} {nome} seed={seed} '
                  f'resultados={[(r["variante"],r["makespan"],r["perturbacoes_recursos"]) for r in quadra]}',flush=True)
    campos=[k for k in rows[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in rows)
    s=resumir(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
