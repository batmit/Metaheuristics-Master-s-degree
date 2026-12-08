"""Segunda validacao independente (Python), aplicada na consolidacao a toda
solucao registrada. Le os arquivos oficiais diretamente e recalcula tudo com
aritmetica racional (fractions) para a rota; nao usa nenhum codigo C."""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from comum import RAIZ

TOL = 1e-6


@lru_cache(maxsize=512)
def carregar(arquivo: str, arquivo_tau: str):
    linhas = (RAIZ / arquivo).read_text(encoding='utf-8-sig').splitlines()
    params, nos, cab = {}, [], False
    for linha in linhas:
        s = linha.strip()
        if not s:
            continue
        if not cab:
            if s.startswith('node'):
                cab = True
            else:
                k, _, v = s.partition(',')
                params[k.strip()] = v.strip()
            continue
        _, x, y, _w = s.split()
        nos.append((Fraction(x), Fraction(y)))
    m = int(params['NUM_DRONES'])
    v = Fraction(params['TRUCK_SPEED'])
    tau = {}
    for linha in (RAIZ / arquivo_tau).read_text(encoding='utf-8-sig').splitlines()[1:]:
        if linha.strip():
            p = linha.split()
            tau[int(p[0])] = [float(t) for t in p[1:1 + m]]
    return nos, m, v, tau


def validar(arquivo: str, arquivo_tau: str, solucao: dict) -> dict:
    nos, m, v, tau = carregar(arquivo, arquivo_tau)
    n = len(nos) - 1
    erros = []
    rota = solucao.get('rota') or []
    missoes = solucao.get('missoes') or []
    vistos = {}
    for c in rota:
        if not (1 <= c <= n):
            erros.append(f'cliente invalido na rota: {c}')
        vistos[c] = vistos.get(c, 0) + 1
    for c, k, ini, fim in missoes:
        vistos[c] = vistos.get(c, 0) + 1
    if sorted(vistos) != list(range(1, n + 1)):
        erros.append('cobertura incompleta ou ids invalidos')
    if any(q > 1 for q in vistos.values()):
        erros.append('cliente repetido')
    tc = Fraction(0)
    ant = 0
    for c in rota:
        if 1 <= c <= n:
            tc += (abs(nos[ant][0] - nos[c][0]) + abs(nos[ant][1] - nos[c][1])) * 60 / v
            ant = c
    if rota:
        tc += (abs(nos[ant][0] - nos[0][0]) + abs(nos[ant][1] - nos[0][1])) * 60 / v
    td = 0.0
    eventos = []
    for c, k, ini, fim in missoes:
        if not (1 <= c <= n) or not (1 <= k <= m):
            erros.append(f'missao invalida ({c},{k})')
            continue
        t = tau[c][k - 1]
        if t < 0:
            erros.append(f'combinacao inviavel em tau ({c},{k})')
            continue
        if ini is None or fim is None or ini < -TOL or abs((fim - ini) - t) > TOL * max(1.0, t):
            erros.append(f'horario/duracao inconsistente ({c})')
            continue
        td = max(td, fim)
        if fim > ini:
            eventos.append((ini, 1, k))
            eventos.append((fim, 0, -k))
    eventos.sort()
    uso = pico = 0
    for _, _, d in eventos:
        uso += d
        pico = max(pico, uso)
        if uso > m:
            erros.append('frota excedida')
            break
    mk = max(float(tc), td)
    for nome, valor in (('makespan', mk), ('tempo_caminhao', float(tc)), ('tempo_drones', td)):
        inf = solucao.get(nome)
        if inf is not None and abs(inf - valor) > TOL * max(1.0, abs(valor)):
            erros.append(f'{nome} informado {inf} difere do recalculado {valor}')
    return {'viavel': not erros, 'erros': erros[:10], 'makespan': mk, 'tempo_caminhao': float(tc),
            'tempo_drones': td, 'pico_drones': pico}


def atribuir_drones(missoes: list, m: int) -> list:
    """Atribui identificadores 1..m aos drones de cada missao (varredura no tempo).
    Existe atribuicao sempre que a capacidade e respeitada."""
    ordem = sorted(range(len(missoes)), key=lambda i: (missoes[i][2], missoes[i][3]))
    livres_em = [0.0] * (m + 1)
    saida = [None] * len(missoes)
    for i in ordem:
        c, k, ini, fim = missoes[i]
        disponiveis = [d for d in range(1, m + 1) if livres_em[d] <= ini + TOL]
        if len(disponiveis) < k:
            return []
        ids = disponiveis[:k]
        for d in ids:
            livres_em[d] = fim
        saida[i] = {'cliente': c, 'drones': k, 'inicio': ini, 'fim': fim, 'ids_drones': ids}
    return saida
