"""Controle suplementar, posterior a ablacao: reparo greedy no codigo atual."""
import csv
import hashlib
import json
import statistics
import subprocess
from comparar_bb5 import ROOT, validar
from experimento_artigo import EXE, INSTANCIAS, OUT, SEMENTES, checar_trilha


def main():
    bruto = OUT / 'controle_greedy.jsonl'
    assert not bruto.exists(), f'Controle ja iniciado: {bruto}'
    principal = [json.loads(l) for l in (OUT / 'execucoes.jsonl').read_text(
        encoding='utf-8').splitlines()]
    hibrido = {(r['instancia'], r['seed']): r for r in principal
               if r['tratamento'] == 'SA+R2+BB'}
    assert len(hibrido) == 36
    refs = {r['instance']: r for r in csv.DictReader(
        (ROOT / 'instances/pdstsp-c/referencias.csv').open(encoding='utf-8-sig'))}
    rows = []
    with bruto.open('w', encoding='utf-8') as f:
        for nome in INSTANCIAS:
            grupo = 'small' if int(refs[nome]['customers']) <= 30 else 'large'
            for seed in SEMENTES:
                p = subprocess.run([str(EXE), grupo, nome, str(seed), '7', '0', '1'],
                                   cwd=ROOT, text=True, capture_output=True,
                                   check=True, timeout=90)
                r = json.loads(p.stdout)
                validar(grupo, nome, r)
                checar_trilha(r)
                assert r['segundos'] <= 31
                r.update(instancia=nome, seed=seed,
                         referencia=float(refs[nome]['ub_2025']), validada=True)
                rows.append(r)
                f.write(json.dumps(r) + '\n')
                f.flush()
            print(f'greedy {nome}: 3 sementes', flush=True)
    deltas = [hibrido[r['instancia'], r['seed']]['makespan'] - r['makespan']
              for r in rows]
    resumo = {
        'natureza': 'controle suplementar planejado apos ver a ablacao principal',
        'execucoes': len(rows),
        'hash_binario': hashlib.sha256(EXE.read_bytes()).hexdigest(),
        'mesmo_binario_principal': hashlib.sha256(EXE.read_bytes()).hexdigest() ==
        json.loads((OUT / 'proveniencia.json').read_text(encoding='utf-8'))['hash_binario'],
        'gap_greedy_medio_percentual': statistics.mean(
            100 * (r['makespan'] / r['referencia'] - 1) for r in rows),
        'tempo_greedy_medio_s': statistics.mean(r['segundos'] for r in rows),
        'regret_menos_greedy_makespan_medio': statistics.mean(deltas),
        'regret_melhoras': sum(x < -1e-7 for x in deltas),
        'empates': sum(abs(x) <= 1e-7 for x in deltas),
        'regret_pioras': sum(x > 1e-7 for x in deltas),
        'por_instancia': {nome: statistics.mean(
            hibrido[nome, seed]['makespan'] -
            next(r['makespan'] for r in rows if r['instancia'] == nome and r['seed'] == seed)
            for seed in SEMENTES) for nome in INSTANCIAS},
    }
    (OUT / 'resumo_controle_greedy.json').write_text(
        json.dumps(resumo, indent=2), encoding='utf-8')
    print(json.dumps(resumo, indent=2), flush=True)


if __name__ == '__main__':
    main()
