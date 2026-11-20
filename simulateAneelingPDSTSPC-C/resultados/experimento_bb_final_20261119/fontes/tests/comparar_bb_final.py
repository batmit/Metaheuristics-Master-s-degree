"""Pares exatos: uma busca SA alimenta base e dois refinamentos finais."""
import csv
import hashlib
import json
import platform
import shutil
import statistics
import subprocess
from comparar_bb5 import ROOT, validar

OUT=ROOT/'resultados/experimento_bb_final_20261119'
EXE=ROOT/'tmp/benchmark_bb_final.exe'


def resumo(rows):
    resultado={}
    for coorte in ['todas_60','12_instancias_3_sementes']:
        nomes={'18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
               '126-r-c','144-rc-c','154-c-c','165-r-c','181-r-e','200-r-e'}
        rs=[r for r in rows if (r['seed']==11 if coorte=='todas_60' else r['instancia'] in nomes)]
        base={(r['instancia'],r['seed']):r for r in rs if r['tratamento']=='base'}
        resultado[coorte]={'pares':len(base),'tempo_sa_medio':statistics.mean(r['segundos'] for r in base.values())}
        for variante in ['bb_final_20ms','bb_final_1s']:
            vs=[r for r in rs if r['tratamento']==variante]
            assert len(vs)==len(base)
            ganhos=[base[r['instancia'],r['seed']]['makespan']-r['makespan'] for r in vs]
            resultado[coorte][variante]=dict(
                melhorias_makespan=sum(x>1e-7 for x in ganhos),
                empates_makespan=sum(abs(x)<=1e-7 for x in ganhos),
                pioras_makespan=sum(x<-1e-7 for x in ganhos),
                melhorias_caminhao=sum(base[r['instancia'],r['seed']]['caminhao']>r['caminhao']+1e-7 for r in vs),
                segundos_bb_medio=statistics.mean(r['segundos'] for r in vs),
                segundos_bb_mediana=statistics.median(r['segundos'] for r in vs),
                segundos_bb_max=max(r['segundos'] for r in vs),
                acrescimo_tempo_percentual=100*sum(r['segundos'] for r in vs)/sum(r['segundos'] for r in base.values()),
                nos_totais=sum(r['nos'] for r in vs),
                motivos={m:sum(r['motivo']==m for r in vs) for m in [1,3,4]},
                melhoria_media_makespan=statistics.mean(ganhos))
    return resultado


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    refs=list(csv.DictReader((ROOT/'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig')))
    selecionadas={'18-r-e','24-rc-c','30-c-c','67-c-c','99-rc-c','105-rc-e',
                  '126-r-c','144-rc-c','154-c-c','165-r-c','181-r-e','200-r-e'}
    jobs=[(r,11) for r in refs]+[(r,seed) for r in refs if r['instance'] in selecionadas for seed in [29,47]]
    arquivos=['SA.c','SA.h','cv.c','cv.h','lerInstancias.c','lerInstancias.h','main.h',
              'tests/benchmark_bb_final.c','tests/comparar_bb_final.py','tests/comparar_bb5.py']
    meta=dict(plataforma=platform.platform(),cpu=platform.processor(),
        gcc=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
        hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in arquivos},
        hash_binario=hashlib.sha256(EXE.read_bytes()).hexdigest(),
        protocolo='SA base com teto 30s incluindo calibracao e refinamento final de drones preexistente; '
                  'sem BB periodico; uma busca por par; cada BB final parte da mesma base; '
                  'refinamentos apos o SA, com custo adicional; ordem 20ms depois 1s',
        limites=[dict(nos=10000,segundos=.02),dict(nos=100000,segundos=1)])
    for f in arquivos:
        destino=OUT/'fontes'/f;destino.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/f,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    rows=[]
    with (OUT/'execucoes.jsonl').open('w',encoding='utf-8') as f:
        for i,(ref,seed) in enumerate(jobs):
            nome=ref['instance'];grupo='small' if int(ref['customers'])<=30 else 'large'
            p=subprocess.run([str(EXE),grupo,nome,str(seed),'30'],cwd=ROOT,
                             capture_output=True,text=True,check=True,timeout=90)
            saida=[json.loads(l) for l in p.stdout.splitlines()]
            es=next(r for r in saida if r.get('estatisticas_sa'))
            solucoes=[r for r in saida if 'tratamento' in r]
            assert len(solucoes)==3
            base=solucoes[0];assert base['tratamento']=='base'
            for r in solucoes:
                validar(grupo,nome,r)
                assert r['missoes']==base['missoes'] and sorted(r['rota'])==sorted(base['rota'])
                assert r['makespan']<=base['makespan']+1e-7
                r.update(instancia=nome,seed=seed,referencia=float(ref['ub_2025']),validada=True,
                         avaliacoes_sa=es['avaliacoes'],tempo_sa=base['segundos'],
                         segundos_totais=base['segundos']+(r['segundos'] if r['tratamento']!='base' else 0),
                         gargalo_caminhao_antes=base['caminhao']>base['drone']+1e-9)
                rows.append(r);f.write(json.dumps(r)+'\n');f.flush()
            print(f'{i+1}/{len(jobs)} {nome} seed={seed} '
                  f'makespan={[r["makespan"] for r in solucoes]} tempoSA={base["segundos"]:.3f}s',flush=True)
    campos=[k for k in rows[0] if k not in ('rota','missoes')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in rows)
    s=resumo(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
