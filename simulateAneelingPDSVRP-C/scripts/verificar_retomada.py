"""Integra o protocolo Python/C de retomada usando certificados oficiais."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from executar_benchmark import ROOT, Registro, serializar_inicial, validar


def main():
    binary=Path(sys.argv[1]).resolve()
    registro=Registro()
    name,trucks='50-r-e',2
    cert=registro.data[f'{name}_s{trucks}']['best']
    if cert is None:raise RuntimeError('Teste exige um certificado oficial salvo')
    payload=serializar_inicial(cert,name,trucks)
    env=dict(os.environ,PDSVRP_WORKER='1',PDSVRP_INITIAL_STDIN='1')
    cmd=[str(binary),f'instances/benchmark/large/{name}.txt',f'instances/drone_times/tau_kj_{name}.txt',str(trucks),'42']
    def first(text):
        process=subprocess.Popen(cmd,cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            process.stdin.write(text);process.stdin.close()
            line=process.stdout.readline()
            if not line.startswith('CHECKPOINT '):
                raise AssertionError('Worker nao publicou certificado inicial: '+line+process.stderr.read())
            return json.loads(line[11:])
        finally:
            if process.poll() is None:process.kill()
            process.wait();process.stdout.close();process.stderr.close()
    initial=first(payload)
    validar(initial,name,trucks)
    assert initial['makespan']<=cert['makespan']+1e-7
    # O certificado melhor deve conservar exatamente o cronograma recebido.
    if initial['makespan']==cert['makespan']:
        assert initial['routes']==cert['routes'] and initial['missions']==cert['missions']
    invalid=payload.replace('PDSVRP_INITIAL 1','PDSVRP_INITIAL 9',1)
    result=subprocess.run(cmd,cwd=ROOT,env=env,input=invalid,capture_output=True,text=True,timeout=10)
    assert result.returncode!=0 and 'CHECKPOINT ' not in result.stdout
    # Outra frota, cliente duplicado e horario invalido nao podem ser aceitos.
    for mutate in ('fleet','duplicate','schedule'):
        broken=json.loads(json.dumps(cert))
        if mutate=='duplicate':
            nonempty=[r for r in broken['routes'] if r]
            nonempty[0][0]=nonempty[0][-1]
        elif mutate=='schedule':
            assert broken['missions'];broken['missions'][0]['start']=-1
        else:
            broken['routes'].append([])
        try:serializar_inicial(broken,name,trucks)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('Certificado invalido serializado: '+mutate)
    # Percorre tambem o lancador publico com caminho contendo espacos (Windows).
    with tempfile.TemporaryDirectory(prefix='retomada com espacos ',dir=ROOT/'output') as directory:
        path=Path(directory)/'best.json'
        path.write_text(json.dumps(registro.data),encoding='utf-8')
        before=len(registro.data[f'{name}_s{trucks}'].get('runs',[]))
        public=[str(binary),'--results',str(path),'--seconds','1','--repetitions','2','--workers','1',
                f'instances/benchmark/large/{name}.txt',f'instances/drone_times/tau_kj_{name}.txt',str(trucks),'42']
        result=subprocess.run(public,cwd=ROOT,capture_output=True,text=True,timeout=20)
        assert result.returncode==0, result.stderr
        entry=json.loads(path.read_text(encoding='utf-8'))[f'{name}_s{trucks}']
        runs=entry['runs'][before:]
        assert len(runs)==2 and runs[0]['initial_makespan']==cert['makespan']
        assert all(r['initial_makespan']<=cert['makespan'] for r in runs)
        assert entry['best']['makespan']<=cert['makespan']
        assert len(result.stdout.splitlines())==3, result.stdout
    print('OK: retomada Python/C, lancador com espacos, duas repeticoes sem regressao e rejeicao de entradas invalidas.')

if __name__=='__main__':main()
