"""Confere o executavel publico em todas as configuracoes abertas, com registro isolado."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from executar_benchmark import ROOT,CENTRAL,Registro,catalogo,localizar_executavel,validar,bloquear_execucao

LINE=re.compile(r'^(\S+) \(S=(\d+)\)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)$')


def exigir(value,message):
    if not value:raise RuntimeError(message)


def tabela(text):
    lines=text.splitlines()
    exigir(lines and lines[0].startswith('Instancia') and 'Melhor referencia' in lines[0],'Cabecalho inesperado')
    parsed={}
    for line in lines[1:]:
        match=LINE.fullmatch(line)
        exigir(match is not None,'Linha fora da tabela: '+line)
        name,s,ref,cost,gap,seconds=match.groups();key=f'{name}_s{s}'
        exigir(key not in parsed,'Configuracao duplicada: '+key)
        parsed[key]=dict(reference=ref,cost=cost,gap=gap,seconds=seconds)
    return parsed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=float,default=1)
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds<=0 or args.workers<1:parser.error('Parametros invalidos')
    with bloquear_execucao(CENTRAL.parent/'.execution.lock'):
        executar_teste(args)


def executar_teste(args):
    binary=localizar_executavel();before=CENTRAL.read_bytes();binary_sha=hashlib.sha256(binary.read_bytes()).hexdigest()
    source_names=('main.c','main.h','lerInstancias.c','lerInstancias.h','cv.c','cv.h','drone_bb.c','SA.c','SA.h')
    exigir(all(binary.stat().st_mtime_ns>=(ROOT/n).stat().st_mtime_ns for n in source_names),'Binario anterior aos fontes; recompile')
    original=Registro();rows=catalogo();pending=[r for r in rows if not int(r['proven'])]
    with tempfile.TemporaryDirectory(prefix='verificacao executavel ',dir=ROOT/'output') as directory:
        path=Path(directory)/'best.json';path.write_text(json.dumps(original.data),encoding='utf-8')
        old_runs={key:len(entry.get('runs',[])) for key,entry in original.data.items()}
        limit=max(60,len(pending)*args.seconds*3/args.workers+60)
        listed=subprocess.run([str(binary),'--results',str(path),'--list'],cwd=ROOT,capture_output=True,text=True,timeout=30)
        exigir(listed.returncode==0,listed.stderr)
        consult=tabela(listed.stdout);exigir(len(consult)==180,'Consulta nao tem as 180 configuracoes')
        command=[str(binary),'--results',str(path),'--seconds',str(args.seconds),'--workers',str(args.workers),'--seed','42']
        executed=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=limit)
        exigir(executed.returncode==0,executed.stderr)
        exigir(not executed.stderr.strip(),'Diagnostico inesperado: '+executed.stderr)
        actual=tabela(executed.stdout)
        expected={f"{r['instance']}_s{r['trucks']}" for r in pending}
        exigir(set(actual)==expected,'Saida nao corresponde as 120 configuracoes abertas')
        loaded=Registro(path);statuses={};checkpoints=0
        for key,entry in loaded.data.items():
            old=original.data[key]['best'];best=entry['best']
            if old is not None:exigir(best is not None and best['makespan']<=old['makespan'],'Recorde piorou: '+key)
            exigir(float(consult[key]['reference'])==entry['literature_ub'],'Referencia de consulta incorreta: '+key)
            if best is not None:validar(best,entry['instance'],entry['trucks'])
            added=entry.get('runs',[])[old_runs[key]:]
            if key not in expected:
                exigir(not added,'Configuracao comprovada executada: '+key)
                continue
            exigir(len(added)==1,'Quantidade incorreta de execucoes: '+key)
            run=added[0];line=actual[key]
            exigir(run['initial_makespan']==old['makespan'],'Retomada nao usou o historico: '+key)
            exigir(run['makespan'] is not None,'Worker nao publicou checkpoint: '+key)
            checkpoints+=1
            exigir(abs(float(line['cost'])-run['makespan'])<=5.1e-7,'Tabela nao mostra a execucao atual: '+key)
            exigir(float(line['reference'])==entry['literature_ub'],'Referencia incorreta: '+key)
            exigir(abs(float(line['seconds'])-run['seconds'])<=.00051,'Tempo incorreto: '+key)
            if not entry['literature_comparable']:exigir(line['gap']=='N/C','Deveria marcar N/C: '+key)
            else:
                gap=100*(run['makespan']-entry['literature_ub'])/entry['literature_ub']
                exigir(abs(float(line['gap'])-gap)<=.00051,'Gap incorreto: '+key)
            statuses[run['status']]=statuses.get(run['status'],0)+1
        exigir(CENTRAL.read_bytes()==before,'O registro central mudou durante o teste')
        exigir(hashlib.sha256(binary.read_bytes()).hexdigest()==binary_sha,'O executavel mudou durante o teste')
        report=dict(executable=binary.name,sha256=binary_sha,configurations_listed=len(consult),
                    configurations_executed=len(actual),seconds_limit=args.seconds,workers=args.workers,
                    runs_with_checkpoint=checkpoints,statuses=statuses,current_run_values=True,
                    references_and_gaps=True,historical_start=True,certificates_validated=180,
                    original_records_preserved=True,native_executable_newer_than_sources=True)
        (ROOT/'output/verificacao_executavel.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        (ROOT/'output/verificacao_executavel_tabela.txt').write_text(executed.stdout,encoding='utf-8')
        print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':main()
