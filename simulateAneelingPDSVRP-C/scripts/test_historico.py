"""Historico: recuperar certificados viaveis sem substituir um recorde por pior."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from executar_benchmark import ROOT, Registro, dados_instancia
from consolidar_historico import certificados, coletar, consolidar

class HistoricoTests(unittest.TestCase):
    def setUp(self):
        self.name='15-r-e';self.trucks=2
        # Certificado deterministico so de caminhoes, independente do registro real.
        speed,_,nodes,_=dados_instancia(self.name)
        route=list(range(1,len(nodes)))
        tour=[0,*route,0]
        cost=sum((abs(nodes[a][1]-nodes[b][1])+abs(nodes[a][2]-nodes[b][2]))/speed*60 for a,b in zip(tour,tour[1:]))
        self.cert=dict(makespan=cost,routes=[route,[]],missions=[])
        self.rows=[dict(instance=self.name,trucks=2)]

    def test_envelopes_propagam_identidade_e_semente(self):
        obj={self.name+'_s2':dict(instance=self.name,trucks=2,seed=42,best=self.cert)}
        found=list(certificados(obj))
        self.assertEqual(len(found),1)
        meta,cert,_=found[0]
        self.assertEqual((meta['instance'],meta['trucks'],meta['seed']),(self.name,2,42))
        self.assertEqual(cert,self.cert)

    def test_rejeita_valor_menor_sem_certificado_e_preserva_registro(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'output') as directory:
            folder=Path(directory);path=folder/'runs.jsonl'
            invalid=deepcopy(self.cert);invalid['makespan']=0
            records=[dict(instance=self.name,trucks=2,seed=42,best=self.cert),
                     dict(instance=self.name,trucks=2,seed=43,certificate=invalid)]
            path.write_text('\n'.join(json.dumps(r) for r in records)+'\n',encoding='utf-8')
            minima,stats=coletar([path],self.rows)
            self.assertEqual(stats['validated'],1);self.assertEqual(stats['rejected'],1)
            registry=Registro(folder/'best.json')
            registry.data[self.name+'_s2']['runs']=[dict(seed=1,status='completed')]
            changes=consolidar(registry,minima)
            self.assertEqual(len(changes),1)
            entry=registry.data[self.name+'_s2']
            self.assertEqual(entry['best']['makespan'],self.cert['makespan'])
            self.assertEqual(entry['best']['seed'],42)
            self.assertEqual(entry['runs'],[dict(seed=1,status='completed')])
            self.assertEqual(consolidar(registry,minima),[])
            # Registro ja melhor: nao promover um certificado pior.
            entry['best']['makespan']=self.cert['makespan']-1
            self.assertEqual(consolidar(registry,minima),[])

    def test_certificado_avulso_valida_identidade_por_entrada(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'output') as directory:
            path=Path(directory)/'avulso.json'
            path.write_text(json.dumps(self.cert),encoding='utf-8')
            minima,stats=coletar([path],self.rows)
            self.assertIn((self.name,2),minima)
            self.assertEqual(stats['validated'],1)
