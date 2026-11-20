"""Repete quadras com excesso temporal anomalo; preserva a primeira passagem."""
import csv
import hashlib
import json
import shutil
import subprocess
import time
from comparar_troca_recursos import ROOT, OUT, EXE, MODOS, resumir
from comparar_bb5 import validar
from comparar_perturbacao import checar_trilha

if __name__=='__main__':
    rows=[json.loads(l) for l in (OUT/'execucoes.jsonl').read_text().splitlines()]
    chaves=sorted({(r['instancia'],r['seed']) for r in rows if r['segundos']>31})
    if not chaves:
        raise SystemExit('Nenhum excesso temporal acima de 31 s.')
    backup=OUT/'primeira_passagem';backup.mkdir(exist_ok=False)
    for nome in ['execucoes.jsonl','execucoes.csv','resumo.json']:
        shutil.copyfile(OUT/nome,backup/nome)
    novas={};diagnostico=[]
    with (OUT/'repeticoes.jsonl').open('w',encoding='utf-8') as f:
        for instancia,seed in chaves:
            originais=[r for r in rows if r['instancia']==instancia and r['seed']==seed]
            assert len(originais)==4
            grupo='small' if int(instancia.split('-')[0])<=30 else 'large'
            for anterior in originais:
                v=anterior['variante'];inicio=time.perf_counter()
                p=subprocess.run([str(EXE),grupo,instancia,str(seed),str(MODOS[v])],cwd=ROOT,
                                 text=True,capture_output=True,check=True,timeout=90)
                parede=time.perf_counter()-inicio;r=json.loads(p.stdout);validar(grupo,instancia,r)
                r.update(instancia=instancia,seed=seed,variante=v,modo_sa=MODOS[v],
                         referencia=anterior['referencia'],validada=True)
                checar_trilha(r);assert r['reaquecimentos']==0
                assert r['clientes_para_drones']>=2*r['perturbacoes_recursos']
                assert r['clientes_para_caminhao']<=r['perturbacoes_recursos']
                assert r['segundos']<=31, 'Excesso temporal reproduzido: investigar antes de substituir.'
                novas[instancia,seed,v]=r;f.write(json.dumps(r)+'\n');f.flush()
                diagnostico.append(dict(instancia=instancia,seed=seed,variante=v,
                    segundos_anteriores=anterior['segundos'],makespan_anterior=anterior['makespan'],
                    segundos_repeticao=r['segundos'],segundos_processo_python=parede,makespan_repeticao=r['makespan']))
                print(diagnostico[-1],flush=True)
    corrigidas=[novas.get((r['instancia'],r['seed'],r['variante']),r) for r in rows]
    (OUT/'execucoes.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in corrigidas),encoding='utf-8')
    campos=[k for k in corrigidas[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader();w.writerows({k:r[k] for k in campos} for r in corrigidas)
    (OUT/'resumo.json').write_text(json.dumps(resumir(corrigidas),indent=2),encoding='utf-8')
    (OUT/'diagnostico_repeticao.json').write_text(json.dumps(diagnostico,indent=2),encoding='utf-8')
    meta=json.loads((OUT/'proveniencia.json').read_text())
    meta['repeticao_temporal']=dict(criterio='qualquer execucao com tempo nativo acima de 31 s '
        'para teto de 30 s; repetir os quatro tratamentos da quadra, independentemente de qualidade',
        causa='nao determinada; excesso nao atribuido automaticamente ao algoritmo',diagnostico=diagnostico,
        primeira_passagem='primeira_passagem/',script_sha256=hashlib.sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest())
    destino=OUT/'fontes/tests/repetir_anomalias_troca_recursos.py';shutil.copyfile(__file__,destino)
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
