"""Recupera os menores certificados oficiais de todo o historico local."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import time
from executar_benchmark import ROOT, CENTRAL, Registro, bloquear_execucao, catalogo, validar

CONFIG=re.compile(r'(\d+-(?:rc|r|c)-(?:e|c))(?:_s(\d+))?')


def certificados(obj, context=None, location='$'):
    """Propaga metadados dos envelopes sem confundir custos com certificados."""
    context=dict(context or {})
    if isinstance(obj,dict):
        for key in ('instance','trucks','seed'):
            if key in obj:context[key]=obj[key]
        if {'makespan','routes','missions'}.issubset(obj) and isinstance(obj['routes'],list) and isinstance(obj['missions'],list):
            yield context,obj,location
            return
        for key,value in obj.items():
            child=dict(context)
            match=CONFIG.fullmatch(str(key))
            if match:
                child['instance']=match[1]
                if match[2]:child['trucks']=int(match[2])
            if isinstance(value,(dict,list)):
                yield from certificados(value,child,location+'.'+str(key))
    elif isinstance(obj,list):
        for i,value in enumerate(obj):
            if isinstance(value,(dict,list)):yield from certificados(value,context,location+f'[{i}]')


def coletar(paths, rows):
    allowed={(r['instance'],int(r['trucks'])) for r in rows}
    minima={};stats=dict(files=0,certificates=0,validated=0,rejected=0,unmatched=0)
    errors=[]
    for path in paths:
        stats['files']+=1
        context={};match=CONFIG.fullmatch(path.stem)
        if match:
            context['instance']=match[1]
            if match[2]:context['trucks']=int(match[2])
        try:
            with path.open(encoding='utf-8-sig') as stream:
                objects=((i,json.loads(line)) for i,line in enumerate(stream,1) if line.strip()) if path.suffix=='.jsonl' else [(None,json.load(stream))]
                for lineno,obj in objects:
                    for meta,cert,loc in certificados(obj,context):
                        stats['certificates']+=1
                        name=meta.get('instance');trucks=meta.get('trucks',len(cert['routes']))
                        if name is None:
                            # Certificado avulso: so e aproveitado se validar integralmente
                            # contra uma entrada oficial com a mesma quantidade de clientes.
                            count=sum(len(r) for r in cert['routes'])+len(cert['missions'])
                            candidates=[(n,s) for n,s in sorted(allowed) if int(n.split('-')[0])==count and s==trucks]
                        else:
                            try:key=(name,int(trucks))
                            except (TypeError,ValueError):stats['unmatched']+=1;continue
                            candidates=[key] if key in allowed else []
                        if not candidates:stats['unmatched']+=1;continue
                        for name,trucks in candidates:
                            try:value=validar(cert,name,trucks)
                            except (AssertionError,ValueError,KeyError,TypeError,IndexError):
                                stats['rejected']+=1;continue
                            stats['validated']+=1
                            source=dict(file=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),line=lineno,location=loc)
                            key=(name,trucks)
                            if key not in minima or value<minima[key]['certificate']['makespan']:
                                clean={k:deepcopy(cert[k]) for k in ('makespan','routes','missions')}
                                clean['seed']=meta.get('seed')
                                clean['historical_source']=source
                                minima[key]=dict(certificate=clean,source=source)
        except (json.JSONDecodeError,UnicodeError) as error:
            errors.append(dict(file=str(path),error=str(error)))
    return minima,dict(stats,parse_errors=errors)


def consolidar(registro, minima):
    changes=[]
    for (name,trucks),candidate in sorted(minima.items()):
        entry=registro.data[f'{name}_s{trucks}'];old=entry['best'];cert=candidate['certificate']
        validar(cert,name,trucks)
        if old is None or cert['makespan']<old['makespan']:
            entry['best']=deepcopy(cert)
            changes.append(dict(instance=name,trucks=trucks,before=old['makespan'] if old else None,
                                after=cert['makespan'],source=candidate['source']))
    return changes


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Consolidar com backup e bloqueio do registro')
    parser.add_argument('--results',type=Path,default=CENTRAL)
    parser.add_argument('--report',type=Path,default=ROOT/'output/consolidacao_historico_20261122.json')
    args=parser.parse_args()
    paths=sorted({p for base in ('output','docs','results') for p in (ROOT/base).rglob('*')
                  if p.is_file() and p.suffix in ('.json','.jsonl') and p.resolve()!=args.report.resolve()})
    minima,audit=coletar(paths,catalogo())
    # Recarrega o registro depois da varredura e sob bloqueio para incorporar
    # eventuais melhorias produzidas por outro executor durante a leitura.
    with bloquear_execucao(args.results.parent/'.execution.lock'):
        registro=Registro(args.results)
        changes=consolidar(registro,minima)
        backup=None
        if args.apply and changes:
            if args.results.exists():
                backup=args.results.with_name(args.results.stem+f'.before-history-{time.time_ns()}.json')
                with backup.open('xb') as stream:stream.write(args.results.read_bytes())
            registro.salvar()
        audit.update(applied=args.apply,backup=str(backup) if backup else None,changes=changes,
                     configurations_with_certificate=sum(e['best'] is not None for e in registro.data.values()))
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(audit,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(audit['stats']) if 'stats' in audit else {k:v for k,v in audit.items() if k not in ('changes','parse_errors')},indent=2))
    print('Melhorias:',len(changes),'Relatorio:',args.report)

if __name__=='__main__':main()
