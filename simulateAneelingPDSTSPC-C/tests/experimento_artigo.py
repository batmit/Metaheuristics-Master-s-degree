"""Ablacao pareada do reparo regret-2 e B&B final dos drones."""
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import time
from pathlib import Path

from comparar_bb5 import ROOT, validar

OUT = ROOT / 'resultados/experimento_artigo_hibrido_20261201'
EXE = ROOT / 'tmp/benchmark_artigo.exe'
INSTANCIAS = ['18-r-e', '24-rc-c', '30-c-c', '67-c-c', '99-rc-c',
              '105-rc-e', '126-r-c', '144-rc-c', '154-c-c', '165-r-c',
              '181-r-e', '200-r-e']
SEMENTES = [11, 29, 47]
TRATAMENTOS = [('SA', 0, 0), ('SA+BB', 0, 1),
               ('SA+R2', 8, 0), ('SA+R2+BB', 8, 1)]
FONTES = ['SA.c', 'SA.h', 'cv.c', 'cv.h', 'lerInstancias.c',
          'lerInstancias.h', 'main.h', 'tests/benchmark_perturbacao.c',
          'tests/experimento_artigo.py', 'tests/comparar_bb5.py',
          'docs/PROTOCOLO_ARTIGO_SBPO.md']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checar_trilha(r):
    trilha = r['trilha']
    assert trilha
    assert all(trilha[i][2] <= trilha[i-1][2] + 1e-7
               for i in range(1, len(trilha)))
    assert abs(trilha[-1][2] - r['makespan']) < 1e-7
    assert r['tentativas'] <= 2
    assert r['rr_kicks'] <= r['tentativas']
    assert not r['terminou_por_tempo'] or r['segundos'] <= 31


def comparar(mapa, a, b):
    chaves = sorted(mapa[a])
    deltas = [mapa[b][k]['makespan'] - mapa[a][k]['makespan'] for k in chaves]
    por_instancia = {}
    for nome in INSTANCIAS:
        ds = [mapa[b][(nome, seed)]['makespan'] -
              mapa[a][(nome, seed)]['makespan'] for seed in SEMENTES]
        por_instancia[nome] = statistics.mean(ds)
    return {
        'comparacao': f'{b} menos {a}',
        'melhoras': sum(d < -1e-7 for d in deltas),
        'empates': sum(abs(d) <= 1e-7 for d in deltas),
        'pioras': sum(d > 1e-7 for d in deltas),
        'delta_makespan_medio': statistics.mean(deltas),
        'delta_medio_por_instancia': por_instancia,
        'delta_tempo_mediano_s': statistics.median(
            mapa[b][k]['segundos'] - mapa[a][k]['segundos'] for k in chaves),
    }


def resumir(rows):
    mapa = {nome: {(r['instancia'], r['seed']): r for r in rows
                   if r['tratamento'] == nome} for nome, _, _ in TRATAMENTOS}
    chaves = {(nome, seed) for nome in INSTANCIAS for seed in SEMENTES}
    assert all(set(rs) == chaves for rs in mapa.values())
    resumo = {'blocos': len(chaves), 'execucoes': len(rows), 'tratamentos': {}}
    for nome, rs in mapa.items():
        valores = list(rs.values())
        resumo['tratamentos'][nome] = {
            'gap_medio_percentual': statistics.mean(
                100 * (r['makespan'] / r['referencia'] - 1) for r in valores),
            'tempo_medio_s': statistics.mean(r['segundos'] for r in valores),
            'tempo_mediano_s': statistics.median(r['segundos'] for r in valores),
            'avaliacoes_medias': statistics.mean(r['avaliacoes'] for r in valores),
            'bb_chamadas': sum(r['bb_final_chamadas'] for r in valores),
            'bb_melhorias': sum(r['bb_final_melhorias'] for r in valores),
            'bb_nos': sum(r['bb_final_nos'] for r in valores),
            'bb_tempo_total_s': sum(r['bb_final_segundos'] for r in valores),
            'reparos_chamadas': sum(r['rr_chamadas'] for r in valores),
            'reparos_avaliacoes': sum(r['rr_avaliacoes'] for r in valores),
            'reparos_interrompidos': sum(r['rr_interrompidos'] for r in valores),
            'terminou_por_tempo': sum(r['terminou_por_tempo'] for r in valores),
        }
    resumo['comparacoes'] = [comparar(mapa, a, b) for a, b in [
        ('SA+BB', 'SA+R2+BB'), ('SA+R2', 'SA+R2+BB'),
        ('SA', 'SA+BB'), ('SA', 'SA+R2')]]
    return resumo


def main():
    assert EXE.is_file(), f'Compile primeiro {EXE}'
    OUT.mkdir(parents=True, exist_ok=True)
    bruto = OUT / 'execucoes.jsonl'
    assert not bruto.exists(), f'Lote ja iniciado: {bruto}'
    refs = {r['instance']: r for r in csv.DictReader(
        (ROOT / 'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    meta = {
        'protocolo': 'docs/PROTOCOLO_ARTIGO_SBPO.md',
        'plataforma': platform.platform(), 'cpu': platform.processor(),
        'python': platform.python_version(),
        'gcc': subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0],
        'hash_binario': sha(EXE),
        'hashes_fontes': {f: sha(ROOT / f) for f in FONTES},
        'hashes_entradas': {
            str(path.relative_to(ROOT)): sha(path)
            for nome in INSTANCIAS
            for path in [(ROOT / 'instances/pdstsp-c' /
                          ('small' if int(refs[nome]['customers']) <= 30 else 'large') /
                          (nome + '.txt')),
                         (ROOT / 'instances/pdstsp-c' /
                          ('small' if int(refs[nome]['customers']) <= 30 else 'large') /
                          ('tau_kj_' + nome + '.txt'))]},
        'hash_referencias': sha(ROOT / 'instances/pdstsp-c/referencias.csv'),
        'tratamentos': TRATAMENTOS, 'instancias': INSTANCIAS, 'sementes': SEMENTES,
    }
    (OUT / 'proveniencia.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    rows = []
    with bruto.open('w', encoding='utf-8') as saida:
        for indice, (nome, seed) in enumerate(
                (n, s) for n in INSTANCIAS for s in SEMENTES):
            grupo = 'small' if int(refs[nome]['customers']) <= 30 else 'large'
            ordem = TRATAMENTOS[indice % 4:] + TRATAMENTOS[:indice % 4]
            bloco = {}
            for tratamento, modo, bb in ordem:
                inicio = time.perf_counter()
                proc = subprocess.run(
                    [str(EXE), grupo, nome, str(seed), str(modo), '0', str(bb)],
                    cwd=ROOT, capture_output=True, text=True, check=True, timeout=90)
                r = json.loads(proc.stdout)
                validar(grupo, nome, r)
                checar_trilha(r)
                assert r['segundos'] <= 31, (nome, seed, tratamento, r['segundos'])
                assert (r['bb_final_chamadas'] == 0) if not bb else True
                assert (r['rr_chamadas'] == 0) if not modo else True
                r.update(instancia=nome, seed=seed, tratamento=tratamento,
                         modo=modo, bb_final=bool(bb),
                         referencia=float(refs[nome]['ub_2025']),
                         validada=True, segundos_processo_python=time.perf_counter()-inicio)
                bloco[tratamento] = r
                rows.append(r)
                saida.write(json.dumps(r) + '\n')
                saida.flush()
            # Sem B&B e com B&B, o SA deve ter a mesma trajetória e atribuição.
            for a, b in [('SA', 'SA+BB'), ('SA+R2', 'SA+R2+BB')]:
                assert bloco[a]['avaliacoes'] == bloco[b]['avaliacoes']
                assert bloco[a]['rota'] == bloco[b]['rota']
                assert [m[0] for m in bloco[a]['missoes']] == [m[0] for m in bloco[b]['missoes']]
                assert bloco[b]['makespan'] <= bloco[a]['makespan'] + 1e-7
            print(f'{indice+1}/36 {nome} seed={seed} ' +
                  str({k: bloco[k]['makespan'] for k, _, _ in TRATAMENTOS}), flush=True)
    (OUT / 'resumo.json').write_text(json.dumps(resumir(rows), indent=2), encoding='utf-8')
    print('Lote completo: 144 certificados validados.', flush=True)


if __name__ == '__main__':
    main()
