"""Audita referencias sem alterar catalogo, executavel ou recordes locais."""
import argparse
import os
import subprocess
from collections import Counter
from copy import deepcopy
import csv
import hashlib
import html
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from executar_benchmark import ROOT, catalogo, dados_instancia, validar, limite_inferior_local, serializar_inicial, localizar_executavel

NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
ALIASES={'101-rc':'101-r-c','144-rc-r':'144-rc-c','173-rc-r':'173-rc-c'}


def cor():
    source=(ROOT/'references/cor2024.html').read_text(encoding='utf-8')
    results=[]
    for table,trucks in ((2,1),(5,2),(6,3),(7,4),(8,5)):
        figure=re.search(fr'<figure id="S4.T{table}".*?</figure>',source,re.S)[0]
        for row in re.findall(r'<tr\b.*?</tr>',figure,re.S):
            cells=[html.unescape(re.sub(r'<[^>]+>','',x)).strip() for x in re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S)]
            if not cells:continue
            name=ALIASES.get(cells[0],cells[0])
            if not re.fullmatch(r'\d+-(?:r|rc|c)-[ce]',name):continue
            bounds=re.findall(r'\d+(?:\.\d+)?',cells[-1])
            if len(bounds) not in (1,2):raise ValueError('Limites nao reconhecidos: '+str(cells))
            results.append(dict(instance=name,trucks=trucks,ub=float(bounds[-1]),table=table,
                                source='COR-preprint-v1',raw_name=cells[0]))
    if len(results)!=150:raise ValueError('Esperados 150 registros COR grandes')
    return results


def reconstruct_log(text,name):
    speed,fleet,nodes,tau=dados_instancia(name)
    trucks=re.findall(r'^Truck (\d+):[ \t]*([^\r\n]*)',text,re.M)
    drone_rows=re.findall(r'^Drone (\d+):[ \t]*([^\r\n]*)',text,re.M)
    if len(trucks)!=1:raise ValueError('Quantidade inesperada de rotas no log '+name)
    route=list(map(int,trucks[0][1].split()))
    if route[0]!=0 or route[-1]!=0:raise ValueError('Deposito ausente '+name)
    counts=Counter();predecessors={};successors={}
    if len({int(i) for i,_ in drone_rows})!=len(drone_rows) or len(drone_rows)>fleet:raise ValueError('Frota inconsistente')
    for _,row in drone_rows:
        sequence=list(map(int,row.split()))
        if len(set(sequence))!=len(sequence):raise ValueError('Cliente repetido no mesmo drone')
        counts.update(sequence)
        for j in sequence:predecessors.setdefault(j,set());successors.setdefault(j,set())
        for a,b in zip(sequence,sequence[1:]):predecessors[b].add(a);successors[a].add(b)
    pending={j:len(ps) for j,ps in predecessors.items()};ready=sorted(j for j,n in pending.items() if not n)
    finish={};missions=[]
    while ready:
        j=ready.pop(0);k=counts[j];duration=tau[j-1][k-1]
        if duration<=0:raise ValueError('Combinacao cliente/k inviavel')
        start=max((finish[a] for a in predecessors[j]),default=0)
        finish[j]=start+duration
        missions.append(dict(client=j,k=k,start=start,end=finish[j]))
        for b in sorted(successors[j]):
            pending[b]-=1
            if pending[b]==0:ready.append(b);ready.sort()
    if len(finish)!=len(counts):raise ValueError('Ciclo nas precedencias')
    objective=float(re.findall(r'\bMakespan:\s*([\d.]+)',text)[-1])
    cert=dict(routes=[route[1:-1]],missions=missions,makespan=objective)
    validar(cert,name,1)
    return cert


def orlab():
    archive=ROOT/'instances/archives/pdstsp-c-pdsop-c-2025.zip'
    with zipfile.ZipFile(archive) as outer:
        with zipfile.ZipFile(io.BytesIO(outer.read('PDSOP-c/results.zip'))) as results:
            book=next(n for n in results.namelist() if n.endswith('.xlsx'))
            with zipfile.ZipFile(io.BytesIO(results.read(book))) as workbook:
                strings=[''.join(e.itertext()) for e in ET.fromstring(workbook.read('xl/sharedStrings.xml')).findall('s:si',NS)]
                cells=[]
                for row in ET.fromstring(workbook.read('xl/worksheets/sheet1.xml')).findall('.//s:row',NS):
                    record={}
                    for cell in row.findall('s:c',NS):
                        value=cell.find('s:v',NS)
                        if value is not None:record[re.sub(r'\d','',cell.get('r'))]=strings[int(value.text)] if cell.get('t')=='s' else value.text
                    if re.fullmatch(r'\d+-(?:r|rc|c)-[ce]',record.get('A','')):cells.append(record)
            certificates=[]
            for row in cells:
                name=row['A'];log=f'results/logs/tsp/{name}.log'
                cert=reconstruct_log(results.read(log).decode('utf-8'),name)
                if cert['makespan']!=float(row['K']):raise ValueError('Planilha/log divergem: '+name)
                certificates.append(dict(instance=name,trucks=1,ub=cert['makespan'],source='ORLab-package-2025',
                                         worksheet='PDSTSP-c',column='K (CP-interval UB)',log=log,cells=row,certificate=cert))
    if len(certificates)!=60:raise ValueError('Esperados 60 logs PDSTSP-c')
    return certificates


def validar_em_c(public):
    binary=localizar_executavel()
    for row in public:
        name=row['instance'];size='small' if int(name.split('-')[0])<=30 else 'large'
        env=dict(os.environ,PDSVRP_WORKER='1',PDSVRP_INITIAL_STDIN='1')
        command=[str(binary),f'instances/benchmark/{size}/{name}.txt',f'instances/drone_times/tau_kj_{name}.txt','1','42']
        with subprocess.Popen(command,cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as process:
            try:
                process.stdin.write(serializar_inicial(row['certificate'],name,1));process.stdin.close()
                line=process.stdout.readline()
                if not line.startswith('CHECKPOINT '):raise ValueError('Worker rejeitou certificado '+name+': '+process.stderr.read())
                cert=json.loads(line[11:]);validar(cert,name,1)
                if cert['makespan']>row['ub']+1e-7:raise ValueError('Inicial pior que o certificado fornecido')
            finally:
                if process.poll() is None:process.kill()
                process.wait()
    return len(public)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-c',action='store_true',help='Conferir os 60 certificados tambem pelo executavel C')
    args=parser.parse_args()
    out=ROOT/'output/auditoria_referencias_20261122';out.mkdir(parents=True,exist_ok=True)
    references=cor();public=orlab();active_rows=catalogo();comparisons=[]
    # A auditoria permanece reproduzivel depois da ativacao das referencias:
    # compara a base publicada original e informa separadamente o UB ativo.
    rows=[dict(r,ub=r.get('original_ub') or r['ub'],
               source=r.get('original_source') or r['source']) for r in active_rows]
    active={(r['instance'],int(r['trucks'])):float(r['ub']) for r in active_rows}
    for row in rows:
        name,s=row['instance'],int(row['trucks']);raw=float(row['ub'])
        candidates=[dict(instance=name,trucks=s,ub=raw,source=row['source'])]
        candidates += [dict(instance=x['instance'],trucks=int(x['trucks']),ub=float(x['ub']),source=x['source']) for x in rows
                       if x['instance']==name and int(x['trucks'])<s]
        candidates += [x for x in references if x['instance']==name and x['trucks']<=s]
        known=min(candidates,key=lambda x:x['ub'])
        extra=[x for x in public if x['instance']==name]
        package=min(extra,key=lambda x:x['ub'])
        # Certificado com um caminhao continua viavel adicionando rotas vazias.
        lifted=deepcopy(package['certificate']);lifted['routes'] += [[] for _ in range(s-1)]
        validar(lifted,name,s)
        expanded=min(known['ub'],package['ub'])
        direct=[x for x in references if x['instance']==name and x['trucks']==s]
        lower,_=limite_inferior_local(name)
        comparisons.append(dict(instance=name,trucks=s,catalogue=raw,active_reference=active[name,s],published_same_s=min([raw,*[x['ub'] for x in direct]]),
                                published_with_idle_trucks=known['ub'],published_source=known['source'],published_source_trucks=known['trucks'],
                                public_package_single_truck=package['ub'],including_validated_public_package=expanded,
                                local_lower_bound=lower,reference_incompatible=raw<lower-1e-7))
    checked_c=validar_em_c(public) if args.verify_c else 0
    large=[r for r in comparisons if int(r['instance'].split('-')[0])>30]
    previous_single={r['instance']:r['ub'] for r in references if r['trucks']==1}
    summary=dict(date='2026-11-22',configurations=len(comparisons),cor_extracted=len(references),
                 public_logs_validated=len(public),public_certificates_checked_c=checked_c,lifted_certificates_validated=len(comparisons),
                 same_s_catalogue_weaker=sum(r['published_same_s']<r['catalogue'] for r in large),
                 weaker_with_published_smaller_fleet=sum(r['published_with_idle_trucks']<r['catalogue'] for r in large),
                 public_single_truck_improvements=sum(x['ub']<previous_single[x['instance']] for x in public if x['instance'] in previous_single),
                 weaker_including_public_package=sum(r['including_validated_public_package']<r['catalogue'] for r in large),
                 incompatible=sum(r['reference_incompatible'] for r in comparisons),
                 production_files_changed=False,
                 source_hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('references/cor2024.html','instances/literature_pdsvrp_c.csv','instances/archives/pdstsp-c-pdsop-c-2025.zip')})
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    (out/'comparison.json').write_text(json.dumps(comparisons,indent=2)+'\n',encoding='utf-8')
    (out/'public_certificates.json').write_text(json.dumps(public,indent=2)+'\n',encoding='utf-8')
    (out/'cor_extracted.json').write_text(json.dumps(references,indent=2)+'\n',encoding='utf-8')
    with (out/'comparison.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(comparisons[0]));writer.writeheader();writer.writerows(comparisons)
    print(json.dumps(summary,indent=2))
    for r in large:
        if r['including_validated_public_package']<r['catalogue']:
            print(r['instance'],r['trucks'],r['catalogue'],r['published_with_idle_trucks'],r['including_validated_public_package'])

if __name__=='__main__':main()
