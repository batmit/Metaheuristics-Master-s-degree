"""Analise de sensibilidade por instancia dos certificados do artigo."""
import json
import random
import statistics
from experimento_artigo import INSTANCIAS, OUT, SEMENTES


def ler(path):
    return [json.loads(line) for line in (OUT / path).read_text(
        encoding='utf-8').splitlines()]


def intervalo_bootstrap(valores, repeticoes=20000):
    rng = random.Random(20261201)
    n = len(valores)
    amostras = sorted(statistics.mean(valores[rng.randrange(n)] for _ in range(n))
                      for _ in range(repeticoes))
    return [amostras[int(.025 * repeticoes)], amostras[int(.975 * repeticoes)]]


def main():
    rows = ler('execucoes.jsonl')
    greedy = ler('controle_greedy.jsonl')
    assert len(rows) == 144 and len(greedy) == 36
    m = {(r['instancia'], r['seed'], r['tratamento']): r for r in rows}
    g = {(r['instancia'], r['seed']): r for r in greedy}
    por_instancia = {}
    for nome in INSTANCIAS:
        refs = [m[nome, seed, 'SA+BB']['referencia'] for seed in SEMENTES]
        assert len(set(refs)) == 1
        delta_regret = [100 * (m[nome, seed, 'SA+R2+BB']['makespan'] -
                              m[nome, seed, 'SA+BB']['makespan']) / refs[0]
                        for seed in SEMENTES]
        delta_greedy = [100 * (m[nome, seed, 'SA+R2+BB']['makespan'] -
                              g[nome, seed]['makespan']) / refs[0]
                        for seed in SEMENTES]
        por_instancia[nome] = {
            'regret_menos_sa_bb_gap_pp': statistics.mean(delta_regret),
            'regret_menos_greedy_gap_pp': statistics.mean(delta_greedy),
            'bb_chamadas_hibrido': sum(m[nome, seed, 'SA+R2+BB']['bb_final_chamadas']
                                      for seed in SEMENTES),
        }
    valores = [v['regret_menos_sa_bb_gap_pp'] for v in por_instancia.values()]
    sem_200 = [v for nome, v in por_instancia.items() if nome != '200-r-e']
    s = {
        'unidade_reamostragem': 'instancia; 3 sementes mantidas juntas',
        'bootstrap_cluster_95_percentual_pp': intervalo_bootstrap(valores),
        'delta_gap_medio_pp': statistics.mean(valores),
        'delta_gap_sem_200_r_e_pp': statistics.mean(
            v['regret_menos_sa_bb_gap_pp'] for v in sem_200),
        'instancias_melhor_igual_pior': [sum(x < -1e-7 for x in valores),
                                         sum(abs(x) <= 1e-7 for x in valores),
                                         sum(x > 1e-7 for x in valores)],
        'por_instancia': por_instancia,
    }
    (OUT / 'analise_sensibilidade.json').write_text(json.dumps(s, indent=2),
                                                     encoding='utf-8')
    print(json.dumps(s, indent=2))


if __name__ == '__main__':
    main()
