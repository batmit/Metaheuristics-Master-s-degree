"""Testes do modulo estatistico: valores de referencia fixos e, se disponivel,
comparacao direta com SciPy. Imprime uma linha JSON final com o resumo."""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import estatistica as E  # noqa: E402

resultados = []


def verificar(nome, cond, detalhe=''):
    resultados.append({'teste': nome, 'aprovado': bool(cond), 'detalhe': detalhe})


def perto(a, b, tol=1e-6):
    return a is not None and b is not None and abs(a - b) <= tol * max(1.0, abs(b))


# Referencias independentes de SciPy (valores tabelados classicos).
verificar('chi2_sf_3.84_gl1', perto(E.chi2_sf(3.841458820694124, 1), 0.05, 1e-7))
verificar('normal_sf_1.96', perto(E.normal_sf(1.959963984540054), 0.025, 1e-9))
verificar('t_quantil_975_gl10', perto(E.t_quantil(0.975, 10), 2.2281388519649385, 1e-8))
verificar('f_sf_gl_2_10', perto(E.f_sf(4.102821015130399, 2, 10), 0.05, 1e-7))
verificar('quantil_tipo7', perto(E.quantil([1, 2, 3, 4], 0.25), 1.75))
verificar('holm', E.holm([0.01, 0.04, 0.03, 0.005]) == [0.03, 0.06, 0.06, 0.02])
# Wilcoxon exato sem empates: n=8, todas positivas -> p = 2/256.
w = E.wilcoxon_pareado([float(i) for i in range(1, 9)], [0.0] * 8)
verificar('wilcoxon_exato_extremo', perto(w['p_valor'], 2 / 256), str(w['p_valor']))

try:
    import numpy as np  # noqa: F401
    from scipy import stats
except ImportError:
    stats = None

if stats is not None:
    rng = random.Random(1)
    for caso in range(30):
        n = rng.randint(6, 40)
        x = [round(rng.gauss(0, 1), 1 if caso % 3 == 0 else 6) for _ in range(n)]
        y = [round(v + rng.gauss(0.3, 1), 1 if caso % 3 == 0 else 6) for v in x]
        a = E.wilcoxon_pareado(x, y)
        if a['p_valor'] is not None:
            metodo = 'exact' if a['metodo'] == 'exato' else 'approx'
            kw = {'method': metodo}
            if metodo == 'approx':
                kw['correction'] = True
            b = stats.wilcoxon(x, y, zero_method='wilcox', **kw)
            verificar(f'wilcoxon_vs_scipy_{caso}', perto(a['p_valor'], b.pvalue, 1e-6),
                      f"{a['p_valor']} x {b.pvalue} ({a['metodo']})")
        k = rng.randint(3, 6)
        mat = [[round(rng.random(), 1) for _ in range(k)] for _ in range(rng.randint(5, 25))]
        f = E.friedman(mat)
        if f['p_valor'] is not None:
            g = stats.friedmanchisquare(*[[linha[j] for linha in mat] for j in range(k)])
            verificar(f'friedman_vs_scipy_{caso}', perto(f['p_valor'], g.pvalue, 1e-6) and
                      perto(f['estatistica_qui2'], g.statistic, 1e-9), f"{f['p_valor']} x {g.pvalue}")
        u = E.mann_whitney(x[:n // 2], y[n // 2:])
        if u['p_valor'] is not None:
            v = stats.mannwhitneyu(x[:n // 2], y[n // 2:], alternative='two-sided', method='asymptotic',
                                   use_continuity=True)
            verificar(f'mann_whitney_vs_scipy_{caso}', perto(u['p_valor'], v.pvalue, 1e-6),
                      f"{u['p_valor']} x {v.pvalue}")
        gl = rng.uniform(1, 60)
        verificar(f't_quantil_vs_scipy_{caso}', perto(E.t_quantil(0.975, gl), stats.t.ppf(0.975, gl), 1e-8))
        xx = rng.uniform(0.1, 40)
        verificar(f'chi2_vs_scipy_{caso}', perto(E.chi2_sf(xx, k - 1), stats.chi2.sf(xx, k - 1), 1e-8))
        verificar(f'f_vs_scipy_{caso}', perto(E.f_sf(xx / 5, k - 1, 3 * k), stats.f.sf(xx / 5, k - 1, 3 * k), 1e-8))

aprovados = sum(r['aprovado'] for r in resultados)
for r in resultados:
    if not r['aprovado']:
        print('FALHOU', r['teste'], r['detalhe'], file=sys.stderr)
print(json.dumps({'teste': 'estatistica', 'scipy_disponivel': stats is not None, 'total': len(resultados),
                  'aprovados': aprovados, 'falhas': [r for r in resultados if not r['aprovado']]}))
sys.exit(0 if aprovados == len(resultados) else 1)
