"""Remede as seis primeiras triplas sem possivel sobreposicao aos testes C."""
import csv
import json
import shutil
import subprocess
import time
from comparar_bloco_drone import OUT, EXE, ROOT, MODOS, resumir
from comparar_bb5 import validar
from comparar_perturbacao import checar_trilha


def main():
    rows=[json.loads(x) for x in (OUT/'execucoes.jsonl').read_text().splitlines()]
    assert len(rows)==108
    backup=OUT/'primeira_passagem';backup.mkdir(exist_ok=False)
    for nome in ['execucoes.jsonl','execucoes.csv','resumo.json','proveniencia.json']:
        shutil.copyfile(OUT/nome,backup/nome)
    keys=list(dict.fromkeys((r['instancia'],r['seed']) for r in rows))[:6]
    for i,key in enumerate(keys):
        orig={r['variante']:r for r in rows if (r['instancia'],r['seed'])==key}
        for v in ([0,1,2] if i%2==0 else [2,1,0]):
            inicio=time.perf_counter()
            p=subprocess.run([str(EXE),'small',key[0],str(key[1]),str(MODOS[v])],
                             cwd=ROOT,text=True,capture_output=True,check=True,timeout=90)
            novo=json.loads(p.stdout);validar('small',key[0],novo)
            assert novo['segundos']<=31 and novo['makespan']==orig[v]['makespan']
            extra={k:val for k,val in orig[v].items() if k not in novo}
            novo.update(extra);novo['segundos_processo_python']=time.perf_counter()-inicio
            novo['remedicao_inicio']=True;checar_trilha(novo)
            rows[rows.index(orig[v])]=novo
        print('Remedida:',key,flush=True)
    (OUT/'execucoes.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    campos=[k for k in rows[0] if k not in ('rota','missoes','trilha')]
    with (OUT/'execucoes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos);w.writeheader()
        w.writerows({k:r.get(k,False) for k in campos} for r in rows)
    s=resumir(rows);(OUT/'resumo.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    meta=json.loads((OUT/'proveniencia.json').read_text())
    meta['remedicao_inicio']=dict(triplas=keys,execucoes_adicionais=18,
        motivo='Repeticao conservadora apos todos os testes para afastar possivel sobreposicao inicial; '
               'todos makespans reproduzidos; primeira passagem integral preservada.')
    (OUT/'proveniencia.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps(s,indent=2),flush=True)


if __name__=='__main__':
    main()
