"""Estatistica descritiva e inferencial em Python puro (biblioteca padrao).

Funcoes conferidas contra SciPy em experiments/tests/teste_estatistica.py
(quando SciPy esta disponivel). Convencoes:
  - quantis: interpolacao linear (tipo 7 de Hyndman-Fan, padrao do NumPy/R);
  - desvio padrao e variancia amostrais (n-1);
  - Wilcoxon pareado: zeros descartados (metodo de Wilcoxon); distribuicao
    exata quando n <= 50 e nao ha empates, senao aproximacao normal com
    correcao de empates e de continuidade; bicaudal;
  - Friedman: correcao de empates; Iman-Davenport como variante F;
  - Holm: ajuste step-down monotono;
  - Mann-Whitney: aproximacao normal com correcoes de empates e continuidade;
  - tamanho de efeito: correlacao rank-biserial pareada e A12 de Vargha-Delaney.
"""
from __future__ import annotations

import math
import random
from typing import Iterable, Sequence


# ------------------------------------------------------------ descritivas
def media(x: Sequence[float]) -> float | None:
    return sum(x) / len(x) if x else None


def quantil(x: Sequence[float], q: float) -> float | None:
    if not x:
        return None
    v = sorted(x)
    h = (len(v) - 1) * q
    i = math.floor(h)
    j = min(i + 1, len(v) - 1)
    return v[i] + (h - i) * (v[j] - v[i])


def mediana(x: Sequence[float]) -> float | None:
    return quantil(x, 0.5)


def variancia(x: Sequence[float]) -> float | None:
    if len(x) < 2:
        return None
    m = media(x)
    return sum((a - m) ** 2 for a in x) / (len(x) - 1)


def desvio(x: Sequence[float]) -> float | None:
    v = variancia(x)
    return math.sqrt(v) if v is not None else None


# ------------------------------------------------------- distribuicoes
def normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def _gammainc_q(a: float, x: float) -> float:
    """Q(a,x) regularizada superior (Numerical Recipes: serie/fracao continua)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap, soma, delta = a, 1.0 / a, 1.0 / a
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            soma += delta
            if abs(delta) < abs(soma) * 1e-15:
                break
        return max(0.0, 1.0 - soma * math.exp(-x + a * math.log(x) - gln))
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return min(1.0, math.exp(-x + a * math.log(x) - gln) * h)


def chi2_sf(x: float, gl: float) -> float:
    return _gammainc_q(gl / 2.0, x / 2.0)


def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 10000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def beta_reg(x: float, a: float, b: float) -> float:
    """I_x(a,b) regularizada."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(ln) * _betacf(a, b, x) / a
    return 1.0 - math.exp(ln) * _betacf(b, a, 1.0 - x) / b


def f_sf(f: float, d1: float, d2: float) -> float:
    if f <= 0:
        return 1.0
    return beta_reg(d2 / (d2 + d1 * f), d2 / 2.0, d1 / 2.0)


def t_cdf(t: float, gl: float) -> float:
    x = gl / (gl + t * t)
    p = 0.5 * beta_reg(x, gl / 2.0, 0.5)
    return 1.0 - p if t > 0 else p


def t_quantil(p: float, gl: float) -> float:
    """Quantil da t de Student por bissecao (precisao ~1e-12)."""
    baixo, alto = -1e3, 1e3
    for _ in range(200):
        meio = (baixo + alto) / 2
        if t_cdf(meio, gl) < p:
            baixo = meio
        else:
            alto = meio
    return (baixo + alto) / 2


def ic_media_t(x: Sequence[float], nivel: float = 0.95) -> tuple[float, float] | None:
    if len(x) < 2:
        return None
    m, s = media(x), desvio(x)
    meia = t_quantil(1 - (1 - nivel) / 2, len(x) - 1) * s / math.sqrt(len(x))
    return (m - meia, m + meia)


# --------------------------------------------------------------- postos
def postos(x: Sequence[float]) -> tuple[list[float], list[int]]:
    """Postos medios (1..n) e tamanhos dos grupos de empate."""
    ordem = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    grupos = []
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and x[ordem[j + 1]] == x[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            r[ordem[k]] = (i + j) / 2.0 + 1.0
        grupos.append(j - i + 1)
        i = j + 1
    return r, grupos


# --------------------------------------------------------- Wilcoxon pareado
def _wilcoxon_exato_cdf(n: int) -> list[float]:
    """Distribuicao exata de W+ (sem empates): contagens normalizadas."""
    maximo = n * (n + 1) // 2
    c = [0] * (maximo + 1)
    c[0] = 1
    for k in range(1, n + 1):
        for s in range(maximo, k - 1, -1):
            c[s] += c[s - k]
    total = 2 ** n
    return [v / total for v in c]


def wilcoxon_pareado(x: Sequence[float], y: Sequence[float], tol: float = 0.0) -> dict:
    """Teste dos postos sinalizados de Wilcoxon para d = x - y (bicaudal)."""
    d = [a - b for a, b in zip(x, y)]
    nz = [v for v in d if abs(v) > tol]
    n_total, n = len(d), len(nz)
    base = {'teste': 'wilcoxon_postos_sinalizados', 'n_pares': n_total, 'n_nao_nulos': n,
            'zeros_descartados': n_total - n}
    if n == 0:
        return {**base, 'estatistica_w': None, 'p_valor': None, 'metodo': None,
                'condicao': 'todas as diferencas nulas: teste nao aplicavel'}
    r, grupos = postos([abs(v) for v in nz])
    w_mais = sum(rk for rk, v in zip(r, nz) if v > 0)
    w_menos = sum(rk for rk, v in zip(r, nz) if v < 0)
    empates = any(g > 1 for g in grupos)
    if n <= 50 and not empates:
        dist = _wilcoxon_exato_cdf(n)
        w = int(round(min(w_mais, w_menos)))
        p = min(1.0, 2.0 * sum(dist[:w + 1]))
        metodo = 'exato'
    else:
        mu = n * (n + 1) / 4.0
        var = n * (n + 1) * (2 * n + 1) / 24.0 - sum(g ** 3 - g for g in grupos) / 48.0
        if var <= 0:
            return {**base, 'estatistica_w': min(w_mais, w_menos), 'p_valor': None, 'metodo': None,
                    'condicao': 'variancia nula'}
        z = (abs(w_mais - mu) - 0.5) / math.sqrt(var)
        p = min(1.0, 2.0 * normal_sf(max(z, 0.0)))
        metodo = 'normal_com_correcoes_de_empate_e_continuidade'
    soma = w_mais + w_menos
    return {**base, 'estatistica_w': min(w_mais, w_menos), 'w_mais': w_mais, 'w_menos': w_menos,
            'p_valor': p, 'metodo': metodo,
            'rank_biserial_pareado': (w_mais - w_menos) / soma if soma else None,
            'condicao': 'ok' if n >= 6 else 'poucos pares nao nulos (n<6): baixo poder; p minimo atingivel e alto'}


# ----------------------------------------------------------------- Friedman
def friedman(matriz: Sequence[Sequence[float]]) -> dict:
    """matriz[bloco][tratamento]; menor valor = melhor (posto 1)."""
    N = len(matriz)
    k = len(matriz[0]) if N else 0
    if N < 2 or k < 2:
        return {'teste': 'friedman', 'p_valor': None, 'condicao': 'requer ao menos 2 blocos e 2 tratamentos',
                'blocos': N, 'tratamentos': k}
    soma_postos = [0.0] * k
    correcao = 0.0
    for linha in matriz:
        r, grupos = postos(list(linha))
        for j in range(k):
            soma_postos[j] += r[j]
        correcao += sum(g ** 3 - g for g in grupos)
    ranks_medios = [s / N for s in soma_postos]
    chi2 = 12.0 / (N * k * (k + 1)) * sum(s * s for s in soma_postos) - 3.0 * N * (k + 1)
    denom = 1.0 - correcao / (N * k * (k * k - 1))
    if denom <= 0:
        return {'teste': 'friedman', 'p_valor': None, 'ranks_medios': ranks_medios, 'blocos': N,
                'tratamentos': k, 'condicao': 'todos os tratamentos empatados em todos os blocos'}
    chi2 /= denom
    p = chi2_sf(chi2, k - 1)
    f_id = (N - 1) * chi2 / (N * (k - 1) - chi2) if N * (k - 1) - chi2 > 0 else None
    p_id = f_sf(f_id, k - 1, (k - 1) * (N - 1)) if f_id is not None else None
    cond = 'ok'
    if N < 10:
        cond = 'menos de 10 blocos: aproximacao qui-quadrado pouco confiavel'
    if k < 3:
        cond = 'apenas 2 tratamentos: preferir Wilcoxon pareado'
    return {'teste': 'friedman', 'blocos': N, 'tratamentos': k, 'estatistica_qui2': chi2,
            'gl': k - 1, 'p_valor': p, 'iman_davenport_f': f_id, 'iman_davenport_gl': [k - 1, (k - 1) * (N - 1)],
            'iman_davenport_p_valor': p_id, 'ranks_medios': ranks_medios, 'condicao': cond}


def holm(pvalores: Sequence[float | None]) -> list[float | None]:
    validos = [(p, i) for i, p in enumerate(pvalores) if p is not None]
    validos.sort()
    m = len(validos)
    ajust = [None] * len(pvalores)
    maximo = 0.0
    for j, (p, i) in enumerate(validos):
        valor = min(1.0, (m - j) * p)
        maximo = max(maximo, valor)
        ajust[i] = maximo
    return ajust


# ------------------------------------------------------------ Mann-Whitney
def mann_whitney(x: Sequence[float], y: Sequence[float]) -> dict:
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        return {'teste': 'mann_whitney', 'p_valor': None, 'condicao': 'amostra vazia'}
    r, grupos = postos(list(x) + list(y))
    r1 = sum(r[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    n = n1 + n2
    var = n1 * n2 / 12.0 * ((n + 1) - sum(g ** 3 - g for g in grupos) / (n * (n - 1)))
    a12 = (u1 + 0.0) / (n1 * n2)  # P(X>Y)+0.5P(X=Y)
    if var <= 0:
        return {'teste': 'mann_whitney', 'u': u1, 'p_valor': None, 'a12_vargha_delaney': a12,
                'condicao': 'todas as observacoes empatadas'}
    z = (abs(u1 - mu) - 0.5) / math.sqrt(var)
    p = min(1.0, 2.0 * normal_sf(max(z, 0.0)))
    return {'teste': 'mann_whitney', 'u': u1, 'p_valor': p, 'metodo': 'normal_com_correcoes',
            'a12_vargha_delaney': a12,
            'condicao': 'ok' if min(n1, n2) >= 8 else 'amostras pequenas (<8): aproximacao normal imprecisa'}


# ---------------------------------------------------------------- bootstrap
def bootstrap_ic_media(x: Sequence[float], reamostragens: int, semente: int, nivel: float = 0.95):
    if len(x) < 2:
        return None
    rng = random.Random(semente)
    n = len(x)
    medias = sorted(sum(x[rng.randrange(n)] for _ in range(n)) / n for _ in range(reamostragens))
    a = (1 - nivel) / 2
    return (quantil(medias, a), quantil(medias, 1 - a))


def resumo(x: Sequence[float], nivel: float = 0.95) -> dict:
    x = [float(v) for v in x if v is not None]
    n = len(x)
    q1, q3 = quantil(x, 0.25), quantil(x, 0.75)
    ic = ic_media_t(x, nivel) if n >= 2 else None
    return {'n': n, 'melhor': min(x) if x else None, 'pior': max(x) if x else None,
            'media': media(x), 'mediana': mediana(x), 'desvio_padrao': desvio(x),
            'variancia': variancia(x), 'q1': q1, 'q3': q3,
            'iqr': (q3 - q1) if q1 is not None else None,
            'ic95_media_t': list(ic) if ic else None}


def comparar_pareado(x: Sequence[float], y: Sequence[float], reamostragens: int, semente: int,
                     tol: float = 0.0) -> dict:
    """x e y alinhados por bloco (instancia). Diferenca = x - y."""
    d = [a - b for a, b in zip(x, y)]
    w = wilcoxon_pareado(x, y, tol)
    ic_t = ic_media_t(d) if len(d) >= 2 else None
    ic_b = bootstrap_ic_media(d, reamostragens, semente) if len(d) >= 2 else None
    vit = sum(1 for v in d if v < -tol)
    der = sum(1 for v in d if v > tol)
    return {**w, 'diferenca_media': media(d), 'diferenca_mediana': mediana(d),
            'ic95_diferenca_t': list(ic_t) if ic_t else None,
            'ic95_diferenca_bootstrap_percentil': list(ic_b) if ic_b else None,
            'vitorias_x': vit, 'empates': len(d) - vit - der, 'derrotas_x': der}


def perfil_desempenho(valores: dict[str, list[float]], taus: Iterable[float]) -> dict:
    """Perfis de Dolan-More: valores[alg][instancia] (menor = melhor, positivos)."""
    algs = list(valores)
    n = len(next(iter(valores.values()))) if valores else 0
    razoes = {a: [] for a in algs}
    for i in range(n):
        melhor = min(valores[a][i] for a in algs)
        for a in algs:
            razoes[a].append(valores[a][i] / melhor if melhor > 0 else (1.0 if valores[a][i] == melhor else math.inf))
    taus = list(taus)
    return {'tau': taus, 'rho': {a: [sum(1 for r in razoes[a] if r <= t) / n for t in taus] for a in algs}}
