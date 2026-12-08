"""Geracao de instancias derivadas (sinteticas/modificadas), sempre em pastas
proprias dos resultados. As instancias originais nunca sao alteradas.

Transformacoes admitidas (nao exigem recalcular tau_kj nem inventar dados):
  - truncar_clientes:     mantem o deposito e os primeiros q clientes;
  - frota:                reduz NUM_DRONES para m' <= m e descarta colunas k > m';
  - limitar_colaboracao:  torna inviaveis (-1) as combinacoes com k > kmax;
  - reduzir_elegiveis:    torna inelegiveis (todas as colunas -1) uma fracao
                          sorteada (semente fixa) dos clientes elegiveis;
  - velocidade_caminhao:  multiplica TRUCK_SPEED por um fator.
Nao admitidas: aumentar a frota alem da original, alterar pesos, bateria ou
energia (exigiriam recalcular tau_kj com o modelo energetico, cujo vinculo
exato com as matrizes oficiais nao esta estabelecido no repositorio)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

from comum import RAIZ, caminho_relativo, sha256_arquivo


@dataclass
class DadosInstancia:
    parametros: list[tuple[str, str]]          # linhas "CHAVE, valor" na ordem original
    nos: list[tuple[int, float, float, float]]
    m: int
    tau: dict[int, list[float]] = field(default_factory=dict)   # cliente -> [t_1..t_m]


def ler(arquivo: Path, arquivo_tau: Path) -> DadosInstancia:
    linhas = arquivo.read_text(encoding='utf-8-sig').splitlines()
    parametros, nos, cabecalho = [], [], False
    for linha in linhas:
        s = linha.strip()
        if not s:
            continue
        if not cabecalho:
            if s.startswith('node'):
                cabecalho = True
                continue
            chave, _, valor = s.partition(',')
            parametros.append((chave.strip(), valor.strip()))
            continue
        i, x, y, w = s.split()
        nos.append((int(i), float(x), float(y), float(w)))
    m = int(dict(parametros)['NUM_DRONES'])
    tau = {}
    for linha in arquivo_tau.read_text(encoding='utf-8-sig').splitlines()[1:]:
        if not linha.strip():
            continue
        partes = linha.split()
        tau[int(partes[0])] = [float(v) for v in partes[1:1 + m]]
    return DadosInstancia(parametros, nos, m, tau)


def escrever(d: DadosInstancia, destino: Path, nome: str) -> tuple[Path, Path]:
    destino.mkdir(parents=True, exist_ok=True)
    arq, arq_tau = destino / f'{nome}.txt', destino / f'tau_kj_{nome}.txt'
    params = dict(d.parametros)
    params['NUM_DRONES'] = str(d.m)
    linhas = [f'{k}, {params[k]}' for k, _ in d.parametros]
    linhas.append('node\tx     \ty     \tweight')
    for i, x, y, w in d.nos:
        linhas.append(f'{i:4d}\t{x:6.2f}\t{y:6.2f}\t{w:6.2f}')
    arq.write_text('\n'.join(linhas) + '\n', encoding='utf-8')
    cab = ' request id' + ''.join(f'   {k}-unit' for k in range(1, d.m + 1))
    corpo = [cab]
    for i in range(1, len(d.nos)):
        corpo.append(f'{i:11d}' + ''.join(f' {int(v) if v == int(v) else v:8}' for v in d.tau[i][:d.m]))
    arq_tau.write_text('\n'.join(corpo) + '\n', encoding='utf-8')
    return arq, arq_tau


def truncar_clientes(d: DadosInstancia, q: int) -> DadosInstancia:
    if q >= len(d.nos) - 1:
        raise ValueError('q deve ser menor que o numero de clientes')
    return DadosInstancia(list(d.parametros), d.nos[:q + 1], d.m, {i: list(d.tau[i]) for i in range(1, q + 1)})


def frota(d: DadosInstancia, m_novo: int) -> DadosInstancia:
    if not 1 <= m_novo <= d.m:
        raise ValueError('frota so pode ser reduzida (tau_kj para k > m original nao existe)')
    return DadosInstancia(list(d.parametros), list(d.nos), m_novo, {i: v[:m_novo] for i, v in d.tau.items()})


def limitar_colaboracao(d: DadosInstancia, kmax: int) -> DadosInstancia:
    return DadosInstancia(list(d.parametros), list(d.nos), d.m,
                          {i: [t if k + 1 <= kmax else -1.0 for k, t in enumerate(v)] for i, v in d.tau.items()})


def reduzir_elegiveis(d: DadosInstancia, fracao_mantida: float, semente: int) -> DadosInstancia:
    elegiveis = sorted(i for i, v in d.tau.items() if any(t >= 0 for t in v))
    manter = round(fracao_mantida * len(elegiveis))
    rng = random.Random(semente)
    removidos = set(rng.sample(elegiveis, len(elegiveis) - manter))
    return DadosInstancia(list(d.parametros), list(d.nos), d.m,
                          {i: ([-1.0] * len(v) if i in removidos else list(v)) for i, v in d.tau.items()})


def velocidade_caminhao(d: DadosInstancia, fator: float) -> DadosInstancia:
    params = [(k, (f'{float(v) * fator:.2f}' if k == 'TRUCK_SPEED' else v)) for k, v in d.parametros]
    return DadosInstancia(params, list(d.nos), d.m, {i: list(v) for i, v in d.tau.items()})


def gerar(base: dict, transformacao: str, valor, destino: Path, semente: int = 0) -> dict:
    """Gera uma instancia derivada e devolve metadados com hashes e proveniencia."""
    d = ler(RAIZ / base['arquivo'], RAIZ / base['arquivo_tau'])
    if transformacao == 'truncar_clientes':
        nova, sufixo = truncar_clientes(d, int(valor)), f'q{int(valor)}'
    elif transformacao == 'frota':
        nova, sufixo = frota(d, int(valor)), f'm{int(valor)}'
    elif transformacao == 'limitar_colaboracao':
        nova, sufixo = limitar_colaboracao(d, int(valor)), f'kmax{int(valor)}'
    elif transformacao == 'reduzir_elegiveis':
        nova, sufixo = reduzir_elegiveis(d, float(valor), semente), f'eleg{int(round(100 * float(valor)))}s{semente}'
    elif transformacao == 'velocidade_caminhao':
        nova, sufixo = velocidade_caminhao(d, float(valor)), f'v{int(round(100 * float(valor)))}'
    else:
        raise ValueError(transformacao)
    nome = f"{base['nome']}__{sufixo}"
    arq, arq_tau = escrever(nova, destino, nome)
    elegiveis = sum(1 for v in nova.tau.values() if any(t >= 0 for t in v))
    return {
        'nome': nome, 'sintetica_ou_modificada': True, 'instancia_base': base['nome'],
        'transformacao': transformacao, 'valor': valor, 'semente_transformacao': semente,
        'arquivo': caminho_relativo(arq),
        'arquivo_tau': caminho_relativo(arq_tau),
        'sha256': sha256_arquivo(arq), 'sha256_tau': sha256_arquivo(arq_tau),
        'clientes': len(nova.nos) - 1, 'drones': nova.m, 'clientes_elegiveis': elegiveis,
        'comparavel_com_literatura': False,
    }
