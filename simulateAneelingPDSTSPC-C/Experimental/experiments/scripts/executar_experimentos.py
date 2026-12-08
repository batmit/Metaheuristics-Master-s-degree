#!/usr/bin/env python3
"""Executor geral dos experimentos do PDSTSP-C.

Exemplos:
  python experiments/scripts/executar_experimentos.py --profile quick
  python experiments/scripts/executar_experimentos.py --profile full --resume
  python experiments/scripts/executar_experimentos.py --profile full --only ablacao --resume
  python experiments/scripts/executar_experimentos.py --profile full --consolidate-only
  python experiments/scripts/executar_experimentos.py --profile full --listar

Cada execucao e gravada imediatamente em results/<perfil>/brutos/<categoria>.jsonl
(checkpoint). A retomada pula tarefas concluidas e verifica a compatibilidade de
configuracao, codigo e instancias; nunca mistura configuracoes diferentes."""
from __future__ import annotations

import argparse
import itertools
import math
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ambiente  # noqa: E402
import estatistica as E  # noqa: E402
import instancias_derivadas  # noqa: E402
from comum import (EXP, FONTES_ALGORITMO, FONTES_MOTOR, MOTOR, RAIZ, RESULTADOS, agora_iso,  # noqa: E402
                   anexar_jsonl, carregar_config, catalogo_instancias, escrever_json, executar_motor,
                   formatar_duracao, id_tarefa, json_canonico, ler_jsonl, sha256_arquivo, sha256_texto)

VERSAO_INFRA = '1.1.0'
# Arquivos que definem QUAIS tarefas rodam e COMO: mudam o hash de execucao (retomada recusada).
SCRIPTS_EXECUCAO = ['experiments/scripts/executar_experimentos.py', 'experiments/scripts/comum.py',
                    'experiments/scripts/instancias_derivadas.py', 'experiments/scripts/validacao_py.py',
                    'experiments/config/base.json', 'experiments/config/perfil_quick.json',
                    'experiments/config/perfil_standard.json', 'experiments/config/perfil_full.json',
                    'experiments/tests/teste_estatistica.py', 'experiments/tests/teste_regressao_original.py']
# Arquivos que so afetam a consolidacao/analise: registrados, nao bloqueiam a retomada.
SCRIPTS_ANALISE = ['experiments/scripts/consolidar.py', 'experiments/scripts/estatistica.py',
                   'experiments/scripts/ambiente.py', 'experiments/scripts/estimar_custo.py',
                   'experiments/scripts/compilar.py']

CATEGORIAS = ['validacao', 'instancias', 'construtivos', 'calibracao', 'comparacao', 'branch_bound',
              'ablacao', 'vizinhancas', 'convergencia', 'sensibilidade']


class Incompatibilidade(Exception):
    pass


class Executor:
    def __init__(self, cfg: dict, pasta: Path, paralelo: int = 1, repetir_falhas: bool = False,
                 simular: bool = False):
        self.cfg = cfg
        self.pasta = pasta
        self.brutos = pasta / 'brutos'
        self.paralelo = max(1, paralelo)
        self.repetir_falhas = repetir_falhas
        self.simular = simular              # apenas contar tarefas (--listar)
        self.contagem: dict[str, int] = {}
        self.simuladas: dict[str, dict] = {}
        self.esperadas: dict[str, set] = {}       # ids unicos esperados por categoria
        self.versao_infra = None
        self.catalogo = {c['nome']: c for c in catalogo_instancias()}
        self.trava = threading.Lock()
        self._padroes = None
        self.notas: dict[str, list[str]] = {}

    # ------------------------------------------------------------ apoio
    def nota(self, categoria: str, texto: str) -> None:
        if texto in self.notas.get(categoria, []):
            return
        self.notas.setdefault(categoria, []).append(texto)
        print(f'  [nota:{categoria}] {texto}')

    def padroes(self) -> dict:
        if self._padroes is None:
            r = executar_motor(['padroes'], 30)
            if r['status'] != 'ok':
                raise SystemExit('Nao foi possivel ler os parametros padrao do motor: ' + str(r['erro']))
            self._padroes = r['saida']['parametros']
        return self._padroes

    def normalizar_param(self, param: dict) -> dict:
        """Mantem apenas valores diferentes do padrao (forma canonica)."""
        base = self.padroes()
        saida = {}
        for k, v in param.items():
            if k not in base:
                raise SystemExit(f'Parametro desconhecido: {k}')
            padrao = base[k]
            if isinstance(padrao, bool):
                v = bool(v)
            elif isinstance(padrao, int):
                v = int(v)
            else:
                v = float(v)
            if v != padrao:
                saida[k] = v
        return dict(sorted(saida.items()))

    def instancias(self, chave: str) -> list[dict]:
        valor = self.cfg['instancias'][chave]
        if valor == 'todas':
            return list(self.catalogo.values())
        if valor == 'principal':
            return self.instancias('principal')
        faltando = [n for n in valor if n not in self.catalogo]
        if faltando:
            raise SystemExit(f'Instancias desconhecidas em {chave}: {faltando}')
        return [self.catalogo[n] for n in valor]

    def sementes(self, n: int, lista: str = 'avaliacao') -> list[int]:
        s = self.cfg['sementes'][lista]
        if n > len(s):
            raise SystemExit(f'Pedidas {n} sementes, lista {lista} tem {len(s)}')
        return s[:n]

    def timeout(self, segundos: float) -> float:
        ex = self.cfg['execucao']
        return ex['fator_timeout'] * segundos + ex['margem_timeout_s']

    @staticmethod
    def args_param(param: dict) -> list[str]:
        saida = []
        for k, v in sorted(param.items()):
            if isinstance(v, bool):
                v = int(v)
            saida += ['--param', f'{k}={v}']
        return saida

    def tarefa(self, categoria: str, meta: dict, args: list, timeout: float, tipo: str = 'motor') -> dict:
        args = [str(a) for a in args]
        return {'id': id_tarefa({'categoria': categoria, 'tipo': tipo, 'meta': meta, 'args': args}),
                'categoria': categoria, 'tipo': tipo, 'meta': meta, 'args': args, 'timeout': timeout}

    def tarefa_sa(self, categoria, meta, inst, semente, param, inicial='nn2opt', extra=(), limite=None,
                  orcamento=None):
        p = dict(param)
        if limite is not None:
            p['limiteSegundos'] = limite
        p = self.normalizar_param(p)
        args = ['sa', '--instancia', inst['arquivo'], '--tau', inst['arquivo_tau'], '--semente', semente,
                '--inicial', inicial, *self.args_param(p), *extra]
        lim = limite if limite is not None else self.padroes()['limiteSegundos']
        dur = lim
        if orcamento:
            args += ['--orcamento-segundos', f'{orcamento:.6g}']
            dur = orcamento
        meta = {**meta, 'instancia': inst['nome'], 'semente': semente, 'inicial': inicial,
                'parametros_alterados': p, 'id_config': sha256_texto(json_canonico({'p': p, 'i': inicial}))[:12]}
        return self.tarefa(categoria, meta, args, self.timeout(dur + 10))

    def tarefa_construtivo(self, categoria, meta, inst, metodo, semente, prazo):
        args = ['construir', '--instancia', inst['arquivo'], '--tau', inst['arquivo_tau'], '--metodo', metodo,
                '--semente', semente, '--prazo-segundos', prazo]
        meta = {**meta, 'instancia': inst['nome'], 'semente': semente}
        return self.tarefa(categoria, meta, args, self.timeout(prazo))

    # ------------------------------------------------------------ execucao
    def executar(self, categoria: str, tarefas: list[dict]) -> list[dict]:
        unicas = list({t['id']: t for t in tarefas}.values())
        if self.simular:
            vistos = self.simuladas.setdefault(categoria, {})
            for t in unicas:
                vistos[t['id']] = t
            self.contagem[categoria] = len(vistos)
            return []
        esperadas = self.esperadas.setdefault(categoria, set())
        esperadas.update(t['id'] for t in unicas)
        self.contagem[categoria] = len(esperadas)   # contagem por ids unicos (reaproveitamento entre etapas)
        self.brutos.mkdir(parents=True, exist_ok=True)
        arquivo = self.brutos / f'{categoria}.jsonl'
        feitos = {r['id']: r for r in ler_jsonl(arquivo)}
        pendentes = [t for t in unicas if t['id'] not in feitos or
                     (self.repetir_falhas and feitos[t['id']]['status'] != 'ok')]
        total, ja = len(unicas), len(unicas) - len(pendentes)
        print(f'[{categoria}] {total} tarefas; {ja} ja concluidas; {len(pendentes)} pendentes')
        inicio = time.monotonic()
        feitas = [0]

        def rodar(t):
            if t['tipo'] == 'motor':
                r = executar_motor(t['args'], t['timeout'])
            else:
                r = executar_script(t['args'], t['timeout'])
            registro = {'id': t['id'], 'categoria': categoria, 'tipo': t['tipo'], 'meta': t['meta'],
                        'args': t['args'], 'concluido_em': agora_iso(), 'versao_infra': self.versao_infra, **r}
            with self.trava:
                anexar_jsonl(arquivo, registro)
                feitos[t['id']] = registro
                feitas[0] += 1
                dec = time.monotonic() - inicio
                rest = dec / feitas[0] * (len(pendentes) - feitas[0])
                m = t['meta']
                rot = ' '.join(str(m.get(k)) for k in ('algoritmo', 'variante', 'instancia', 'semente') if m.get(k) is not None)
                print(f'  [{categoria}] {ja + feitas[0]}/{total} ({100 * (ja + feitas[0]) / max(total, 1):.0f}%) '
                      f'{rot[:70]} | {r["status"]} {r["duracao_processo_s"]:.2f}s | '
                      f'decorrido {formatar_duracao(dec)} | restante ~{formatar_duracao(rest)}', flush=True)
            return registro

        if self.paralelo > 1:
            with ThreadPoolExecutor(self.paralelo) as pool:
                list(pool.map(rodar, pendentes))
        else:
            for t in pendentes:
                rodar(t)
        return [feitos[t['id']] for t in unicas]

    # ------------------------------------------------------- categorias
    def cat_validacao(self):
        c = self.cfg['experimentos']['validacao']
        tarefas = []
        for nome in c['instancias_testes_unitarios']:
            i = self.catalogo[nome]
            tarefas.append(self.tarefa('validacao', {'teste': 'unitarios_c', 'instancia': nome},
                                       ['testes', '--instancia', i['arquivo'], '--tau', i['arquivo_tau']], 300))
        tarefas.append(self.tarefa('validacao', {'teste': 'estatistica_python'},
                                   ['experiments/tests/teste_estatistica.py'], 600, tipo='script'))
        if c.get('regressao_original'):
            args = ['experiments/tests/teste_regressao_original.py'] + (['--rapido'] if c.get('regressao_rapida') else [])
            tarefas.append(self.tarefa('validacao', {'teste': 'regressao_original'}, args, 3600, tipo='script'))
        ex = c['exato']
        destino = self.pasta / 'instancias_derivadas' / 'validacao'
        sementes = ','.join(str(s) for s in self.sementes(ex['sementes']))
        for nome in ex['bases']:
            base = self.catalogo[nome]
            for q in ex['tamanhos']:
                if q >= base['clientes']:
                    continue
                meta_i = self.derivar(base, 'truncar_clientes', q, destino, 0)
                tarefas.append(self.tarefa('validacao', {'teste': 'exato_pequena', 'instancia': meta_i['nome'],
                                                         'instancia_base': nome, 'clientes': q},
                                           ['exato', '--instancia', meta_i['arquivo'], '--tau', meta_i['arquivo_tau'],
                                            '--sementes', sementes, '--max-nos', ex['max_nos']], ex['timeout_s']))
        self.executar('validacao', tarefas)

    def derivar(self, base, transformacao, valor, destino, semente):
        """Gera (ou reutiliza) uma instancia derivada e registra no manifesto."""
        manifesto = self.pasta / 'instancias_derivadas' / 'manifesto.json'
        dados = json.loads(manifesto.read_text(encoding='utf-8')) if manifesto.exists() else {}
        if self.simular:
            return {'nome': f"{base['nome']}__{transformacao}{valor}", 'arquivo': 'x', 'arquivo_tau': 'x',
                    'drones': base['drones'], 'clientes': base['clientes']}
        meta = instancias_derivadas.gerar(base, transformacao, valor, destino, semente)
        anterior = dados.get(meta['nome'])
        if anterior and (anterior['sha256'] != meta['sha256'] or anterior['sha256_tau'] != meta['sha256_tau']):
            raise Incompatibilidade(f"Instancia derivada {meta['nome']} difere da registrada anteriormente")
        dados[meta['nome']] = meta
        manifesto.parent.mkdir(parents=True, exist_ok=True)
        escrever_json(manifesto, dados)
        return meta

    def cat_instancias(self):
        c = self.cfg['experimentos']['instancias']
        tarefas = [self.tarefa('instancias', {'instancia': i['nome']},
                               ['caracterizar', '--instancia', i['arquivo'], '--tau', i['arquivo_tau']], c['timeout_s'])
                   for i in self.catalogo.values()]
        self.executar('instancias', tarefas)

    def cat_construtivos(self):
        c = self.cfg['experimentos']['construtivos']
        algs = self.cfg['algoritmos']
        tarefas = []
        for inst in self.instancias('principal'):
            for nome in c['metodos']:
                a = algs[nome]
                if a.get('deterministico'):
                    for rep, s in enumerate(self.sementes(c['repeticoes_tempo_deterministico'])):
                        tarefas.append(self.tarefa_construtivo('construtivos', {'algoritmo': nome, 'repeticao': rep},
                                                               inst, a['metodo'], s, c['prazo_s']))
                else:
                    for s in self.sementes(c['sementes']):
                        tarefas.append(self.tarefa_construtivo('construtivos', {'algoritmo': nome, 'repeticao': 0},
                                                               inst, a['metodo'], s, c['prazo_s']))
        self.executar('construtivos', tarefas)

    # -------------------------------------------------------- calibracao
    def configs_etapa(self, etapa: dict, incumbente: dict) -> list[dict]:
        params = etapa['parametros']

        def aplicar(base, nome, valor):
            p = dict(base)
            if nome == 'fracoes':
                p['fracaoMinima'], p['fracaoMaxima'] = valor
            else:
                p[nome] = valor
            return p

        configs = []
        if etapa['tipo'] == 'fatorial':
            nomes = list(params)
            for combo in itertools.product(*[params[n] for n in nomes]):
                p = dict(incumbente)
                for n, v in zip(nomes, combo):
                    p = aplicar(p, n, v)
                configs.append(self.normalizar_param(p))
        else:
            configs.append(self.normalizar_param(incumbente))
            for nome, valores in params.items():
                for v in valores:
                    configs.append(self.normalizar_param(aplicar(incumbente, nome, v)))
        unicas = []
        for p in configs:
            if p not in unicas:
                unicas.append(p)
        inc = self.normalizar_param(incumbente)
        if inc not in unicas:
            unicas.insert(0, inc)
        return unicas

    def cat_calibracao(self, executar: bool = True) -> dict | None:
        """Executa (ou apenas recompoe) a calibracao em etapas. Devolve o estado."""
        c = self.cfg['experimentos']['calibracao']
        if not c.get('habilitado', True):
            return None
        base = self.cfg['algoritmos'][c['algoritmo_base']]
        incumbente = self.normalizar_param(base.get('param', {}))
        insts = self.instancias('calibracao')
        principais = {i['nome'] for i in self.instancias('principal')}
        sobrepostas = sorted(principais & {i['nome'] for i in insts})
        sementes = self.sementes(c['sementes'], 'calibracao')
        alfa = self.cfg['estatistica']['alfa']
        estado = {'instancias': [i['nome'] for i in insts], 'sementes': sementes, 'etapas': [],
                  'sobreposicao_com_avaliacao': sobrepostas, 'completa': True,
                  'configuracao_inicial': incumbente, 'selecao': c['selecao']}
        for etapa in c['etapas']:
            configs = self.configs_etapa(etapa, incumbente)
            tarefas = []
            for p in configs:
                for inst in insts:
                    for s in sementes:
                        # A etapa nao entra no id: a incumbente e reaproveitada entre etapas.
                        tarefas.append(self.tarefa_sa('calibracao', {'algoritmo': 'SA_CALIBRACAO'},
                                                      inst, s, p, base.get('inicial', 'nn2opt'), limite=c['limite_segundos']))
            if self.simular:
                self.executar('calibracao', tarefas)
                continue
            if executar:
                registros = self.executar('calibracao', tarefas)
            else:
                feitos = {r['id']: r for r in ler_jsonl(self.brutos / 'calibracao.jsonl')}
                registros = [feitos.get(t['id']) for t in tarefas]
            if any(r is None or r['status'] != 'ok' for r in registros):
                estado['completa'] = False
                faltam = sum(1 for r in registros if r is None)
                estado['etapas'].append({'nome': etapa['nome'], 'status': 'incompleta', 'tarefas_ausentes': faltam,
                                         'falhas': sum(1 for r in registros if r is not None and r['status'] != 'ok')})
                if any(r is None for r in registros):
                    break
            resultado = avaliar_etapa(configs, incumbente, registros, insts, self.catalogo, alfa,
                                      c['selecao'], len(sementes))
            resultado['nome'] = etapa['nome']
            resultado['tipo'] = etapa['tipo']
            resultado['parametros_variados'] = etapa['parametros']
            estado['etapas'].append(resultado)
            incumbente = resultado['vencedora']
        estado['configuracao_final'] = incumbente if estado['completa'] else None
        if executar and hasattr(self, '_cal_cache'):
            del self._cal_cache
        if not self.simular:
            escrever_json(self.pasta / 'calibracao_estado.json', estado)
        return estado

    def config_calibrada(self) -> dict | None:
        if not hasattr(self, '_cal_cache'):
            self._cal_cache = self._config_calibrada()
        return self._cal_cache

    def _config_calibrada(self) -> dict | None:
        arq = self.pasta / 'calibracao_estado.json'
        if self.simular:
            return {'perturbacaoCaminhao': 8, '_simulada': True}
        estado = self.cat_calibracao(executar=False) if (self.brutos / 'calibracao.jsonl').exists() else None
        if estado and estado.get('completa'):
            return estado['configuracao_final']
        if arq.exists() and not estado:
            e = json.loads(arq.read_text(encoding='utf-8'))
            return e.get('configuracao_final')
        return None

    def resolver_algoritmo(self, nome: str, categoria: str) -> tuple[dict, str] | None:
        """Devolve (parametros, inicial) ou None se indisponivel/duplicado."""
        algs = self.cfg['algoritmos']
        if nome == 'SA_HIBRIDO_CALIBRADO':
            cal = self.config_calibrada()
            if cal is None:
                self.nota(categoria, 'SA_HIBRIDO_CALIBRADO omitido: calibracao incompleta ou nao executada')
                return None
            cal = {k: v for k, v in cal.items() if not k.startswith('_')}
            if cal == self.normalizar_param(algs['SA_HIBRIDO'].get('param', {})):
                self.nota(categoria, 'SA_HIBRIDO_CALIBRADO omitido: a calibracao manteve exatamente a configuracao padrao (SA_HIBRIDO)')
                return None
            return cal, algs['SA_HIBRIDO'].get('inicial', 'nn2opt')
        a = algs[nome]
        return a.get('param', {}), a.get('inicial', 'nn2opt')

    def referencia_proposta(self, categoria: str, usar_calibrado: bool) -> tuple[dict, str, str]:
        if usar_calibrado:
            r = self.resolver_algoritmo('SA_HIBRIDO_CALIBRADO', categoria)
            if r is not None:
                return r[0], r[1], 'SA_HIBRIDO_CALIBRADO'
        a = self.cfg['algoritmos']['SA_HIBRIDO']
        return a.get('param', {}), a.get('inicial', 'nn2opt'), 'SA_HIBRIDO'

    # -------------------------------------------------------- comparacao
    def orcamento(self, inst, o) -> float:
        return min(o['maximo_s'], max(o['minimo_s'], o['segundos_por_cliente'] * inst['clientes']))

    def cat_comparacao(self):
        c = self.cfg['experimentos']['comparacao']
        tarefas = []
        if c['criterio_original'].get('habilitado', True):
            for nome in c['algoritmos_sa']:
                r = self.resolver_algoritmo(nome, 'comparacao')
                if r is None:
                    continue
                for inst in self.instancias('principal'):
                    for s in self.sementes(c['sementes']):
                        tarefas.append(self.tarefa_sa('comparacao', {'algoritmo': nome, 'regime': 'criterio_original'},
                                                      inst, s, r[0], r[1], limite=c['criterio_original']['limite_segundos']))
        ti = c['tempo_igual']
        if ti.get('habilitado', True):
            for nome in ti['algoritmos']:
                r = self.resolver_algoritmo(nome, 'comparacao')
                if r is None:
                    continue
                for inst in self.instancias('principal'):
                    t = self.orcamento(inst, ti['orcamento'])
                    for s in self.sementes(ti['sementes']):
                        tarefas.append(self.tarefa_sa('comparacao', {'algoritmo': nome, 'regime': 'tempo_igual',
                                                                     'orcamento_s': t},
                                                      inst, s, r[0], r[1], extra=['--solucao', '1'], orcamento=t))
        self.executar('comparacao', tarefas)

    def cat_branch_bound(self):
        c = self.cfg['experimentos']['branch_bound']
        tarefas = []
        for inst in self.instancias('branch_bound'):
            for s in self.sementes(c['sementes']):
                args = ['bb', '--instancia', inst['arquivo'], '--tau', inst['arquivo_tau'], '--semente', s,
                        '--bb-segundos', c['bb_segundos'], '--nos', ','.join(str(n) for n in c['nos']),
                        '--tsp-total-max', c['tsp_total_max'], '--exato-drones-max', c['exato_drones_max'],
                        '--amostras-ordem', c['amostras_ordem'], '--held-karp-max', c['held_karp_max'],
                        '--sa-limite-segundos', c['sa_limite_segundos']]
                dur = c['sa_limite_segundos'] + c['bb_segundos'] * (len(c['nos']) + 4 + c['amostras_ordem'])
                tarefas.append(self.tarefa('branch_bound', {'algoritmo': 'BB', 'instancia': inst['nome'], 'semente': s},
                                           args, self.timeout(dur)))
        self.executar('branch_bound', tarefas)

    def cat_ablacao(self):
        c = self.cfg['experimentos']['ablacao']
        ref, inicial, nome_ref = self.referencia_proposta('ablacao', c.get('usar_calibrado', False))
        tarefas = []
        for variante, v in c['variantes'].items():
            p = {**ref, **v.get('param', {})}
            ini = v.get('inicial', inicial)
            for inst in self.instancias('ablacao'):
                for s in self.sementes(c['sementes']):
                    tarefas.append(self.tarefa_sa('ablacao', {'algoritmo': nome_ref, 'variante': variante}, inst, s, p, ini))
        oi = c.get('orcamento_igual', {})
        if oi.get('habilitado', False):
            orc = self.cfg['experimentos']['comparacao']['tempo_igual']['orcamento']
            for variante in oi.get('variantes', []):
                v = c['variantes'][variante]
                p = {**ref, **v.get('param', {})}
                ini = v.get('inicial', inicial)
                for inst in self.instancias('ablacao'):
                    t = self.orcamento(inst, orc)
                    for s in self.sementes(oi['sementes']):
                        tarefas.append(self.tarefa_sa('ablacao', {'algoritmo': nome_ref, 'variante': variante,
                                                                  'regime': 'tempo_igual', 'orcamento_s': t},
                                                      inst, s, p, ini, orcamento=t))
        self.executar('ablacao', tarefas)

    def cat_vizinhancas(self):
        c = self.cfg['experimentos']['vizinhancas']
        ref, inicial, nome_ref = self.referencia_proposta('vizinhancas', c.get('usar_calibrado', False))
        tarefas = []
        for inst in self.instancias('vizinhancas'):
            for s in self.sementes(c['sementes']):
                tarefas.append(self.tarefa_sa('vizinhancas', {'algoritmo': nome_ref, 'variante': 'completo_instrumentado'},
                                              inst, s, ref, inicial, extra=['--vizinhancas', '1']))
                tarefas.append(self.tarefa_sa('vizinhancas', {'algoritmo': nome_ref, 'variante': 'completo'},
                                              inst, s, ref, inicial))
                for est in c['estruturas']:
                    tarefas.append(self.tarefa_sa('vizinhancas', {'algoritmo': nome_ref, 'variante': f'sem_{est}',
                                                                  'estrutura_desativada': est},
                                                  inst, s, ref, inicial, extra=['--desativar', est]))
        self.executar('vizinhancas', tarefas)

    def cat_convergencia(self):
        c = self.cfg['experimentos']['convergencia']
        extra = ['--convergencia', '1', '--conv-niveis', c['conv_niveis'], '--conv-segundos', c['conv_segundos'],
                 '--conv-max-pontos', c['max_pontos']]
        tarefas = []
        for nome in c['algoritmos']:
            r = self.resolver_algoritmo(nome, 'convergencia')
            if r is None:
                continue
            for inst in self.instancias('convergencia'):
                for s in self.sementes(c['sementes']):
                    tarefas.append(self.tarefa_sa('convergencia', {'algoritmo': nome}, inst, s, r[0], r[1], extra=extra))
        self.executar('convergencia', tarefas)

    def cat_sensibilidade(self):
        c = self.cfg['experimentos']['sensibilidade']
        destino = self.pasta / 'instancias_derivadas' / 'sensibilidade'
        sem_t = c['semente_transformacao']
        cen = c['cenarios']
        tarefas = []
        for base in self.instancias('sensibilidade_base'):
            caracteristicas = maior_k_viavel(base)
            variantes = [('original', None, dict(base, sintetica_ou_modificada=False))]
            m_orig = base['drones']
            niveis_frota = set(cen.get('frota', [])) | {max(1, int(f * m_orig + 0.5)) for f in cen.get('frota_fracoes', [])}
            for m in sorted(niveis_frota):
                if m < m_orig:          # m == m_orig e a propria instancia original; m > m_orig nao existe em tau_kj
                    variantes.append(('frota', m, None))
            for q in cen.get('clientes', []):
                if q < base['clientes']:
                    variantes.append(('clientes', q, None))
            for f in cen.get('elegiveis', []):
                variantes.append(('elegiveis', f, None))
            for k in cen.get('colaboracao_kmax', []):
                if k < caracteristicas:
                    variantes.append(('colaboracao_kmax', k, None))
            for v in cen.get('velocidade_caminhao', []):
                variantes.append(('velocidade_caminhao', v, None))
            mapa = {'frota': 'frota', 'clientes': 'truncar_clientes', 'elegiveis': 'reduzir_elegiveis',
                    'colaboracao_kmax': 'limitar_colaboracao', 'velocidade_caminhao': 'velocidade_caminhao'}
            for fator, valor, inst in variantes:
                if inst is None:
                    inst = self.derivar(base, mapa[fator], valor, destino, sem_t)
                meta = {'instancia_base': base['nome'], 'fator': fator, 'nivel': valor, 'drones_originais': base['drones'],
                        'drones_cenario': valor if fator == 'frota' else base['drones']}
                for nome in c['algoritmos']:
                    a = self.cfg['algoritmos'].get(nome)
                    if a and a['tipo'] == 'construtivo':
                        for s in self.sementes(1 if a.get('deterministico') else c['sementes']):
                            tarefas.append(self.tarefa_construtivo('sensibilidade', {**meta, 'algoritmo': nome},
                                                                   inst, a['metodo'], s, 300))
                        continue
                    r = self.resolver_algoritmo(nome, 'sensibilidade')
                    if r is None:
                        continue
                    for s in self.sementes(c['sementes']):
                        tarefas.append(self.tarefa_sa('sensibilidade', {**meta, 'algoritmo': nome}, inst, s, r[0], r[1]))
        self.executar('sensibilidade', tarefas)


def maior_k_viavel(inst: dict) -> int:
    d = instancias_derivadas.ler(RAIZ / inst['arquivo'], RAIZ / inst['arquivo_tau'])
    return max((k + 1 for v in d.tau.values() for k, t in enumerate(v) if t >= 0), default=0)


def executar_script(args: list[str], timeout: float) -> dict:
    inicio = time.monotonic()
    try:
        p = subprocess.run([sys.executable, *args], cwd=RAIZ, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'status': 'timeout', 'codigo': None, 'duracao_processo_s': time.monotonic() - inicio,
                'saida': None, 'stderr': '', 'erro': f'timeout {timeout} s'}
    saida = None
    for linha in reversed(p.stdout.splitlines()):
        try:
            saida = json.loads(linha)
            break
        except json.JSONDecodeError:
            continue
    return {'status': 'ok' if p.returncode == 0 and saida is not None else 'falha', 'codigo': p.returncode,
            'duracao_processo_s': time.monotonic() - inicio, 'saida': saida, 'stderr': p.stderr[-4000:],
            'erro': None if p.returncode == 0 else f'codigo {p.returncode}'}


def execucao_valida(r: dict | None) -> tuple[bool, str]:
    """Execucao concluida, viavel pelos dois validadores e consistente."""
    import validacao_py
    if r is None:
        return False, 'ausente'
    if r['status'] != 'ok':
        return False, f"status {r['status']}"
    s = r.get('saida') or {}
    val, sol = s.get('validacao') or {}, s.get('solucao')
    if not val.get('viavel'):
        return False, 'invalida (validador C)'
    if sol is None:
        return False, 'sem solucao registrada'
    v = validacao_py.validar(_arg(r, '--instancia'), _arg(r, '--tau'), sol)
    if not v['viavel']:
        return False, 'invalida (validador Python)'
    mk = s.get('melhor_makespan')
    if mk is None or abs(mk - val.get('makespan_recalculado', math.inf)) > 1e-6 * max(1.0, abs(mk)):
        return False, 'makespan informado inconsistente'
    return True, 'ok'


def _arg(r, nome):
    a = r.get('args', [])
    return next((a[i + 1] for i in range(len(a) - 1) if a[i] == nome), None)


def avaliar_etapa(configs, incumbente, registros, insts, catalogo, alfa, selecao, n_sementes) -> dict:
    """Resumo por configuracao, elegibilidade e escolha da vencedora pelo criterio configurado."""
    ids = [json_canonico(p) for p in configs]
    inc_id = json_canonico(incumbente)
    por_cfg = {i: {} for i in ids}
    problemas = {i: [] for i in ids}
    for r in registros:
        if r is None:
            continue
        p = {k: v for k, v in r['meta']['parametros_alterados'].items() if k != 'limiteSegundos'}
        cid = json_canonico(p)
        if cid not in por_cfg:
            continue
        ok, motivo = execucao_valida(r)
        if ok:
            por_cfg[cid].setdefault(r['meta']['instancia'], []).append(r['saida'])
        else:
            problemas[cid].append({'instancia': r['meta']['instancia'], 'semente': r['meta']['semente'], 'motivo': motivo})
    metrica = selecao.get('metrica_robustez', 'dp_medio_rpd_por_instancia')
    resumos, matriz = [], []
    for cid, p in zip(ids, configs):
        rpd_inst, rob_inst, tempos, todos_rpd, todos_mk, melhorias = [], [], [], [], [], []
        incompletas = []
        for inst in insts:
            ub = float(inst['referencia']['ub_2025'])
            execs = por_cfg[cid].get(inst['nome'], [])
            if len(execs) < n_sementes:
                incompletas.append(inst['nome'])
            if not execs:
                rpd_inst.append(None)
                rob_inst.append(None)
                continue
            rpds = [100 * (e['melhor_makespan'] - ub) / ub for e in execs]
            rpd_inst.append(E.media(rpds))
            if metrica == 'pior_rpd_medio':
                rob_inst.append(max(rpds))
            elif metrica == 'iqr_medio_rpd':
                rob_inst.append(E.quantil(rpds, .75) - E.quantil(rpds, .25))
            else:
                rob_inst.append(E.desvio(rpds) if len(rpds) > 1 else 0.0)
            todos_rpd += rpds
            todos_mk += [e['melhor_makespan'] for e in execs]
            tempos += [e['tempo_total_s'] for e in execs]
            melhorias += [100 * (e['makespan_inicial'] - e['melhor_makespan']) / e['makespan_inicial'] for e in execs]
        elegivel = not incompletas and not problemas[cid]
        matriz.append(rpd_inst)
        resumos.append({'parametros_alterados': p, 'incumbente': cid == inc_id, 'elegivel': elegivel,
                        'motivos_inelegibilidade': ([f'execucoes validas insuficientes em {incompletas}'] if incompletas else [])
                                                   + [f"{x['instancia']}/{x['semente']}: {x['motivo']}" for x in problemas[cid]],
                        'execucoes_validas': len(todos_rpd), 'rpd_bks_por_instancia': rpd_inst,
                        'rpd_bks': E.resumo(todos_rpd), 'makespan': E.resumo(todos_mk),
                        'robustez': {'metrica': metrica, 'valor': E.media([v for v in rob_inst if v is not None]),
                                     'por_instancia': rob_inst},
                        'tempo_medio_s': E.media(tempos), 'taxa_melhoria_media_percent': E.media(melhorias)})
    eleg = [k for k, r in enumerate(resumos) if r['elegivel']]
    completas = [j for j in range(len(insts)) if all(matriz[k][j] is not None for k in eleg)]
    blocos = [[matriz[k][j] for k in eleg] for j in completas]
    fr = E.friedman(blocos) if len(eleg) > 1 and blocos else {'ranks_medios': [1.0] * len(eleg), 'p_valor': None}
    for k in range(len(resumos)):
        resumos[k]['rank_medio'] = None
    for k, rk in zip(eleg, fr.get('ranks_medios') or []):
        resumos[k]['rank_medio'] = rk
    inc = ids.index(inc_id)
    decisao = {'modo': selecao['modo'], 'incumbente': incumbente, 'configuracoes_elegiveis': len(eleg),
               'configuracoes_inelegiveis': len(resumos) - len(eleg)}

    def valor(k, crit):
        r = resumos[k]
        return {'rank_medio': r['rank_medio'], 'rpd_medio': r['rpd_bks']['media'],
                'robustez': r['robustez']['valor'], 'tempo_medio': r['tempo_medio_s']}[crit]

    tol = selecao.get('tolerancias', {})
    criterios = selecao.get('criterios_ranking', ['rank_medio', 'rpd_medio', 'robustez', 'tempo_medio'])

    def melhor_que(a, b):
        for crit in criterios:
            va, vb = valor(a, crit), valor(b, crit)
            if va is None or vb is None:
                continue
            if abs(va - vb) > tol.get(crit, 0.0) + 1e-12:
                return va < vb, crit
        return False, 'empate_total'

    if not eleg:
        vencedora, decisao['regra'] = incumbente, 'nenhuma configuracao elegivel: incumbente mantida (verificar falhas)'
    else:
        ordem = [inc] + [k for k in eleg if k != inc] if inc in eleg else list(eleg)
        cand = ordem[0]
        for k in ordem[1:]:
            ganha, _ = melhor_que(k, cand)
            if ganha:
                cand = k
        decisao['melhor_pelo_ranking_lexicografico'] = configs[cand]
        decisao['classificacao'] = [{'parametros_alterados': configs[k], **{c: valor(k, c) for c in criterios}}
                                    for k in sorted(eleg, key=lambda k: tuple(1e18 if valor(k, c) is None else valor(k, c) for c in criterios))]
        if cand != inc and inc in eleg:
            x = [matriz[cand][j] for j in completas]
            y = [matriz[inc][j] for j in completas]
            decisao['wilcoxon_candidata_vs_incumbente'] = E.wilcoxon_pareado(x, y, 1e-9)
            _, decidido = melhor_que(cand, inc)
            decisao['criterio_que_decidiu'] = decidido
        if selecao['modo'] == 'conservador_wilcoxon':
            w = decisao.get('wilcoxon_candidata_vs_incumbente') or {}
            menor = cand != inc and (resumos[cand]['rpd_bks']['media'] or 0) < (resumos[inc]['rpd_bks']['media'] or 0) - 1e-9
            if inc not in eleg:
                vencedora, decisao['regra'] = configs[cand], 'incumbente inelegivel: adota-se a melhor elegivel'
            elif menor and w.get('p_valor') is not None and w['p_valor'] < alfa:
                vencedora, decisao['regra'] = configs[cand], 'conservador: candidata com RPD medio menor e Wilcoxon significativo'
            else:
                vencedora, decisao['regra'] = incumbente, 'conservador: incumbente mantida (sem significancia ou RPD medio nao menor)'
        else:
            vencedora = configs[cand]
            decisao['regra'] = ('ranking: incumbente permanece a melhor (ou empata em todos os criterios)' if cand == inc else
                                f"ranking: nova configuracao adotada (decidido por {decisao.get('criterio_que_decidiu', 'ranking')}); testes registrados, nao exigidos")
    return {'status': 'concluida', 'configuracoes': resumos, 'friedman_entre_elegiveis': fr, 'decisao': decisao,
            'vencedora': vencedora, 'blocos_usados': len(completas)}


# ---------------------------------------------------------------- manifesto
def assinatura(cfg: dict) -> dict:
    fontes = {f: sha256_arquivo(RAIZ / f) for f in FONTES_ALGORITMO + FONTES_MOTOR}
    inst = {}
    for c in catalogo_instancias():
        inst[c['nome']] = [sha256_arquivo(RAIZ / c['arquivo']), sha256_arquivo(RAIZ / c['arquivo_tau'])]
    execucao = {f: sha256_arquivo(RAIZ / f) for f in SCRIPTS_EXECUCAO if (RAIZ / f).exists()}
    analise = {f: sha256_arquivo(RAIZ / f) for f in SCRIPTS_ANALISE if (RAIZ / f).exists()}
    a = {
        'perfil': cfg['perfil'],
        'versao_infra': VERSAO_INFRA,
        'hash_configuracao': sha256_texto(json_canonico(cfg)),
        'hash_fontes': sha256_texto(json_canonico(fontes)),
        'fontes': fontes,
        'hash_scripts_execucao': sha256_texto(json_canonico(execucao)),
        'scripts_execucao': execucao,
        'hash_scripts_analise': sha256_texto(json_canonico(analise)),
        'scripts_analise': analise,
        'hash_instancias': sha256_texto(json_canonico(inst)),
        'sha256_motor': sha256_arquivo(MOTOR) if MOTOR.exists() else None,
    }
    a['versao_execucao'] = VERSAO_INFRA + ':' + sha256_texto(json_canonico(
        [a['hash_configuracao'], a['hash_fontes'], a['hash_scripts_execucao'], a['hash_instancias']]))[:16]
    return a


def preparar_pasta(pasta: Path, cfg: dict, retomar: bool, nova: bool, paralelo: int) -> dict:
    manifesto = pasta / 'manifest.json'
    atual = assinatura(cfg)
    if manifesto.exists():
        antigo = json.loads(manifesto.read_text(encoding='utf-8'))
        if nova:
            destino = pasta.with_name(pasta.name + '_arquivado_' + time.strftime('%Y%m%d_%H%M%S'))
            pasta.rename(destino)
            print(f'Resultados anteriores arquivados em {destino}')
        elif not retomar:
            raise Incompatibilidade(f'Ja existem resultados em {pasta}. Use --resume para continuar, '
                                    '--nova-execucao para arquivar e recomecar, ou --results-dir para outra pasta.')
        else:
            diferencas = [k for k in ('perfil', 'versao_infra', 'hash_configuracao', 'hash_fontes',
                                      'hash_scripts_execucao', 'hash_instancias')
                          if antigo['assinatura'].get(k) != atual[k]]
            if diferencas:
                detalhes = []
                for chave in ('fontes', 'scripts_execucao'):
                    detalhes += [f for f, h in atual[chave].items() if (antigo['assinatura'].get(chave) or {}).get(f) != h]
                raise Incompatibilidade('Retomada recusada: configuracao/codigo/instancias mudaram desde o inicio '
                                        f'({", ".join(diferencas)}; arquivos: {detalhes}). Os resultados nao serao '
                                        'misturados. Use --nova-execucao ou outra --results-dir.')
            if antigo['assinatura'].get('sha256_motor') != atual['sha256_motor']:
                print('AVISO: o binario do motor foi recompilado (fontes identicas). Registrado no manifesto.')
            if antigo['assinatura'].get('hash_scripts_analise') != atual['hash_scripts_analise']:
                print('AVISO: scripts de analise/consolidacao mudaram; nao afetam os resultados brutos. Registrado no manifesto.')
            antigo.setdefault('retomadas', []).append({'em': agora_iso(), 'sha256_motor': atual['sha256_motor'],
                                                       'hash_scripts_analise': atual['hash_scripts_analise'],
                                                       'paralelo': paralelo})
            escrever_json(manifesto, antigo)
            return antigo
    pasta.mkdir(parents=True, exist_ok=True)
    dados = {'criado_em': agora_iso(), 'assinatura': atual, 'configuracao': cfg,
             'ambiente_inicial': ambiente.coletar(paralelo), 'paralelo': paralelo, 'retomadas': []}
    escrever_json(manifesto, dados)
    return dados


class Trava:
    def __init__(self, pasta: Path):
        self.arquivo = pasta / '.trava'

    def __enter__(self):
        if self.arquivo.exists():
            try:
                pid = int(self.arquivo.read_text().strip())
            except ValueError:
                pid = None
            if pid and pid != os.getpid() and processo_vivo(pid):
                raise Incompatibilidade(f'Outra execucao (PID {pid}) esta usando {self.arquivo.parent}.')
        self.arquivo.write_text(str(os.getpid()))
        return self

    def __exit__(self, *exc):
        try:
            self.arquivo.unlink()
        except OSError:
            pass


def processo_vivo(pid: int) -> bool:
    if os.name == 'nt':
        r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}'], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def atualizar_progresso(pasta: Path, categoria: str, estado: str, executor: Executor | None = None, **extra):
    arq = pasta / 'progresso.json'
    dados = json.loads(arq.read_text(encoding='utf-8')) if arq.exists() else {}
    item = dados.get(categoria, {})
    item.update(estado=estado, atualizado_em=agora_iso(), **extra)
    if executor and categoria in executor.notas:
        item['notas'] = executor.notas[categoria]
    dados[categoria] = item
    escrever_json(arq, dados)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--profile', '-p', default='quick', choices=['quick', 'standard', 'full'])
    ap.add_argument('--resume', action='store_true', help='retoma uma execucao interrompida')
    ap.add_argument('--consolidate-only', action='store_true', help='apenas consolida os resultados existentes')
    ap.add_argument('--only', default=None, help='categorias separadas por virgula: ' + ','.join(CATEGORIAS))
    ap.add_argument('--results-dir', default=None)
    ap.add_argument('--nova-execucao', action='store_true', help='arquiva a pasta existente e recomeca')
    ap.add_argument('--paralelo', type=int, default=None, help='execucoes simultaneas (padrao: 1, sequencial)')
    ap.add_argument('--repetir-falhas', action='store_true')
    ap.add_argument('--listar', action='store_true', help='conta as tarefas do perfil sem executar')
    ap.add_argument('--sem-consolidar', action='store_true')
    args = ap.parse_args()

    cfg = carregar_config(args.profile)
    pasta = Path(args.results_dir).resolve() if args.results_dir else RESULTADOS / args.profile
    paralelo = args.paralelo or cfg['execucao']['paralelo']
    categorias = CATEGORIAS if not args.only else [c.strip() for c in args.only.split(',') if c.strip()]
    for c in categorias:
        if c not in CATEGORIAS:
            raise SystemExit(f'Categoria desconhecida: {c}')

    if not MOTOR.exists():
        print('Motor nao encontrado; compilando...')
        if subprocess.run([sys.executable, str(EXP / 'scripts' / 'compilar.py')], cwd=RAIZ).returncode != 0:
            return 2

    if args.listar:
        ex = Executor(cfg, pasta, simular=True)
        for c in categorias:
            if cfg['experimentos'][c].get('habilitado', True):
                getattr(ex, f'cat_{c}')()
        print(json.dumps(ex.contagem, indent=1))
        print('Total de tarefas:', sum(ex.contagem.values()))
        return 0

    if args.consolidate_only:
        if not (pasta / 'manifest.json').exists():
            raise SystemExit(f'Nao ha resultados em {pasta}')
        import consolidar
        return consolidar.consolidar(pasta)

    try:
        manifesto = preparar_pasta(pasta, cfg, retomar=args.resume or bool(args.only), nova=args.nova_execucao, paralelo=paralelo)
    except Incompatibilidade as e:
        print('ERRO:', e, file=sys.stderr)
        return 3
    ex = Executor(cfg, pasta, paralelo=paralelo, repetir_falhas=args.repetir_falhas or cfg['execucao']['repetir_falhas_ao_retomar'])
    ex.versao_infra = manifesto['assinatura']['versao_execucao']
    print(f'Perfil {args.profile} | resultados em {pasta} | execucoes simultaneas: {paralelo}')
    codigo = 0
    try:
        with Trava(pasta):
            for c in categorias:
                if not cfg['experimentos'][c].get('habilitado', True):
                    atualizar_progresso(pasta, c, 'desabilitado')
                    continue
                atualizar_progresso(pasta, c, 'em_execucao', inicio=agora_iso())
                inicio = time.monotonic()
                try:
                    retorno = getattr(ex, f'cat_{c}')()
                except Incompatibilidade as e:
                    print('ERRO:', e, file=sys.stderr)
                    atualizar_progresso(pasta, c, 'erro', executor=ex, erro=str(e))
                    codigo = 3
                    continue
                registros = ler_jsonl(pasta / 'brutos' / f'{c}.jsonl')
                ids = sorted(ex.esperadas.get(c, set()))
                (pasta / 'esperadas').mkdir(exist_ok=True)
                escrever_json(pasta / 'esperadas' / f'{c}.json', {'categoria': c, 'ids_unicos_esperados': ids,
                                                                 'gerado_em': agora_iso()})
                por_id = {r['id']: r for r in registros}
                ok = sum(1 for i in ids if i in por_id and por_id[i]['status'] == 'ok')
                presentes = sum(1 for i in ids if i in por_id)
                estado = 'executada'
                if c == 'calibracao' and isinstance(retorno, dict) and not retorno.get('completa'):
                    estado = 'incompleta'
                atualizar_progresso(pasta, c, estado, executor=ex, fim=agora_iso(),
                                    duracao_desta_sessao_s=time.monotonic() - inicio,
                                    tarefas=len(ids), tarefas_concluidas_ok=ok, tarefas_com_falha=presentes - ok,
                                    tarefas_ausentes=len(ids) - presentes)
    except KeyboardInterrupt:
        print('\nInterrompido. Os resultados ja gravados estao preservados; retome com --resume.', file=sys.stderr)
        return 130
    except Incompatibilidade as e:
        print('ERRO:', e, file=sys.stderr)
        return 3
    if not args.sem_consolidar:
        import consolidar
        codigo = consolidar.consolidar(pasta) or codigo
    return codigo


if __name__ == '__main__':
    sys.exit(main())
