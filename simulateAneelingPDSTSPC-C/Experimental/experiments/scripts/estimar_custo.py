#!/usr/bin/env python3
"""Estimativa do custo computacional de um perfil (padrao: full).

  python experiments/scripts/estimar_custo.py --medir      # mede nesta maquina (~5-10 min)
  python experiments/scripts/estimar_custo.py --profile full

A medicao executa uma vez SA_HIBRIDO e SA_PURO (criterio original) em cada uma
das 60 instancias, os construtivos estocasticos e o B&B em duas instancias, e
grava experiments/results/medicao_custo/medicoes.jsonl. A estimativa enumera as
tarefas do perfil (sem executa-las) e atribui a cada uma um tempo previsto.
Hipoteses (registradas na saida):
  H1 cada execucao do SA leva o tempo medido para a instancia (uma semente);
     a variacao entre sementes e ignorada;
  H2 configuracoes da calibracao: tempo x fator de niveis ln(1/0,99)/ln(1/alpha)
     x saMax/500 x niveisParada/400 (limitado a 3 e ao teto de tempo) - aproximacao grosseira;
  H3 SA sem hibridizacao usa o tempo medido de SA_PURO; demais variantes, SA_HIBRIDO;
  H4 regime de tempo igual: exatamente o orcamento; instrumentacao de vizinhancas: +5 %;
  H5 instancias derivadas: tempo da instancia base (truncadas: proporcional a q/n);
  H6 B&B: medido em 2 instancias e extrapolado por classe de tamanho;
  H7 execucao sequencial (paralelo=1) e mesma maquina da medicao."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comum import RESULTADOS, carregar_config, catalogo_instancias, executar_motor, anexar_jsonl, ler_jsonl, agora_iso, escrever_json  # noqa: E402

PASTA = RESULTADOS / 'medicao_custo'


def medir(semente: int) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    arq = PASTA / 'medicoes.jsonl'
    feitos = {(r['tipo'], r['instancia']) for r in ler_jsonl(arq)}
    puro = ['--param', 'perturbacaoCaminhao=0', '--param', 'bbPeriodico=0', '--param', 'trocasSimultaneas=0',
            '--param', 'reconstrucaoParcial=0']
    cat = catalogo_instancias()
    tarefas = []
    for c in cat:
        base = ['--instancia', c['arquivo'], '--tau', c['arquivo_tau'], '--semente', str(semente)]
        tarefas += [('SA_HIBRIDO', c, ['sa', *base, '--solucao', '0']), ('SA_PURO', c, ['sa', *base, '--solucao', '0', *puro]),
                    ('REGRET2', c, ['construir', *base, '--metodo', 'regret2']),
                    ('GULOSO', c, ['construir', *base, '--metodo', 'guloso'])]
    for nome in ('24-rc-c', '126-r-c'):
        c = next(x for x in cat if x['nome'] == nome)
        tarefas.append(('BB', c, ['bb', '--instancia', c['arquivo'], '--tau', c['arquivo_tau'], '--semente', str(semente),
                                  '--bb-segundos', '10', '--nos', '1000,10000,100000,0', '--amostras-ordem', '10']))
    for i, (tipo, c, args) in enumerate(tarefas):
        if (tipo, c['nome']) in feitos:
            continue
        r = executar_motor(args, 600)
        anexar_jsonl(arq, {'tipo': tipo, 'instancia': c['nome'], 'clientes': c['clientes'], 'status': r['status'],
                           'duracao_s': r['duracao_processo_s'], 'quando': agora_iso()})
        print(f'{i + 1}/{len(tarefas)} {tipo} {c["nome"]}: {r["duracao_processo_s"]:.2f} s', flush=True)


def modelo():
    med = ler_jsonl(PASTA / 'medicoes.jsonl')
    if not med:
        raise SystemExit('Sem medicoes. Execute antes: python experiments/scripts/estimar_custo.py --medir')
    t = {}
    for r in med:
        if r['status'] == 'ok':
            t[(r['tipo'], r['instancia'])] = r['duracao_s']
    return t, med


def prever(tarefa: dict, t: dict, cfg: dict, cat: dict) -> float:
    m, a = tarefa['meta'], tarefa['args']
    sub = a[0]
    inst = m.get('instancia_base') or m.get('instancia')
    if inst not in cat:  # derivada de validacao
        inst = m.get('instancia_base', inst)
    fator_tam = 1.0
    if m.get('fator') == 'clientes' and m.get('nivel'):
        fator_tam = m['nivel'] / cat[inst]['clientes']
    if sub == 'testes':
        return 1.0
    if sub == 'caracterizar':
        return 0.3
    if sub == 'exato':
        return 3.0
    if tarefa['tipo'] == 'script':
        return 180.0 if 'regressao' in a[0] else 10.0
    if sub == 'construir':
        metodo = a[a.index('--metodo') + 1]
        return {'nn2opt': 0.01}.get(metodo, t.get(('REGRET2' if metodo == 'regret2' else 'GULOSO', inst), 0.2)) * fator_tam + 0.02
    if sub == 'bb':
        bb_s = float(a[a.index('--bb-segundos') + 1])
        ref = t.get(('BB', '24-rc-c' if cat[inst]['clientes'] <= 30 else '126-r-c'), 5 * bb_s)
        escala = bb_s / 10.0
        return t.get(('SA_HIBRIDO', inst), 3.0) + max(0.0, ref - t.get(('SA_HIBRIDO', '24-rc-c' if cat[inst]['clientes'] <= 30 else '126-r-c'), 0)) * escala
    if sub == 'sa':
        if '--orcamento-segundos' in a:
            return float(a[a.index('--orcamento-segundos') + 1]) + 0.05
        p = m.get('parametros_alterados', {})
        puro = p.get('perturbacaoCaminhao') == 0 and p.get('bbPeriodico') is False
        base = t.get(('SA_PURO' if puro else 'SA_HIBRIDO', inst), 3.0)
        alpha = p.get('alpha', 0.99)
        f = (math.log(1 / 0.99) / math.log(1 / alpha)) * p.get('saMax', 500) / 500 * p.get('niveisParada', 400) / 400
        f = min(3.0, max(0.2, f))
        lim = p.get('limiteSegundos', 30)
        v = min(lim, base * f) * fator_tam
        if '--vizinhancas' in a:
            v *= 1.05
        return v + 0.03
    return 1.0


def estimar(perfil: str) -> dict:
    from executar_experimentos import CATEGORIAS, Executor
    cfg = carregar_config(perfil)
    t, med = modelo()
    cat = {c['nome']: c for c in catalogo_instancias()}
    ex = Executor(cfg, RESULTADOS / f'_estimativa_{perfil}', simular=True)
    for c in CATEGORIAS:
        if cfg['experimentos'][c].get('habilitado', True):
            getattr(ex, f'cat_{c}')()
    por_cat = {}
    for c, tarefas in ex.simuladas.items():
        por_cat[c] = {'tarefas': len(tarefas), 'segundos': sum(prever(x, t, cfg, cat) for x in tarefas.values())}
    total = sum(v['segundos'] for v in por_cat.values())
    sa = [v for (k, _), v in t.items() if k == 'SA_HIBRIDO']
    return {'perfil': perfil, 'gerado_em': agora_iso(), 'hipoteses': __doc__.split('Hipoteses (registradas na saida):')[1].strip(),
            'medicoes': {'execucoes': len(med), 'sa_hibrido_tempo_medio_s': sum(sa) / len(sa) if sa else None,
                         'sa_hibrido_tempo_max_s': max(sa) if sa else None},
            'por_categoria': {c: {'tarefas': v['tarefas'], 'horas': round(v['segundos'] / 3600, 2)} for c, v in por_cat.items()},
            'total_tarefas': sum(v['tarefas'] for v in por_cat.values()),
            'total_horas': round(total / 3600, 2),
            'observacao': 'Supoe SA_HIBRIDO_CALIBRADO diferente do padrao (pior caso: se a calibracao mantiver o padrao, essas tarefas sao omitidas e o total cai).'}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--medir', action='store_true')
    ap.add_argument('--semente', type=int, default=978388179)
    ap.add_argument('--profile', default='full', choices=['quick', 'standard', 'full'])
    args = ap.parse_args()
    if args.medir:
        medir(args.semente)
    r = estimar(args.profile)
    escrever_json(RESULTADOS / f'estimativa_custo_{args.profile}.json', r)
    print(json.dumps(r, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
