"""Consolida todos os resultados brutos em resultados_artigo_pdstspc.json.

Pode ser executado a qualquer momento (inclusive com experimentos parciais):
  python experiments/scripts/executar_experimentos.py --profile full --consolidate-only
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ambiente  # noqa: E402
import estatistica as E  # noqa: E402
import validacao_py  # noqa: E402
from comum import (RAIZ, agora_iso, catalogo_instancias, escrever_json, familia, ler_jsonl,  # noqa: E402
                   limpar_nao_finitos, sha256_arquivo)

ARQUIVO_FINAL = 'resultados_artigo_pdstspc.json'
CATEGORIAS = ['validacao', 'instancias', 'construtivos', 'calibracao', 'comparacao', 'branch_bound',
              'ablacao', 'vizinhancas', 'convergencia', 'sensibilidade']
ALG_CONSTRUTIVOS = ['NN2OPT', 'GULOSO', 'REGRET2']
TOL = 1e-6
COLS_COMPARACAO = ['instancia', 'algoritmo', 'n_validas', 'n_invalidas', 'melhor', 'media', 'mediana', 'desvio_padrao',
                   'pior', 'rpd_bks_melhor', 'rpd_bks_medio', 'taxa_sucesso_bks', 'tempo_medio_s', 'tempo_ate_melhor_medio_s']
COLS_AGREG = ['algoritmo', 'classe', 'instancias', 'rpd_medio_das_medias', 'rpd_medio_dos_melhores',
              'instancias_com_bks_atingida', 'tempo_medio_s', 'taxa_sucesso_bks_media']
ESCOPOS_OTIMALIDADE = {
    'roteamento_caminhao_conjunto_fixo': 'TSP exato do caminhao para um conjunto FIXO de clientes (B&B do caminhao; conferido com Held-Karp). Nao implica otimalidade do PDSTSP-C.',
    'quantidades_drones_ordem_fixa': 'quantidades de drones otimas para uma ORDEM DE PROCESSAMENTO FIXA (B&B dos drones). Nao e otimalidade do escalonamento geral.',
    'escalonamento_drones_sem_restricao_de_ordem': 'escalonamento otimo de um conjunto fixo de missoes sobre todas as ordens e quantidades (enumeracao semi-ativa independente). Nao implica otimalidade do PDSTSP-C.',
    'pdstspc_completo': 'otimo do problema completo: somente pela enumeracao de todas as particoes (instancias minusculas) ou quando a solucao iguala um limite inferior valido.'}
NOTA_FORA_CALIBRACAO = ('Instancias que NAO participaram da calibracao atual. Nao constituem um conjunto externo '
                        'independente: todas as 60 instancias ja foram usadas no desenvolvimento anterior do projeto.')
OPERACOES_NAO_INTERROMPIVEIS = [
    {'operacao': 'construcao NN2OPT (vizinho mais proximo + 2-opt ate otimo local)', 'controle': 'nenhum prazo interno; excedente registrado'},
    {'operacao': 'construcao GULOSO/REGRET2', 'controle': 'recebe o tempo restante como prazo; verifica entre insercoes; se interrompida devolve a rota NN2OPT ja construida'},
    {'operacao': 'calibracao de T0', 'controle': 'verifica o teto a cada amostra (interrompivel entre amostras)'},
    {'operacao': 'avaliacao de um movimento local ou de um macromovimento LNS', 'controle': 'atomica; o teto e verificado antes de cada iteracao'},
    {'operacao': 'kick + reparo regret-2', 'controle': 'prazo = min(1 s por ativacao, fim do orcamento); verificado entre insercoes'},
    {'operacao': 'B&B periodico da elite e B&B por estagnacao', 'controle': 'prazo = fim do orcamento (verificado entre nos)'},
    {'operacao': 'B&B final dos drones (refinoFinalBB, opcional)', 'controle': 'limitado apenas por maxNosBB, nao pelo tempo'},
]
ATIVACOES = {'ativ_kick_regret2': ['tentativasPerturbacao'], 'ativ_reparo_regret2': ['chamadasReparoRegret'],
             'ativ_bb_elite': ['chamadasBBElite'], 'ativ_bb_final': ['chamadasBBFinalDrone'],
             'ativ_bb_recurso': ['chamadasBBCaminhao', 'chamadasBBDrone'], 'ativ_macros_lns': ['trocas', 'reconstrucoes'],
             'ativ_retomadas': ['retomadas']}


# ----------------------------------------------------------------- apoio
def arg(registro: dict, nome: str):
    a = registro.get('args', [])
    for i in range(len(a) - 1):
        if a[i] == nome:
            return a[i + 1]
    return None


def tabela(colunas: list[str], linhas: list[list], descricao: str = '') -> dict:
    return {'descricao': descricao, 'colunas': colunas, 'linhas': linhas}


def r6(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else (round(x, 6) if isinstance(x, float) else x)


class Consolidador:
    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.manifesto = json.loads((pasta / 'manifest.json').read_text(encoding='utf-8'))
        self.cfg = self.manifesto['configuracao']
        self.brutos = {c: ler_jsonl(pasta / 'brutos' / f'{c}.jsonl') for c in CATEGORIAS}
        prog = pasta / 'progresso.json'
        self.progresso = json.loads(prog.read_text(encoding='utf-8')) if prog.exists() else {}
        derivadas = pasta / 'instancias_derivadas' / 'manifesto.json'
        self.derivadas = json.loads(derivadas.read_text(encoding='utf-8')) if derivadas.exists() else {}
        self.catalogo = {c['nome']: c for c in catalogo_instancias()}
        self.falhas: list[dict] = []
        self.linhas: list[dict] = []
        self.alfa = self.cfg['estatistica']['alfa']
        self.boot = self.cfg['estatistica']['bootstrap_reamostragens']
        self.sem_boot = self.cfg['estatistica']['semente_bootstrap']
        self.cal_insts = set(self.cfg['instancias']['calibracao'])

    def ub(self, inst: str) -> float | None:
        c = self.catalogo.get(inst)
        return float(c['referencia']['ub_2025']) if c and c.get('referencia') else None

    def rpd(self, valor, inst):
        u = self.ub(inst)
        return 100.0 * (valor - u) / u if (valor is not None and u) else None

    # ------------------------------------------------------- linhas brutas
    def extrair_linhas(self):
        """Uma linha por execucao de algoritmo (construtivos e SA), com revalidacao em Python."""
        for cat in ['construtivos', 'calibracao', 'comparacao', 'ablacao', 'vizinhancas', 'convergencia', 'sensibilidade']:
            for r in self.brutos[cat]:
                m, s = r['meta'], r.get('saida') or {}
                inst = m.get('instancia')
                original = inst in self.catalogo
                sol = s.get('solucao')
                viavel_c = (s.get('validacao') or {}).get('viavel') if s else None
                viavel_py, erros_py = None, None
                if r['status'] == 'ok' and sol is not None:
                    v = validacao_py.validar(arg(r, '--instancia'), arg(r, '--tau'), sol)
                    viavel_py, erros_py = v['viavel'], v['erros']
                    if not v['viavel'] or not viavel_c:
                        self.falhas.append({'tipo': 'solucao_invalida', 'categoria': cat, 'id': r['id'],
                                            'instancia': inst, 'validador_c': viavel_c, 'validador_python': v['viavel'],
                                            'erros_python': v['erros'], 'erros_c': (s.get('validacao') or {}).get('erros')})
                elif r['status'] != 'ok':
                    self.falhas.append({'tipo': r['status'], 'categoria': cat, 'id': r['id'], 'instancia': inst,
                                        'meta': m, 'erro': r.get('erro'), 'stderr': (r.get('stderr') or '')[-500:]})
                construtivo = s.get('subcomando') == 'construir' or cat == 'construtivos'
                val = s.get('validacao') or {}
                mk = s.get('makespan') if construtivo else s.get('melhor_makespan')
                linha = {
                    'id': r['id'], 'categoria': cat,
                    'regime': m.get('regime') or ('criterio_original' if not construtivo else 'construcao'),
                    'algoritmo': m.get('algoritmo'), 'variante': m.get('variante'), 'etapa': m.get('etapa'),
                    'instancia': inst, 'instancia_original': original,
                    'instancia_base': m.get('instancia_base', inst if original else None),
                    'fator': m.get('fator'), 'nivel': m.get('nivel'), 'semente': m.get('semente'),
                    'repeticao': m.get('repeticao'), 'id_config': m.get('id_config'), 'inicial': m.get('inicial'),
                    'status': r['status'], 'viavel_c': viavel_c, 'viavel_python': viavel_py,
                    'motivo_encerramento': s.get('motivo_encerramento') if not construtivo else ('construcao_concluida' if r['status'] == 'ok' else None),
                    'makespan_inicial': s.get('makespan_inicial') if not construtivo else None,
                    'makespan_final': mk, 'melhor_makespan': mk,
                    'makespan_corrente_final': s.get('makespan_corrente_final'),
                    'tempo_ate_melhor_s': s.get('tempo_ate_melhor_s') if not construtivo else s.get('tempo_total_s'),
                    'tempo_total_s': s.get('tempo_total_s'), 'tempo_cpu_s': s.get('tempo_cpu_s'),
                    'tempo_construcao_s': s.get('tempo_construcao_s') if not construtivo else s.get('tempo_total_s'),
                    'tempo_calibracao_s': s.get('tempo_calibracao_s'),
                    'iteracoes': s.get('iteracoes'), 'avaliacoes': s.get('avaliacoes'),
                    'avaliacoes_ate_melhor': s.get('avaliacoes_ate_melhor'),
                    'movimentos_aceitos': s.get('movimentos_aceitos'),
                    'movimentos_melhora_corrente': s.get('movimentos_melhora_corrente'),
                    'novos_melhores_globais': s.get('novos_melhores_globais'),
                    'niveis_temperatura': s.get('niveis_temperatura'),
                    'temperatura_inicial': s.get('temperatura_inicial_calibrada'),
                    'clientes_caminhao': val.get('clientes_caminhao'), 'clientes_drones': val.get('clientes_drones'),
                    'tempo_caminhao': val.get('tempo_caminhao_recalculado'),
                    'tempo_drones': val.get('tempo_drones_recalculado'),
                    'missoes_colaborativas': val.get('missoes_colaborativas'),
                    'max_drones_missao': val.get('maior_quantidade_drones_missao') if val.get('clientes_drones') else None,
                    'pico_drones_simultaneos': val.get('pico_drones_simultaneos'),
                    'utilizacao_frota': val.get('utilizacao_frota'),
                    'reinicios': s.get('reinicios'), 'orcamento_s': s.get('orcamento_segundos'),
                    'construcao_interrompida': s.get('interrompido_por_prazo', s.get('construcao_interrompida_por_prazo')),
                    'erro': r.get('erro') if r['status'] != 'ok' else None,
                }
                est = s.get('estatisticas_sa') or {}
                for chave, origem in [('bb_elite_chamadas', 'chamadasBBElite'), ('bb_elite_nos', 'nosBBElite'),
                                      ('bb_elite_melhorias_globais', 'melhoriasGlobaisBBElite'),
                                      ('bb_elite_segundos', 'segundosBBElite'), ('regret_chamadas', 'chamadasReparoRegret'),
                                      ('regret_kicks_aceitos', 'kicksReconstrucao'), ('retomadas', 'retomadas'),
                                      ('macros_avaliadas', None)]:
                    linha[chave] = (est.get(origem) if origem else
                                    ((est.get('trocas') or 0) + (est.get('reconstrucoes') or 0) if est else None))
                orc = s.get('orcamento') or {}
                linha['regime_orcamento'] = orc.get('regime')
                linha['orcamento_solicitado_s'] = orc.get('solicitado_s')
                linha['tempo_consumido_orcamento_s'] = orc.get('consumido_s')
                linha['excedente_orcamento_s'] = orc.get('excedente_s')
                linha['encerrado_durante_construcao'] = orc.get('encerrado_durante_construcao')
                at = s.get('ativacoes_componentes') or {}
                for chave, campos in ATIVACOES.items():
                    linha[chave] = sum(at.get(c, 0) for c in campos) if at else None
                linha['versao_infra'] = r.get('versao_infra')
                linha['rpd_bks_percent'] = self.rpd(mk, inst) if original and r['status'] == 'ok' else None
                linha['melhoria_sobre_inicial_percent'] = (100 * (linha['makespan_inicial'] - mk) / linha['makespan_inicial']
                                                           if linha['makespan_inicial'] and mk is not None else None)
                linha['_valida'] = r['status'] == 'ok' and bool(viavel_c) and bool(viavel_py)
                linha['_registro'] = r
                self.linhas.append(linha)

    def rotular_etapas(self):
        """Associa cada execucao da calibracao as etapas em que sua configuracao foi avaliada."""
        arq = self.pasta / 'calibracao_estado.json'
        if not arq.exists():
            return
        from comum import json_canonico
        estado = json.loads(arq.read_text(encoding='utf-8'))
        mapa = defaultdict(list)
        for e in estado.get('etapas', []):
            for c in e.get('configuracoes', []):
                mapa[json_canonico(c['parametros_alterados'])].append(e['nome'])
        for l in self.linhas:
            if l['categoria'] == 'calibracao':
                p = {k: v for k, v in (l['_registro']['meta'].get('parametros_alterados') or {}).items() if k != 'limiteSegundos'}
                l['etapa'] = ';'.join(mapa.get(json_canonico(p), [])) or None

    def validas(self, **filtros) -> list[dict]:
        out = []
        for l in self.linhas:
            if not l['_valida']:
                continue
            if all((l.get(k) in v) if isinstance(v, (set, list, tuple)) else l.get(k) == v for k, v in filtros.items()):
                out.append(l)
        return out

    # ----------------------------------------------------- estatisticas
    def estat_grupo(self, linhas: list[dict], todas: list[dict], inst: str | None) -> dict:
        mk = [l['melhor_makespan'] for l in linhas]
        tempos = [l['tempo_total_s'] for l in linhas if l['tempo_total_s'] is not None]
        res = E.resumo(mk)
        ub = self.ub(inst) if inst else None
        ref = self.catalogo.get(inst, {}).get('referencia') if inst else None
        otimo = float(ref['ub_2025']) if ref and ref.get('status_2025') == 'OPTIMAL' else None
        melhor_exp = self.melhor_experimental.get(inst) if inst else None
        def rp(v, base):
            return 100 * (v - base) / base if (v is not None and base) else None
        melhorias = [l['melhoria_sobre_inicial_percent'] for l in linhas if l['melhoria_sobre_inicial_percent'] is not None]
        return {
            'n_validas': len(linhas), 'n_invalidas_ou_falhas': len(todas) - len(linhas),
            'makespan': res,
            'tempo_s': {'media': E.media(tempos), 'mediana': E.mediana(tempos), 'desvio_padrao': E.desvio(tempos)},
            'tempo_cpu_medio_s': E.media([l['tempo_cpu_s'] for l in linhas if l['tempo_cpu_s'] is not None]),
            'tempo_ate_melhor_medio_s': E.media([l['tempo_ate_melhor_s'] for l in linhas if l['tempo_ate_melhor_s'] is not None]),
            'rpd_bks_percent': {'melhor': rp(res['melhor'], ub), 'media': rp(res['media'], ub), 'pior': rp(res['pior'], ub)} if ub else None,
            'rpd_otimo_comprovado_percent': {'melhor': rp(res['melhor'], otimo), 'media': rp(res['media'], otimo)} if otimo else None,
            'rpd_melhor_experimental_percent': {'melhor': rp(res['melhor'], melhor_exp), 'media': rp(res['media'], melhor_exp)} if melhor_exp else None,
            'taxa_sucesso_bks': (sum(1 for v in mk if v <= ub + TOL) / len(mk)) if (ub and mk) else None,
            'taxa_sucesso_melhor_experimental': (sum(1 for v in mk if v <= melhor_exp + TOL) / len(mk)) if (melhor_exp and mk) else None,
            'melhoria_media_sobre_inicial_percent': E.media(melhorias),
            'avaliacoes_media': E.media([l['avaliacoes'] for l in linhas if l['avaliacoes'] is not None]),
            'clientes_drones_medio': E.media([l['clientes_drones'] for l in linhas if l['clientes_drones'] is not None]),
            'missoes_colaborativas_media': E.media([l['missoes_colaborativas'] for l in linhas if l['missoes_colaborativas'] is not None]),
        }

    def estat_por(self, linhas_todas: list[dict], chave_alg: str = 'algoritmo') -> dict:
        grupos = defaultdict(list)
        for l in linhas_todas:
            grupos[(l[chave_alg], l['instancia'])].append(l)
        saida = defaultdict(dict)
        for (alg, inst), ls in grupos.items():
            val = [l for l in ls if l['_valida']]
            saida[str(alg)][inst] = self.estat_grupo(val, ls, inst)
        return saida

    def testes_globais(self, por_alg_inst: dict[str, dict[str, float]], rotulo: str, instancias: list[str] | None = None) -> dict:
        """Friedman + Wilcoxon-Holm sobre a media do RPD por instancia (blocos = instancias)."""
        algs = sorted(por_alg_inst)
        comuns = set.intersection(*[set(v) for v in por_alg_inst.values()]) if algs else set()
        if instancias is not None:
            comuns &= set(instancias)
        comuns = sorted(comuns)
        saida = {'rotulo': rotulo, 'metrica': 'media do RPD em relacao a BKS (UB 2025) por instancia; menor e melhor',
                 'blocos': 'instancias (sementes agregadas pela media dentro de cada instancia)',
                 'alfa': self.alfa, 'algoritmos': algs, 'instancias': comuns, 'n_instancias': len(comuns)}
        if len(algs) < 2 or len(comuns) < 2:
            saida['condicao'] = 'dados insuficientes (menos de 2 algoritmos ou 2 instancias comuns)'
            return saida
        matriz = [[por_alg_inst[a][i] for a in algs] for i in comuns]
        fr = E.friedman(matriz)
        saida['friedman'] = fr
        if fr.get('ranks_medios'):
            saida['ranking_medio'] = sorted(({'algoritmo': a, 'rank_medio': r} for a, r in zip(algs, fr['ranks_medios'])),
                                            key=lambda x: x['rank_medio'])
        pares = []
        for a, b in [(algs[i], algs[j]) for i in range(len(algs)) for j in range(i + 1, len(algs))]:
            x = [por_alg_inst[a][i] for i in comuns]
            y = [por_alg_inst[b][i] for i in comuns]
            c = E.comparar_pareado(x, y, self.boot, self.sem_boot, 1e-9)
            pares.append({'a': a, 'b': b, 'diferenca': 'a - b (RPD p.p.; negativo favorece a)', **c})
        ajust = E.holm([p.get('p_valor') for p in pares])
        for p, h in zip(pares, ajust):
            p['p_holm'] = h
            p['significativo_holm'] = (h is not None and h < self.alfa)
        saida['wilcoxon_pareado_holm'] = pares
        return saida

    def medias_por_instancia(self, estat: dict, algs: list[str]) -> dict[str, dict[str, float]]:
        out = {}
        for a in algs:
            if a not in estat:
                continue
            d = {}
            for inst, e in estat[a].items():
                if e['n_validas'] and e['rpd_bks_percent'] and e['rpd_bks_percent']['media'] is not None:
                    d[inst] = e['rpd_bks_percent']['media']
            if d:
                out[a] = d
        return out

    # -------------------------------------------------------- secoes
    def sec_instancias(self) -> list[dict]:
        car = {r['meta']['instancia']: r.get('saida') for r in self.brutos['instancias'] if r['status'] == 'ok'}
        saida = []
        for nome, c in self.catalogo.items():
            h1, h2 = sha256_arquivo(RAIZ / c['arquivo']), sha256_arquivo(RAIZ / c['arquivo_tau'])
            ref = c.get('referencia') or {}
            item = {'nome': nome, 'arquivo': c['arquivo'], 'arquivo_tau': c['arquivo_tau'],
                    'sha256': h1, 'sha256_tau': h2,
                    'hash_confere_catalogo': h1 == c['sha256_catalogo'] and h2 == c['sha256_tau_catalogo'],
                    'familia': familia(nome), 'clientes': c['clientes'], 'drones': c['drones'],
                    'uso': ('calibracao' if nome in self.cal_insts else 'avaliacao'),
                    'caracterizacao': None, 'referencia_literatura': {
                        'lb_2024': _num(ref.get('lb_2024')), 'ub_2024': _num(ref.get('ub_2024')),
                        'lb_2025': _num(ref.get('lb_2025')), 'ub_2025': _num(ref.get('ub_2025')),
                        'status_2025': ref.get('status_2025'),
                        'otimo_reportado': ref.get('optimal_reported') == 'True',
                        'tempo_solver_2025_s': _num(ref.get('solver_seconds'))} if ref else None}
            s = car.get(nome)
            if s:
                item['caracterizacao'] = {k: s[k] for k in s if k not in ('subcomando', 'versao_motor', 'arquivo_instancia', 'rand_max', 'segundos')}
            else:
                item['caracterizacao_motivo_nulo'] = 'categoria instancias nao executada ou falhou'
            saida.append(item)
        return saida

    def varrer_copias(self) -> list[dict]:
        """Identifica outros arquivos de instancia no repositorio (copias, historicos)."""
        canon = {}
        for c in self.catalogo.values():
            canon[sha256_arquivo(RAIZ / c['arquivo'])] = c['nome']
            canon[sha256_arquivo(RAIZ / c['arquivo_tau'])] = 'tau_kj_' + c['nome']
        achados = []
        for p in RAIZ.rglob('*.txt'):
            rel = str(p.relative_to(RAIZ)).replace('\\', '/')
            if rel.startswith('instances/pdstsp-c/') or rel.startswith('experiments/'):
                continue
            nome = p.stem
            partes = nome.replace('tau_kj_', '').split('-')
            if len(partes) == 3 and partes[0].isdigit():
                h = sha256_arquivo(p)
                achados.append({'arquivo': rel, 'identico_a_canonico': canon.get(h)})
        return achados

    def sec_validacao(self) -> dict:
        out = {'testes_unitarios_c': [], 'teste_estatistica_python': None, 'regressao_original': None,
               'exatos_instancias_pequenas': [], 'revalidacao_python': {}}
        for r in self.brutos['validacao']:
            t = r['meta'].get('teste')
            s = r.get('saida')
            if t == 'unitarios_c':
                out['testes_unitarios_c'].append({'instancia': r['meta']['instancia'], 'status': r['status'],
                                                  'aprovados': (s or {}).get('aprovados'), 'total': (s or {}).get('total'),
                                                  'testes': (s or {}).get('testes')})
            elif t == 'estatistica_python':
                out['teste_estatistica_python'] = {'status': r['status'], **(s or {})}
            elif t == 'regressao_original':
                out['regressao_original'] = {'status': r['status'], **(s or {}),
                                             'descricao': 'Compara o runner historico tests/benchmark_perturbacao.c compilado com as fontes originais e com as instrumentadas (mesmas sementes); exige saidas identicas exceto tempos.'}
            elif t == 'exato_pequena':
                if r['status'] != 'ok' or not s:
                    out['exatos_instancias_pequenas'].append({'instancia': r['meta']['instancia'], 'status': r['status'], 'erro': r.get('erro')})
                    continue
                metodos = s.get('metodos', [])
                por = defaultdict(list)
                for x in metodos:
                    por[x['metodo']].append(x)
                inconsist = [x for x in metodos if x['abaixo_do_otimo_inconsistente'] or not x['viavel']]
                if inconsist:
                    self.falhas.append({'tipo': 'inconsistencia_exato', 'instancia': r['meta']['instancia'], 'casos': inconsist})
                out['exatos_instancias_pequenas'].append({
                    'instancia': r['meta']['instancia'], 'instancia_base': r['meta']['instancia_base'],
                    'clientes': r['meta']['clientes'], 'otimo': s['otimo'], 'prova_otimalidade': s['prova_otimalidade'],
                    'segundos_exato': s['segundos'], 'otimo_validado': s['validacao_otimo']['viavel'],
                    'limite_inferior_proprio': s['limite_inferior_proprio'], 'lb_valido': s['limite_inferior_valido'],
                    'bb_drones_ordem_fixa_vs_exato': s.get('bb_drones_ordem_indice_no_conjunto_otimo'),
                    'metodos': {k: {'execucoes': len(v), 'atingiu_otimo': sum(x['atingiu_otimo'] for x in v),
                                    'desvio_medio_percent': E.media([x['desvio_percent_otimo'] for x in v if x['desvio_percent_otimo'] is not None]),
                                    'inviaveis': sum(not x['viavel'] for x in v),
                                    'abaixo_do_otimo': sum(x['abaixo_do_otimo_inconsistente'] for x in v)} for k, v in por.items()},
                })
        total = len(self.linhas)
        ok = [l for l in self.linhas if l['status'] == 'ok']
        out['revalidacao_python'] = {
            'execucoes': total, 'execucoes_ok': len(ok),
            'viaveis_validador_c': sum(1 for l in ok if l['viavel_c']),
            'viaveis_validador_python': sum(1 for l in ok if l['viavel_python']),
            'discordancias_c_python': sum(1 for l in ok if bool(l['viavel_c']) != bool(l['viavel_python'])),
            'descricao': 'Toda solucao registrada foi verificada por dois validadores independentes do codigo do projeto (C: exp_validador.c; Python: validacao_py.py com aritmetica racional na rota) e pela propria calcularMakespan.'}
        out['verificacoes_realizadas'] = [
            'cada cliente atendido exatamente uma vez (sem ausentes nem duplicados)', 'ids validos',
            'rota do caminhao inicia e termina no deposito (deposito implicito; 0 proibido no meio)',
            'cliente atendido por drones e elegivel (alguma coluna de tau_kj viavel)',
            'quantidade de drones >= minimo viavel e <= frota',
            'peso/energia/autonomia: combinacao (cliente,k) viavel na matriz oficial tau_kj (o modelo energetico ja esta incorporado nela)',
            'duracao de cada missao = tau_kj', 'inicio >= 0 e fim >= inicio',
            'capacidade da frota em todo instante (varredura de eventos, intervalos [inicio,fim)) = ausencia de sobreposicao incompativel',
            'tempo do caminhao recalculado (Manhattan / velocidade * 60)', 'tempo dos drones = maior termino',
            'makespan = max(caminhao, drones)']
        out['nao_verificado'] = ['Recalculo do consumo energetico a partir das caracteristicas fisicas: tau_kj oficial e tratado como dado de entrada (o repositorio nao contem o gerador validado das matrizes).']
        return out

    def sec_construtivos(self) -> dict:
        ls = [l for l in self.linhas if l['categoria'] == 'construtivos']
        qual = [l for l in ls if (l['repeticao'] or 0) == 0]
        estat = self.estat_por(qual)
        tempos_det = defaultdict(list)
        for l in ls:
            if l['algoritmo'] == 'NN2OPT' and l['_valida']:
                tempos_det[l['instancia']].append(l['tempo_total_s'])
        linhas_t = []
        for inst in sorted({l['instancia'] for l in qual}, key=lambda n: (self.catalogo[n]['clientes'], n)):
            for alg in ALG_CONSTRUTIVOS:
                e = estat.get(alg, {}).get(inst)
                if not e:
                    continue
                grupo = [l for l in qual if l['algoritmo'] == alg and l['instancia'] == inst and l['_valida']]
                linhas_t.append([inst, alg, e['n_validas'], r6(e['makespan']['melhor']), r6(e['makespan']['media']),
                                 r6(e['makespan']['desvio_padrao']), r6(e['tempo_s']['media']),
                                 r6(E.media([l['tempo_caminhao'] for l in grupo])), r6(E.media([l['tempo_drones'] for l in grupo])),
                                 r6(E.media([l['clientes_caminhao'] for l in grupo])), r6(E.media([l['clientes_drones'] for l in grupo])),
                                 r6(E.media([l['missoes_colaborativas'] for l in grupo])),
                                 all(l['viavel_c'] and l['viavel_python'] for l in grupo),
                                 r6((e['rpd_bks_percent'] or {}).get('media'))])
        medias = self.medias_por_instancia(estat, ALG_CONSTRUTIVOS)
        return {
            'status': self.status('construtivos'),
            'desenho': 'Todos os construtivos efetivamente disponiveis no codigo. NN2OPT e deterministico (qualidade de uma execucao; repeticoes apenas para tempo). GULOSO e REGRET2 sao estocasticos (sementes fixas da lista de avaliacao). GULOSO e REGRET2 reutilizam o operador de reparo original com remocao integral (nao sao funcoes construtivas separadas no codigo original).',
            'nao_disponiveis': {'construcao_aleatoria_pura': 'nao existe no codigo; nao foi implementada para nao criar algoritmo artificial',
                                'vizinho_mais_proximo_sem_2opt': 'nao separavel: construirSolucaoInicial aplica 2-opt internamente'},
            'tempos_nn2opt_repeticoes_s': {k: v for k, v in tempos_det.items()},
            'tabela_por_instancia': tabela(['instancia', 'metodo', 'n', 'makespan_melhor', 'makespan_medio', 'makespan_dp',
                                            'tempo_medio_s', 'tempo_caminhao_medio', 'tempo_drones_medio',
                                            'clientes_caminhao_medio', 'clientes_drones_medio', 'missoes_colaborativas_media',
                                            'todas_viaveis', 'rpd_bks_medio_percent'], linhas_t),
            'testes': self.testes_globais(medias, 'construtivos') if len(medias) >= 2 else None,
            'testes_fora_da_calibracao': self.testes_globais(medias, 'construtivos:fora_da_calibracao',
                                                             self.fora_calibracao(list(self.catalogo))) if len(medias) >= 2 else None,
            '_estat': estat,
        }

    def sec_calibracao(self) -> dict:
        arq = self.pasta / 'calibracao_estado.json'
        estado = json.loads(arq.read_text(encoding='utf-8')) if arq.exists() else None
        sobre = sorted(self.cal_insts & set(n for n in self._principais()))
        return {
            'status': self.status('calibracao'),
            'desenho': {
                'estrategia': 'calibracao em etapas (uma fatorial pequena para resfriamento x comprimento da cadeia e as demais um fator por vez a partir da incumbente), evitando o produto cartesiano completo',
                'instancias_calibracao': sorted(self.cal_insts), 'sementes_calibracao': self.cfg['sementes']['calibracao'][:self.cfg['experimentos']['calibracao']['sementes']],
                'separacao': 'sementes da calibracao sao distintas das de avaliacao; as instancias de calibracao sao marcadas e as analises principais sao reportadas tambem somente no conjunto de teste',
                'instancias_calibracao_tambem_no_conjunto_principal': sobre,
                'orcamento': f"mesmo teto de {self.cfg['experimentos']['calibracao']['limite_segundos']} s para todas as configuracoes, parada natural preservada; tempo e avaliacoes registrados",
                'parametros_identificados_no_codigo': PARAMETROS_SA,
                'criterio_selecao_utilizado': self.cfg['experimentos']['calibracao']['selecao']['modo'],
                'descricao_criterio_utilizado': self.cfg['experimentos']['calibracao']['selecao']['modos_disponiveis'][self.cfg['experimentos']['calibracao']['selecao']['modo']],
                'configuracao_selecao': self.cfg['experimentos']['calibracao']['selecao'],
                'etapas_configuradas': self.cfg['experimentos']['calibracao']['etapas'],
            },
            'resultado': estado,
            'nota': 'A temperatura inicial nao e um parametro livre: e calibrada pelo codigo (calculaTemperaturaInicial) para a taxa de aceitacao alvo gamma; por isso calibra-se gamma.',
        }

    def _principais(self):
        v = self.cfg['instancias']['principal']
        return list(self.catalogo) if v == 'todas' else v

    def sec_comparacao(self, construtivos: dict) -> dict:
        saida = {'status': self.status('comparacao'), 'regimes': {}}
        princ = self._principais()
        teste = [i for i in princ if i not in self.cal_insts]
        for regime in ['criterio_original', 'tempo_igual']:
            ls = [l for l in self.linhas if l['categoria'] == 'comparacao' and l['regime'] == regime]
            if regime == 'criterio_original':
                ls += [l for l in self.linhas if l['categoria'] == 'construtivos' and (l['repeticao'] or 0) == 0
                       and l['instancia'] in princ]
            if not ls:
                saida['regimes'][regime] = {'status': 'pendente_ou_desabilitado'}
                continue
            estat = self.estat_por(ls)
            algs = sorted(estat, key=lambda a: (a not in ALG_CONSTRUTIVOS, a))
            medias = self.medias_por_instancia(estat, algs)
            linhas_t = []
            for inst in sorted({l['instancia'] for l in ls}, key=lambda n: (self.catalogo[n]['clientes'], n)):
                for a in algs:
                    e = estat[a].get(inst)
                    if not e:
                        continue
                    linhas_t.append([inst, a, e['n_validas'], e['n_invalidas_ou_falhas'], r6(e['makespan']['melhor']),
                                     r6(e['makespan']['media']), r6(e['makespan']['mediana']), r6(e['makespan']['desvio_padrao']),
                                     r6(e['makespan']['pior']), r6((e['rpd_bks_percent'] or {}).get('melhor')),
                                     r6((e['rpd_bks_percent'] or {}).get('media')), r6(e['taxa_sucesso_bks']),
                                     r6(e['tempo_s']['media']), r6(e['tempo_ate_melhor_medio_s'])])
            agreg = self.agregar(estat, algs)
            fc = self.fora_calibracao({l['instancia'] for l in ls})
            agreg_fc = self.agregar(estat, algs, fc)
            linhas_fc = [l for l in linhas_t if l[0] in set(fc)]
            pares_inst = []
            for a, b in self.cfg['estatistica']['pares_por_instancia']:
                if a in estat and b in estat:
                    res = []
                    for inst in sorted(set(estat[a]) & set(estat[b])):
                        x = [l['melhor_makespan'] for l in ls if l['_valida'] and l['algoritmo'] == a and l['instancia'] == inst]
                        y = [l['melhor_makespan'] for l in ls if l['_valida'] and l['algoritmo'] == b and l['instancia'] == inst]
                        res.append({'instancia': inst, **E.mann_whitney(x, y)})
                    for r, h in zip(res, E.holm([r.get('p_valor') for r in res])):
                        r['p_holm'] = h
                        r['significativo_holm'] = h is not None and h < self.alfa
                    pares_inst.append({'a': a, 'b': b, 'nota': 'A12 = P(makespan_a > makespan_b) + 0,5 P(empate); A12 < 0,5 favorece a. Sementes comuns nao tornam as execucoes pareadas entre algoritmos diferentes; por isso usa-se Mann-Whitney.',
                                       'por_instancia': res})
            perfil = None
            mk_medio = {a: {i: e['makespan']['media'] for i, e in estat[a].items() if e['n_validas']} for a in algs}
            comuns = sorted(set.intersection(*[set(v) for v in mk_medio.values()])) if mk_medio else []
            if comuns:
                perfil = E.perfil_desempenho({a: [mk_medio[a][i] for i in comuns] for a in algs},
                                             [1 + 0.005 * k for k in range(0, 201)])
                perfil['instancias'] = comuns
            saida['regimes'][regime] = {
                'descricao': ('criterios de parada originais (parada natural; teto de tempo comum); construtivos incluidos a partir do experimento de construtivos com as mesmas sementes'
                              if regime == 'criterio_original' else
                              'mesmo orcamento de tempo de parede por instancia para todas as metaheuristicas, com reinicios independentes ate esgotar o orcamento'),
                'algoritmos': algs,
                'tabela_por_instancia': tabela(COLS_COMPARACAO, linhas_t),
                'tabela_agregada': tabela(COLS_AGREG, agreg),
                'visao_fora_da_calibracao': {
                    'nota': NOTA_FORA_CALIBRACAO, 'instancias': fc, 'n_instancias': len(fc),
                    'tabela_por_instancia': tabela(COLS_COMPARACAO, linhas_fc),
                    'tabela_agregada': tabela(COLS_AGREG, agreg_fc),
                    'testes': self.testes_globais(medias, f'{regime}:fora_da_calibracao', fc)},
                'conformidade_orcamento': self.conformidade_orcamento([l for l in ls if l['categoria'] == 'comparacao']),
                'testes_todas_instancias': self.testes_globais(medias, f'{regime}:todas'),

                'comparacoes_por_instancia': pares_inst,
                'perfil_desempenho_makespan_medio': perfil,
                '_estat': estat,
            }
        return saida

    def provas_completas(self) -> dict:
        exatos = [r for r in self.brutos['validacao'] if r['meta'].get('teste') == 'exato_pequena' and r['status'] == 'ok']
        return {'instancias_pequenas_enumeracao_exata': {'instancias': len(exatos),
                                                         'com_prova': sum(1 for r in exatos if r['saida'].get('prova_otimalidade'))},
                'instancias_originais': 'ver experimentos.comparacao_principal.comparacao_literatura: coluna otimo_por_limite_publicado/proprio (melhor = limite inferior valido)',
                'nota': 'Nenhum B&B do codigo prova a otimalidade do PDSTSP-C completo; apenas a enumeracao das instancias minusculas ou a igualdade com um limite inferior valido o fazem.'}

    def agregar(self, estat: dict, algs: list[str], instancias: list[str] | None = None) -> list:
        linhas = []
        filtro = set(instancias) if instancias is not None else None
        for a in algs:
            for classe in ['pequena', 'grande', 'todas']:
                es = [e for i, e in estat[a].items() if e['n_validas'] and (filtro is None or i in filtro)
                      and (classe == 'todas' or familia(i)['classe_tamanho'] == classe)]
                if not es:
                    continue
                linhas.append([a, classe, len(es), r6(E.media([e['rpd_bks_percent']['media'] for e in es])),
                               r6(E.media([e['rpd_bks_percent']['melhor'] for e in es])),
                               sum(1 for e in es if e['rpd_bks_percent']['melhor'] <= TOL),
                               r6(E.media([e['tempo_s']['media'] for e in es])),
                               r6(E.media([e['taxa_sucesso_bks'] for e in es]))])
        return linhas

    def conformidade_orcamento(self, ls: list[dict]) -> dict:
        grupos = defaultdict(list)
        for l in ls:
            if l['status'] == 'ok' and l['orcamento_solicitado_s'] is not None:
                grupos[(l['regime'], l['algoritmo'], l.get('variante'))].append(l)
        linhas = []
        for (reg, alg, var), g in sorted(grupos.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
            exc = [l['excedente_orcamento_s'] or 0.0 for l in g]
            pct = [100 * e / l['orcamento_solicitado_s'] for e, l in zip(exc, g)]
            linhas.append([reg, alg, var, len(g), r6(E.media([l['orcamento_solicitado_s'] for l in g])),
                           r6(E.media([l['tempo_consumido_orcamento_s'] for l in g])), r6(max(exc)), r6(E.media(exc)),
                           r6(E.quantil(exc, .95)), r6(max(pct)), sum(1 for x in pct if x > 1.0),
                           sum(1 for l in g if l['encerrado_durante_construcao']),
                           r6(E.media([l['reinicios'] for l in g if l['reinicios'] is not None]))])
        return {'tabela': tabela(['regime', 'algoritmo', 'variante', 'execucoes', 'orcamento_medio_s', 'consumido_medio_s',
                                  'excedente_max_s', 'excedente_medio_s', 'excedente_p95_s', 'excedente_max_percent',
                                  'execucoes_com_excedente_acima_1pct', 'encerradas_durante_construcao', 'reinicios_medios'], linhas,
                                 'tempo_igual: o orcamento cobre construcao, calibracao de T0, busca, hibridizacoes e reinicios (relogio de parede da tarefa). criterio_original: teto de limiteSegundos sobre calibracao+busca de cada execucao (construcao fora, como em main.c).'),
                'operacoes_nao_interrompiveis': OPERACOES_NAO_INTERROMPIVEIS,
                'condicoes_equivalentes': 'mesmo orcamento por instancia (funcao do numero de clientes) para todas as metaheuristicas; mesmas sementes e mesma regra de derivacao das sementes de reinicio; mesma solucao inicial (NN2OPT); tempo restante recalculado apos cada construcao e antes de cada SA; execucao sequencial (uma tarefa por vez) na mesma maquina.'}

    def sec_branch_bound(self) -> dict:
        linhas_c, linhas_d, linhas_o, linhas_t, linhas_r = [], [], [], [], []
        perdas = []
        for r in self.brutos['branch_bound']:
            s = r.get('saida')
            inst = r['meta']['instancia']
            if r['status'] != 'ok' or not s:
                self.falhas.append({'tipo': r['status'], 'categoria': 'branch_bound', 'instancia': inst, 'erro': r.get('erro')})
                continue
            c = s['bb_caminhao']
            linhas_c.append([inst, c['clientes'], c['ub_inicial'], c['limite_superior'], c['limite_inferior_valido'],
                             r6(c['gap_otimalidade_percent']), c['nos_explorados'], c['nos_podados'], r6(c['percentual_poda']),
                             c['atualizacoes_incumbente'], r6(c['tempo_ate_melhor_s']), r6(c['tempo_total_s']),
                             c['limite_tempo_atingido'], c.get('prova_otimalidade_roteamento_conjunto_fixo'), c.get('referencia_held_karp'),
                             c.get('concorda_com_held_karp')])
            if c.get('concorda_com_held_karp') is False:
                self.falhas.append({'tipo': 'bb_caminhao_discorda_held_karp', 'instancia': inst})
            for d in s['bb_drones']:
                linhas_d.append([inst, d['missoes'], d['max_nos'], d['meta'], d['ub_inicial'], d['limite_superior'],
                                 d['limite_inferior_valido'], r6(d['gap_otimalidade_percent']), d['nos_explorados'], d['nos_podados'],
                                 r6(d['percentual_poda']), d['atualizacoes_incumbente'], r6(d['tempo_ate_melhor_s']),
                                 r6(d['tempo_total_s']), d['limite_tempo_atingido'], d['motivo_termino'],
                                 d.get('prova_otimalidade_quantidades_ordem_fixa'), d.get('valor_otimo_ordem_fixa'),
                                 d.get('prova_otimalidade_escalonamento_sem_restricao_de_ordem')])
            for a in s.get('amostras_ordem_fixa_drones', []):
                linhas_o.append([inst, a['missoes'], a['bb_ordem_fixa'], a['exato_todas_ordens'], r6(a['perda_ordem_fixa_percent']),
                                 a['bb_nos'], r6(a['bb_segundos']), a['exato_nos'], r6(a['exato_segundos']), a['lb_carga'], a['exato_completo']])
                if a['perda_ordem_fixa_percent'] is not None:
                    perdas.append(a['perda_ordem_fixa_percent'])
                if a.get('inconsistente_bb_abaixo_do_exato'):
                    self.falhas.append({'tipo': 'bb_drones_abaixo_do_exato', 'instancia': inst, 'amostra': a})
            t = s['bb_tsp_todos_clientes']
            if t.get('executado'):
                linhas_t.append([inst, t['clientes'], t['ub_inicial'], t['limite_superior'], t['limite_inferior_valido'],
                                 r6(t['gap_otimalidade_percent']), t['nos_explorados'], r6(t['percentual_poda']),
                                 r6(t['tempo_total_s']), t['prova_otimalidade_tsp']])
            ri = s['refino_integrado_atribuicao_fixa']
            lbp = s['limite_inferior_proprio_pdstspc']
            ref = (self.catalogo[inst].get('referencia') or {})
            lb_lit = _num(ref.get('lb_2025'))
            linhas_r.append([inst, s['solucao_origem']['makespan'], ri['makespan_refinado'],
                             (ri.get('validacao') or {}).get('viavel'), lbp['lb'], r6(lbp['gap_otimalidade_origem_percent']),
                             lb_lit, r6(100 * (s['solucao_origem']['makespan'] - lb_lit) / s['solucao_origem']['makespan']) if lb_lit else None])
        bb_sa = self.bb_dentro_sa()
        return {
            'status': self.status('branch_bound'),
            'componentes_identificados': {
                'bb_caminhao': 'otimizarCaminhaoBB: TSP exato do conjunto fixo do caminhao; limite inferior lagrangiano de 1-arvore (8 passos de subgradiente); ordem gulosa por distancia.',
                'bb_drones': 'escalonarMissoesDroneBB*: escolhe a quantidade de drones de cada missao com ORDEM DE PROCESSAMENTO FIXA e insercao no primeiro intervalo viavel; poda por makespan parcial, carga drone-tempo/frota e menor termino por missao. Otimalidade apenas sob a ordem fixa.',
                'bb_integrado': 'NAO EXISTE no codigo: nao ha metodo exato para o PDSTSP-C completo. Experimento nao aplicavel; registra-se apenas o refino conjunto dos dois subproblemas com atribuicao fixa (nao e prova de otimalidade).',
                'dentro_da_metaheuristica': 'B&B periodico das quantidades de drones na elite (ativo no perfil padrao); B&B final dos drones e B&B por estagnacao de recurso (opcionais).'},
            'aviso': 'A resolucao otima de um subproblema (TSP do caminhao ou quantidades dos drones em ordem fixa) nao e prova de otimalidade do PDSTSP-C.',
            'escopos_de_otimalidade': ESCOPOS_OTIMALIDADE,
            'classificacao_do_bb_dos_drones': 'NAO e metodo exato para o escalonamento geral dos drones: otimiza apenas as quantidades de drones dada uma ordem de processamento fixa.',
            'provas_de_otimalidade_pdstspc_completo': self.provas_completas(),
            'bb_caminhao': tabela(['instancia', 'clientes_caminhao', 'ub_inicial', 'limite_superior', 'limite_inferior', 'gap_percent',
                                   'nos', 'podados', 'percentual_poda', 'atualizacoes_incumbente', 'tempo_ate_melhor_s', 'tempo_total_s',
                                   'limite_tempo_atingido', 'otimo_comprovado_roteamento_conjunto_fixo', 'held_karp_referencia', 'concorda_held_karp'], linhas_c,
                                  'Escopo: TSP do conjunto fixo de clientes do caminhao. Nao implica otimalidade do PDSTSP-C.'),
            'bb_drones_limites_de_nos': tabela(['instancia', 'missoes', 'max_nos(0=ilimitado)', 'meta', 'ub_inicial', 'limite_superior',
                                                'limite_inferior', 'gap_percent', 'nos', 'podados', 'percentual_poda',
                                                'atualizacoes_incumbente', 'tempo_ate_melhor_s', 'tempo_total_s',
                                                'limite_tempo_atingido', 'motivo', 'otimo_comprovado_quantidades_ordem_fixa',
                                                'valor_otimo_ordem_fixa', 'otimo_comprovado_escalonamento_sem_restricao_de_ordem'], linhas_d,
                                               'Escopo: quantidades de drones sob ORDEM FIXA. O limite inferior e o de carga (valido para qualquer ordem); o otimo da ordem fixa nao e limite inferior nem otimo do escalonamento geral (so coincide se igualar o limite de carga).'),
            'efeito_da_ordem_fixa_nos_drones': {
                'descricao': 'Blocos amostrados de missoes (ordem relativa preservada): valor do B&B do projeto (ordem fixa) versus escalonamento exato em todas as ordens (enumeracao semi-ativa independente).',
                'tabela': tabela(['instancia', 'missoes', 'bb_ordem_fixa', 'exato_todas_ordens', 'perda_percent', 'bb_nos', 'bb_s',
                                  'exato_nos', 'exato_s', 'lb_carga', 'exato_completo'], linhas_o),
                'resumo_perda_percent': E.resumo(perdas) if perdas else None,
                'fracao_amostras_com_perda': (sum(1 for p in perdas if p > TOL) / len(perdas)) if perdas else None},
            'bb_tsp_todos_os_clientes': tabela(['instancia', 'clientes', 'ub_inicial', 'limite_superior', 'limite_inferior', 'gap_percent',
                                                'nos', 'percentual_poda', 'tempo_s', 'otimo_comprovado_tsp'], linhas_t),
            'refino_integrado_e_limites_pdstspc': tabela(['instancia', 'makespan_origem_sa', 'makespan_apos_bb_subproblemas', 'viavel',
                                                          'lb_proprio', 'gap_origem_vs_lb_proprio_percent', 'lb_literatura_2025',
                                                          'gap_origem_vs_lb_literatura_percent'], linhas_r),
            'estrategias_de_limite_comparadas': 'Comparacoes possiveis sem alterar o algoritmo: (i) B&B do caminhao x Held-Karp independente; (ii) B&B dos drones (ordem fixa) x exato em todas as ordens; (iii) limite de carga do B&B x otimo; (iv) diferentes orcamentos de nos. As podas internas nao foram desligadas individualmente para nao modificar o algoritmo original.',
            'bb_dentro_do_sa': bb_sa,
        }

    def bb_dentro_sa(self) -> dict:
        grupos = defaultdict(list)
        for l in self.linhas:
            if l['categoria'] in ('comparacao', 'ablacao') and l['_valida'] and (l['bb_elite_chamadas'] or 0) > 0:
                grupos[(l['categoria'], l['algoritmo'], l.get('variante') or l['regime'])].append(l)
        saida = []
        for (cat, alg, var), ls in sorted(grupos.items()):
            mot = defaultdict(int)
            for l in ls:
                for k, v in ((l['_registro'].get('saida') or {}).get('estatisticas_sa', {}).get('motivosBBElite') or {}).items():
                    mot[k] += v
            saida.append({'categoria': cat, 'algoritmo': alg, 'variante_ou_regime': var, 'execucoes': len(ls),
                          'chamadas_media': E.media([l['bb_elite_chamadas'] for l in ls]),
                          'nos_medio': E.media([l['bb_elite_nos'] for l in ls]),
                          'segundos_medio': E.media([l['bb_elite_segundos'] for l in ls]),
                          'fracao_tempo_total': E.media([l['bb_elite_segundos'] / l['tempo_total_s'] for l in ls if l['tempo_total_s']]),
                          'melhorias_globais_diretas_total': sum(l['bb_elite_melhorias_globais'] or 0 for l in ls),
                          'motivos_termino_total': dict(mot)})
        return {'descricao': 'B&B periodico da elite dentro do SA (estatisticas das execucoes que o acionaram).', 'resumo': saida}

    def fora_calibracao(self, nomes) -> list[str]:
        return [n for n in nomes if n in self.catalogo and n not in self.cal_insts]

    def comparar_variantes(self, ls: list[dict], referencia: str, chave: str = 'variante',
                           instancias: list[str] | None = None) -> dict:
        if instancias is not None:
            ls = [l for l in ls if l['instancia'] in set(instancias)]
        estat = self.estat_por(ls, chave)
        medias = self.medias_por_instancia(estat, list(estat))
        tempos = {v: {i: e['tempo_s']['media'] for i, e in d.items() if e['n_validas']} for v, d in estat.items()}
        linhas_t, testes = [], []
        if referencia not in medias:
            return {'tabela': None, 'nota': f'variante de referencia {referencia} sem resultados', '_estat': estat}
        for v in sorted(medias):
            comuns = sorted(set(medias[v]) & set(medias[referencia]))
            if not comuns:
                continue
            x = [medias[v][i] for i in comuns]
            y = [medias[referencia][i] for i in comuns]
            tv = E.media([tempos[v][i] for i in comuns if tempos[v].get(i) is not None])
            tr = E.media([tempos[referencia][i] for i in comuns if tempos[referencia].get(i) is not None])
            c = E.comparar_pareado(x, y, self.boot, self.sem_boot, 1e-9) if v != referencia else None
            testes.append(c)
            linhas_t.append([v, len(comuns), r6(E.media(x)), r6(E.media(x) - E.media(y)), r6(tv),
                             r6(100 * (tv - tr) / tr if tr else None),
                             c and c['vitorias_x'], c and c['empates'], c and c['derrotas_x'], c and r6(c['p_valor'])])
        ajust = E.holm([c['p_valor'] if c else None for c in testes])
        for linha, h in zip(linhas_t, ajust):
            linha += [r6(h), h is not None and h < self.alfa]
        detalhes = {v: {'comparacao_vs_referencia': c} for v, c in zip(sorted(medias), testes) if c}
        return {'referencia': referencia,
                'tabela': tabela([chave, 'instancias', 'rpd_bks_medio', 'diferenca_rpd_vs_referencia_pp', 'tempo_medio_s',
                                  'diferenca_tempo_percent', 'vitorias', 'empates', 'derrotas', 'p_wilcoxon', 'p_holm',
                                  'significativo_holm'], linhas_t,
                                 'Diferencas = variante - referencia (negativo: variante melhor). Blocos = instancias; sementes agregadas pela media.'),
                'detalhes': detalhes, 'testes_globais': self.testes_globais(medias, f'{chave}s'), '_estat': estat}

    def sec_ablacao(self) -> dict:
        cfg = self.cfg['experimentos']['ablacao']
        todas = [l for l in self.linhas if l['categoria'] == 'ablacao']
        ls = [l for l in todas if l['regime'] == 'criterio_original']
        lt = [l for l in todas if l['regime'] == 'tempo_igual']
        out = {'status': self.status('ablacao'),
               'desenho': 'Cada variante altera apenas o(s) componente(s) indicado(s) em relacao ao algoritmo completo; mesmas instancias, sementes, teto de tempo e criterios de parada. Nenhuma restricao de viabilidade e desativada.',
               'tipos_de_variante': cfg.get('tipos'),
               'variantes_configuradas': cfg['variantes'],
               'variantes_nao_aplicaveis': {'sem_componente_exato_de_roteamento': 'o B&B do caminhao nao faz parte do perfil padrao; avalia-se a ADICAO do componente (com_bb_caminhao_por_estagnacao)',
                                            'sem_componente_exato_de_escalonamento': 'equivale a sem_bb_elite (o B&B final ja esta desligado no padrao)'}}
        if not ls:
            return out
        out['algoritmo_completo'] = ls[0]['algoritmo']
        out['verificacao_e_ativacao'] = self.verificar_ablacao(ls, cfg['variantes'])
        out['criterio_original'] = self.comparar_variantes(ls, 'completo')
        fc = self.fora_calibracao({l['instancia'] for l in ls})
        out['criterio_original_fora_da_calibracao'] = self.comparar_variantes(ls, 'completo', instancias=fc)
        if lt:
            out['tempo_igual'] = self.comparar_variantes(lt, 'completo')
            out['tempo_igual']['descricao'] = 'mesmo orcamento de tempo de parede (com reinicios) para as variantes selecionadas'
        # Atribuicao: apenas instancias em que o componente foi ativado.
        atrib = {}
        for nome, info in out['verificacao_e_ativacao'].items():
            insts = info.get('instancias_com_ativacao')
            if insts is None or nome == 'completo':
                continue
            if not insts:
                atrib[nome] = {'nota': 'componente nunca ativado: nenhum ganho ou perda e atribuivel a ele'}
                continue
            sub = [l for l in ls if l['variante'] in (nome, 'completo')]
            r = self.comparar_variantes(sub, 'completo', instancias=insts)
            r.pop('_estat', None)
            atrib[nome] = {'instancias_consideradas': insts, **r}
        out['comparacao_restrita_a_instancias_com_ativacao'] = atrib
        for k in ('criterio_original', 'criterio_original_fora_da_calibracao', 'tempo_igual'):
            if k in out and k != 'criterio_original':
                out[k].pop('_estat', None)
        out['_estat'] = out['criterio_original'].pop('_estat', None)
        out['testes_globais'] = out['criterio_original'].get('testes_globais')
        out['tabela'] = out['criterio_original'].get('tabela')
        return out

    def verificar_ablacao(self, ls: list[dict], variantes: dict) -> dict:
        """Confere parametros efetivos e conta ativacoes dos componentes por variante."""
        por = defaultdict(dict)
        for l in ls:
            if l['_valida']:
                por[l['variante']][(l['instancia'], l['semente'])] = l
        ref = por.get('completo', {})
        def efetivos(l):
            s = l['_registro'].get('saida') or {}
            return {**(s.get('parametros') or {}), '_inicial': l['inicial']}
        def ativ(l, contadores):
            at = (l['_registro'].get('saida') or {}).get('ativacoes_componentes')
            if at is None:
                return None
            return sum(at.get(c, 0) for c in contadores)
        saida = {}
        pref = next(iter(ref.values()), None)
        for nome, cfgv in variantes.items():
            runs = por.get(nome, {})
            if not runs:
                continue
            anunciados = set(cfgv.get('param', {}))
            if 'inicial' in cfgv:
                anunciados.add('_inicial')
            diffs = set()
            if pref:
                ep = efetivos(pref)
                for l in runs.values():
                    ev = efetivos(l)
                    diffs |= {k for k in set(ep) | set(ev) if ep.get(k) != ev.get(k)}
            contadores = cfgv.get('contadores_ativacao', [])
            onde = cfgv.get('ativacao_medida_em')
            info = {'tipo': cfgv.get('tipo'), 'parametros_anunciados': sorted(anunciados),
                    'parametros_efetivamente_diferentes_do_completo': sorted(diffs),
                    'apenas_componentes_anunciados': diffs <= anunciados,
                    'anunciados_sem_efeito_por_ja_serem_o_padrao': sorted(anunciados - diffs),
                    'contadores_ativacao': contadores, 'ativacao_medida_em': onde}
            if not diffs <= anunciados:
                self.falhas.append({'tipo': 'ablacao_altera_componentes_nao_anunciados', 'variante': nome,
                                    'diferencas': sorted(diffs - anunciados)})
            if contadores and onde:
                fonte = ref if onde == 'completo' else runs
                vals = {k: ativ(l, contadores) for k, l in fonte.items()}
                if any(v is None for v in vals.values()):
                    info['instancias_com_ativacao'] = None
                    info['nota'] = 'contadores de ativacao ausentes (execucoes de versao anterior)'
                else:
                    insts = sorted({k[0] for k, v in vals.items() if v > 0})
                    info.update({'execucoes_com_ativacao': sum(1 for v in vals.values() if v > 0), 'execucoes': len(vals),
                                 'ativacoes_totais': sum(vals.values()),
                                 'ativacoes_medias_por_execucao': E.media(list(vals.values())),
                                 'instancias_com_ativacao': insts})
                    if cfgv.get('tipo') == 'remocao':
                        resid = sum(ativ(l, contadores) or 0 for l in runs.values())
                        info['ativacoes_residuais_na_variante'] = resid
                        info['componente_efetivamente_desativado'] = resid == 0
                        if resid:
                            self.falhas.append({'tipo': 'ablacao_componente_nao_desativado', 'variante': nome, 'ativacoes': resid})
            else:
                info['instancias_com_ativacao'] = None
                info['nota'] = cfgv.get('nota_ativacao') or ('substituicao/referencia: sempre aplicada' if cfgv.get('tipo') in ('substituicao', 'referencia') else 'sem contador')
            # Execucoes identicas ao completo (esperado quando o componente nao foi ativado).
            ident = sum(1 for k, l in runs.items() if k in ref and l['melhor_makespan'] == ref[k]['melhor_makespan']
                        and l['avaliacoes'] == ref[k]['avaliacoes'])
            info['execucoes_identicas_ao_completo'] = ident
            saida[nome] = info
        return saida

    def sec_vizinhancas(self) -> dict:
        ls = [l for l in self.linhas if l['categoria'] == 'vizinhancas']
        instr = [l for l in ls if l['variante'] == 'completo_instrumentado' and l['_valida']]
        acum = defaultdict(lambda: defaultdict(float))
        por_classe = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
        for l in instr:
            for v in (l['_registro']['saida'].get('vizinhancas') or []):
                classe = familia(l['instancia'])['classe_tamanho'] if l['instancia'] in self.catalogo else 'derivada'
                for k, x in v.items():
                    if k != 'estrutura' and isinstance(x, (int, float)) and x is not None:
                        acum[v['estrutura']][k] += x
                        por_classe[classe][v['estrutura']][k] += x
        def linhas_de(dic):
            out = []
            for est, d in dic.items():
                t = d.get('tentativas', 0)
                out.append([est, int(t), int(d.get('movimentos_validos', 0)), int(d.get('movimentos_inviaveis', 0)),
                            int(d.get('propostas_sem_efeito', 0)), int(d.get('aceitos', 0)), int(d.get('melhoram_corrente', 0)),
                            int(d.get('novos_melhores_globais', 0)), r6(d.get('melhoria_acumulada_corrente', 0)),
                            r6(d.get('melhoria_acumulada_corrente', 0) / d['melhoram_corrente']) if d.get('melhoram_corrente') else None,
                            r6(d.get('melhoria_acumulada_global', 0)), r6(d.get('segundos', 0)),
                            r6(d.get('melhoria_acumulada_global', 0) / d['segundos']) if d.get('segundos') else None,
                            r6(d.get('aceitos', 0) / t) if t else None, r6(d.get('melhoram_corrente', 0) / t) if t else None])
            return out
        cols = ['estrutura', 'tentativas', 'validos', 'inviaveis', 'sem_efeito', 'aceitos', 'melhoram_corrente',
                'novos_melhores_globais', 'melhoria_acumulada_corrente', 'melhoria_media_corrente', 'melhoria_acumulada_global',
                'segundos', 'melhoria_global_por_segundo', 'taxa_aceitacao', 'taxa_melhora']
        sem = [l for l in ls if l['variante'] != 'completo_instrumentado']
        comparacao = self.comparar_variantes(sem, 'completo') if sem else None
        comparacao_fc = None
        if sem:
            comparacao_fc = self.comparar_variantes(sem, 'completo', instancias=self.fora_calibracao({l['instancia'] for l in sem}))
            comparacao_fc.pop('_estat', None)
            comparacao_fc['nota'] = NOTA_FORA_CALIBRACAO
        return {
            'status': self.status('vizinhancas'),
            'estruturas_identificadas': {
                'locais': ['TROCAR_CAMINHAO (troca de duas posicoes da rota)', 'TROCAR_DRONES (troca de duas missoes na fila)',
                           'PARA_DRONES (cliente do caminhao vira missao)', 'PARA_CAMINHAO (missao volta ao caminhao, melhor insercao aleatoria)',
                           'ALTERAR_QUANTIDADE_DRONES', 'REINSERIR_CAMINHAO (or-opt de 1 cliente)', 'DOIS_OPT_CAMINHAO'],
                'variantes_de_grupo': 'PARA_DRONES_GRUPO / PARA_CAMINHAO_GRUPO: 1/4 das transferencias movem clientes da mesma coordenada ou 2-4 proximos (identificadas pela variacao de mais de um cliente)',
                'macros_e_hibridos': ['MACRO_TROCA_RECURSOS', 'MACRO_RECONSTRUCAO_PARCIAL', 'PERTURBACAO_KICK (regret-2)', 'BB_ELITE_PERIODICO', 'BB_ESTAGNACAO_RECURSO']},
            'definicoes': {'aceitos': 'propostas aceitas pelo criterio de Metropolis (inclui pioras aceitas)',
                           'melhoram_corrente': 'aceitas com delta < 0 em relacao a solucao corrente',
                           'novos_melhores_globais': 'propostas que melhoraram a melhor solucao global',
                           'inviaveis': 'sempre 0: o gerador sorteia apenas movimentos viaveis; uma falha de geracao aborta a busca',
                           'sem_efeito': 'macro/perturbacao/B&B que nao alterou a solucao',
                           'segundos': 'tempo de gerar e avaliar as propostas (medido apenas nas execucoes instrumentadas, ~4% de sobrecarga)'},
            'estatisticas_agregadas': tabela(cols, linhas_de(acum), f'Somas sobre {len(instr)} execucoes instrumentadas do algoritmo completo.'),
            'estatisticas_por_classe': {c: tabela(cols, linhas_de(d)) for c, d in por_classe.items()},
            'com_e_sem_cada_estrutura': comparacao,
            'com_e_sem_cada_estrutura_fora_da_calibracao': comparacao_fc,
        }

    def sec_convergencia(self) -> dict:
        c = self.cfg['experimentos']['convergencia']
        ls = [l for l in self.linhas if l['categoria'] == 'convergencia' and l['_valida']]
        grupos = defaultdict(list)
        for l in ls:
            grupos[(l['algoritmo'], l['instancia'])].append(l)
        pontos = c['pontos_grade']
        curvas, brutas, resumo = [], [], []
        tmax_inst = defaultdict(float)
        amax_inst = defaultdict(float)
        for (alg, inst), g in grupos.items():
            for l in g:
                tmax_inst[inst] = max(tmax_inst[inst], l['tempo_total_s'] or 0)
                amax_inst[inst] = max(amax_inst[inst], l['avaliacoes'] or 0)
        for (alg, inst), g in sorted(grupos.items()):
            ub = self.ub(inst)
            grade_t = [tmax_inst[inst] * k / (pontos - 1) for k in range(pontos)]
            grade_a = [amax_inst[inst] * k / (pontos - 1) for k in range(pontos)]
            series_t, series_a, series_cor, tempos_alvo = [], [], [], []
            for l in g:
                conv = l['_registro']['saida'].get('convergencia') or {}
                ev = [(0.0, 0, l['makespan_inicial'])] + [(m[0], m[1], m[4]) for m in conv.get('melhorias', [])]
                series_t.append([_degrau(ev, t, 0) for t in grade_t])
                series_a.append([_degrau(ev, a, 1) for a in grade_a])
                niv = conv.get('niveis', [])
                cor = [(p[0], p[3]) for p in niv]
                series_cor.append([_ultimo(cor, t) for t in grade_t])
                final = l['melhor_makespan']
                alvo = next((e[0] for e in ev if e[2] <= final * 1.01 + TOL), None)
                tempos_alvo.append(alvo)
            def agreg(series):
                out = {'media': [], 'mediana': [], 'q1': [], 'q3': [], 'min': [], 'max': []}
                for k in range(pontos):
                    col = [s[k] for s in series if s[k] is not None]
                    col = [100 * (v - ub) / ub for v in col] if ub else col
                    out['media'].append(r6(E.media(col)))
                    out['mediana'].append(r6(E.mediana(col)))
                    out['q1'].append(r6(E.quantil(col, .25)))
                    out['q3'].append(r6(E.quantil(col, .75)))
                    out['min'].append(r6(min(col)) if col else None)
                    out['max'].append(r6(max(col)) if col else None)
                return out
            area = [E.media([v for v in s if v is not None]) for s in series_t]
            curvas.append({'algoritmo': alg, 'instancia': inst, 'execucoes': len(g),
                           'unidade_y': 'RPD (%) da melhor solucao ate o instante em relacao a BKS (UB 2025)' if ub else 'makespan',
                           'grade_tempo_s': [r6(x) for x in grade_t], 'melhor_vs_tempo': agreg(series_t),
                           'grade_avaliacoes': [r6(x) for x in grade_a], 'melhor_vs_avaliacoes': agreg(series_a),
                           'corrente_vs_tempo': agreg(series_cor)})
            resumo.append([alg, inst, len(g), r6(E.media([t for t in tempos_alvo if t is not None])),
                           r6(E.mediana([t for t in tempos_alvo if t is not None])),
                           r6(E.media([100 * (a - ub) / ub for a in area if a is not None]) if ub else None),
                           r6(E.media([l['tempo_ate_melhor_s'] for l in g])), r6(E.media([l['novos_melhores_globais'] for l in g]))])
            for l in sorted(g, key=lambda x: x['semente'])[:c['trilhas_brutas_por_algoritmo']]:
                conv = l['_registro']['saida'].get('convergencia') or {}
                niv = conv.get('niveis', [])
                passo = max(1, len(niv) // 150)
                brutas.append({'algoritmo': alg, 'instancia': inst, 'semente': l['semente'],
                               'colunas_niveis': conv.get('colunas_niveis'), 'niveis_amostrados': niv[::passo] + ([niv[-1]] if niv and (len(niv) - 1) % passo else []),
                               'colunas_melhorias': conv.get('colunas_melhorias'), 'melhorias': conv.get('melhorias')})
        return {'status': self.status('convergencia'),
                'desenho': 'Registro por nivel de temperatura (a cada conv_niveis niveis ou conv_segundos s) e a cada nova melhor solucao global (callback sem custo por movimento).',
                'configuracao': {k: c[k] for k in ('conv_niveis', 'conv_segundos', 'max_pontos', 'pontos_grade')},
                'velocidade': tabela(['algoritmo', 'instancia', 'execucoes', 'tempo_medio_ate_1pct_do_final_s', 'tempo_mediano_ate_1pct_do_final_s',
                                      'area_media_rpd_curva_tempo', 'tempo_medio_ate_melhor_s', 'novos_melhores_medio'], resumo,
                                     'area_media_rpd_curva_tempo: media temporal do RPD da melhor solucao (menor = converge mais rapido).'),
                'curvas_agregadas': curvas, 'trilhas_brutas_amostradas': brutas}

    def sec_sensibilidade(self) -> dict:
        ls = [l for l in self.linhas if l['categoria'] == 'sensibilidade']
        grupos = defaultdict(list)
        for l in ls:
            grupos[(l['instancia_base'], l['fator'], l['nivel'], l['algoritmo'])].append(l)
        base_mk = {}
        for (b, f, n, a), g in grupos.items():
            if f == 'original':
                v = [x['melhor_makespan'] for x in g if x['_valida']]
                if v:
                    base_mk[(b, a)] = E.media(v)
        linhas_t = []
        for (b, f, n, a), g in sorted(grupos.items(), key=lambda kv: (kv[0][0], kv[0][1], str(kv[0][2]), kv[0][3])):
            v = [x for x in g if x['_valida']]
            if not v:
                linhas_t.append([b, f, n, a, 0, len(g)] + [None] * 9)
                continue
            mk = E.media([x['melhor_makespan'] for x in v])
            cd = E.media([x['clientes_drones'] / (x['clientes_drones'] + x['clientes_caminhao']) for x in v])
            colab = E.media([x['missoes_colaborativas'] / x['clientes_drones'] for x in v if x['clientes_drones']])
            linhas_t.append([b, f, n, a, len(v), len(g) - len(v), r6(mk), r6(E.desvio([x['melhor_makespan'] for x in v])),
                             r6(100 * (mk - base_mk[(b, a)]) / base_mk[(b, a)]) if (b, a) in base_mk else None,
                             r6(E.media([x['tempo_total_s'] for x in v])),
                             r6(E.media([x['utilizacao_frota'] for x in v if x['utilizacao_frota'] is not None])),
                             r6(100 * cd) if cd is not None else None, r6(100 * colab) if colab is not None else None,
                             r6(E.media([x['tempo_caminhao'] for x in v])), r6(E.media([x['tempo_drones'] for x in v]))])
        frota = []
        for (b, f, n, a), g in sorted(grupos.items(), key=lambda kv: (kv[0][0], kv[0][3], str(kv[0][2]))):
            if f not in ('frota', 'original'):
                continue
            v = [x for x in g if x['_valida']]
            m0 = g[0]['_registro']['meta'].get('drones_originais') or self.catalogo[b]['drones']
            mc = n if f == 'frota' else m0
            mk = E.media([x['melhor_makespan'] for x in v]) if v else None
            frota.append([b, a, m0, mc, r6(100 * mc / m0), f == 'original', len(v), r6(mk),
                          r6(100 * (mk - base_mk[(b, a)]) / base_mk[(b, a)]) if (mk is not None and (b, a) in base_mk) else None,
                          r6(E.media([x['utilizacao_frota'] for x in v if x['utilizacao_frota'] is not None])),
                          r6(E.media([100 * x['clientes_drones'] / (x['clientes_drones'] + x['clientes_caminhao']) for x in v])) if v else None,
                          r6(E.media([100 * x['missoes_colaborativas'] / x['clientes_drones'] for x in v if x['clientes_drones']])),
                          r6(E.media([x['tempo_total_s'] for x in v]))])
        frota.sort(key=lambda r: (r[0], r[1], r[3]))
        return {'status': self.status('sensibilidade'),
                'frota': {'regra_niveis': self.cfg['experimentos']['sensibilidade']['cenarios'].get('frota_nota'),
                          'tabela': tabela(['instancia_base', 'algoritmo', 'drones_originais', 'drones_cenario', 'percentual_da_frota_original',
                                            'e_a_instancia_original', 'execucoes_validas', 'makespan_medio', 'variacao_vs_original_percent',
                                            'utilizacao_frota_media', 'percentual_entregas_drones', 'percentual_missoes_colaborativas',
                                            'tempo_medio_s'], frota,
                                           'Cenarios de frota reduzida truncam tau_kj em k <= m\'; nenhum tempo de missao e extrapolado. Clientes cujo k minimo excede m\' tornam-se inelegiveis.')},
                'aviso': 'Instancias modificadas/sinteticas: parametros diferentes dos publicados. Nao comparar diretamente com a literatura.',
                'fatores_nao_aplicaveis': {
                    'distribuicao_do_peso': 'alterar pesos exige recalcular tau_kj pelo modelo energetico; o vinculo exato entre o modelo historico e as matrizes oficiais nao esta estabelecido no repositorio (nao foi inventado). Ver correlacao observacional na caracterizacao das instancias.',
                    'capacidade_energetica_e_de_carga': 'idem (exigiria novas matrizes tau_kj)',
                    'frota_maior_que_a_original': 'tau_kj para k > m original nao existe nos dados'},
                'instancias_derivadas': [d for d in self.derivadas.values() if '/sensibilidade/' in d['arquivo']],
                'tabela': tabela(['instancia_base', 'fator', 'nivel', 'algoritmo', 'execucoes_validas', 'invalidas',
                                  'makespan_medio', 'makespan_dp', 'variacao_vs_original_percent', 'tempo_medio_s',
                                  'utilizacao_frota_media', 'percentual_entregas_drones', 'percentual_missoes_colaborativas',
                                  'tempo_caminhao_medio', 'tempo_drones_medio'], linhas_t,
                                 'utilizacao_frota = soma(k*duracao)/(m*termino dos drones); missoes colaborativas = k >= 2.')}

    def sec_literatura(self, comparacao: dict) -> tuple[list, dict]:
        refs = []
        for nome, c in self.catalogo.items():
            ref = c.get('referencia') or {}
            refs.append({'instancia': nome, 'lb_2024': _num(ref.get('lb_2024')), 'ub_2024': _num(ref.get('ub_2024')),
                         'lb_2025': _num(ref.get('lb_2025')), 'ub_2025': _num(ref.get('ub_2025')), 'status_2025': ref.get('status_2025'),
                         'otimo_comprovado': ref.get('status_2025') == 'OPTIMAL',
                         'tempo_solver_2025_s': _num(ref.get('solver_seconds')),
                         'tempo_solver_nota': 'tempo do solver na maquina dos autores; nao e diretamente comparavel aos tempos deste trabalho',
                         'solucao_testemunha_validada_no_repositorio': ref.get('witness_validated') == 'True',
                         'origem': {'arquivo': 'instances/pdstsp-c/referencias.csv', 'planilha': ref.get('source_sheet'),
                                    'intervalo': ref.get('source_range'), 'log': ref.get('source_log'), 'url': ref.get('source_url')}})
        compat = {
            'instancias': 'mesmos arquivos do pacote ORLab (hashes SHA-256 em catalog.csv e source.json; conferidos)',
            'variante_do_problema': 'PDSTSP-C (drones coletivos) - folha PDSTSP-c do pacote ORLab 2025; resultados de PDSOP-c, PDSTSP e PDSVRP-C nao sao usados',
            'funcao_objetivo': 'makespan (minutos)', 'metrica_distancia': 'Manhattan para o caminhao (conforme o codigo e a validacao das testemunhas)',
            'velocidades': 'TRUCK_SPEED de cada arquivo; tempos dos drones da matriz tau_kj oficial',
            'parametros_fisicos_drones': 'incorporados em tau_kj (nao recalculados)', 'quantidade_drones': 'NUM_DRONES do arquivo',
            'restricoes_colaboracao': 'k drones simultaneos por missao, k viavel em tau_kj',
            'modelo_escalonamento': 'drones identicos partindo/retornando ao deposito; capacidade da frota em todo instante',
            'evidencia': 'referencias.csv marca witness_validated=True: as solucoes publicadas foram reavaliadas com este modelo no repositorio',
            'observacao': 'Valores de 2024 (Montemanni et al.) e 2025 (ORLab) registrados; comparacoes usam UB_2025 como BKS e LB_2025 como limite inferior publicado.'}
        out = {'compatibilidade': compat,
               'definicoes': {
                   'rpd': 'RPD = 100 x (resultado - referencia) / referencia; negativo quando o resultado supera a referencia',
                   'otimo_conhecido_atingido': 'status_2025 = OPTIMAL e melhor <= UB_2025 (+1e-6)',
                   'bks_igualada': '|melhor - UB_2025| <= 1e-6 (inclui otimos atingidos)',
                   'bks_superada': 'melhor < UB_2025 - 1e-6 (impossivel se status = OPTIMAL: seria inconsistencia)',
                   'acima_da_referencia': 'melhor > UB_2025 + 1e-6',
                   'rpd_melhores': 'media, sobre as instancias, do RPD da melhor execucao',
                   'rpd_todas': 'media do RPD de todas as execucoes validas (agrupadas) e media das medias por instancia',
                   'gap_lb_publicado': '100 x (melhor - LB_2025) / melhor; e um gap de otimalidade, nao um RPD',
                   'otimalidade_por_limite': 'melhor = LB_2025 (ou = LB proprio) comprova a otimalidade no PDSTSP-C completo',
                   'taxa_sucesso': 'fracao das execucoes com makespan <= UB_2025 + 1e-6',
                   'tempos': 'tempos deste trabalho (maquina registrada em ambiente_computacional); nao comparar diretamente com tempo_solver_2025_s'},
               'regimes': {}}
        lb_proprio = {i['nome']: ((i.get('caracterizacao') or {}).get('limite_inferior_proprio') or {}).get('lb')
                      for i in self.sec_instancias()}
        for regime, sec in comparacao['regimes'].items():
            estat = (sec or {}).get('_estat') if isinstance(sec, dict) else None
            if not estat:
                continue
            por_inst, resumo_inst = [], []
            for a, d in estat.items():
                for nome, e in d.items():
                    if not e['n_validas'] or nome not in self.catalogo:
                        continue
                    ref = self.catalogo[nome].get('referencia') or {}
                    ub, lb = _num(ref.get('ub_2025')), _num(ref.get('lb_2025'))
                    otimo = ref.get('status_2025') == 'OPTIMAL'
                    execs = [l for l in self.linhas if l['_valida'] and l['instancia'] == nome and l['algoritmo'] == a
                             and (l['regime'] == regime or (regime == 'criterio_original' and l['categoria'] == 'construtivos'
                                                            and (l['repeticao'] or 0) == 0))]
                    b = e['makespan']['melhor']
                    lbp = lb_proprio.get(nome)
                    item = {'instancia': nome, 'algoritmo': a, 'classe': familia(nome)['classe_tamanho'],
                            'drones': self.catalogo[nome]['drones'], 'fora_da_calibracao': nome not in self.cal_insts,
                            'execucoes': len(execs), 'melhor': b, 'media': e['makespan']['media'], 'ub_2025': ub, 'lb_2025': lb,
                            'status_2025': ref.get('status_2025'),
                            'otimo_conhecido_atingido': otimo and b <= ub + TOL,
                            'bks_igualada': abs(b - ub) <= TOL, 'bks_superada': b < ub - TOL, 'acima': b > ub + TOL,
                            'rpd_melhor': 100 * (b - ub) / ub, 'rpd_medio': 100 * (e['makespan']['media'] - ub) / ub,
                            'rpds_execucoes': [100 * (l['melhor_makespan'] - ub) / ub for l in execs],
                            'gap_lb_melhor': 100 * (b - lb) / b if lb else None,
                            'gap_lb_medio': 100 * (e['makespan']['media'] - lb) / e['makespan']['media'] if lb else None,
                            'otimo_por_limite_publicado': lb is not None and abs(b - lb) <= TOL,
                            'otimo_por_limite_proprio': lbp is not None and abs(b - lbp) <= TOL,
                            'tempo_ate_melhor_medio_s': e['tempo_ate_melhor_medio_s'], 'tempo_medio_s': e['tempo_s']['media'],
                            'taxa_sucesso': e['taxa_sucesso_bks'],
                            'tempo_solver_2025_s': _num(ref.get('solver_seconds'))}
                    if item['bks_superada'] and otimo:
                        self.falhas.append({'tipo': 'abaixo_do_otimo_publicado', 'instancia': nome, 'algoritmo': a, 'makespan': b})
                    if lb is not None and b < lb - TOL:
                        self.falhas.append({'tipo': 'solucao_abaixo_do_lb_publicado', 'instancia': nome, 'algoritmo': a,
                                            'makespan': b, 'lb_2025': lb})
                    por_inst.append(item)
            def agrega(itens):
                todos = [x for it in itens for x in it['rpds_execucoes']]
                return [len(itens), sum(it['status_2025'] == 'OPTIMAL' for it in itens), sum(it['otimo_conhecido_atingido'] for it in itens),
                        sum(it['bks_igualada'] for it in itens), sum(it['bks_superada'] for it in itens), sum(it['acima'] for it in itens),
                        sum(it['otimo_por_limite_publicado'] for it in itens),
                        r6(E.media([it['rpd_melhor'] for it in itens])), r6(E.media(todos)), r6(E.media([it['rpd_medio'] for it in itens])),
                        r6(E.media([it['gap_lb_melhor'] for it in itens if it['gap_lb_melhor'] is not None])),
                        r6(E.media([it['gap_lb_medio'] for it in itens if it['gap_lb_medio'] is not None])),
                        r6(E.media([it['tempo_ate_melhor_medio_s'] for it in itens if it['tempo_ate_melhor_medio_s'] is not None])),
                        r6(E.media([it['taxa_sucesso'] for it in itens if it['taxa_sucesso'] is not None]))]
            linhas_ag = []
            algs = sorted({it['algoritmo'] for it in por_inst}, key=lambda a: (a not in ALG_CONSTRUTIVOS, a))
            for a in algs:
                its = [it for it in por_inst if it['algoritmo'] == a]
                grupos = [('todas', its), ('fora_da_calibracao', [i for i in its if i['fora_da_calibracao']])]
                grupos += [(f'classe:{c}', [i for i in its if i['classe'] == c]) for c in ('pequena', 'grande')]
                grupos += [(f'drones:{m}', [i for i in its if i['drones'] == m]) for m in sorted({i['drones'] for i in its})]
                for g, sub in grupos:
                    if sub:
                        linhas_ag.append([a, g] + agrega(sub))
            cols_inst = ['instancia', 'algoritmo', 'classe', 'drones', 'fora_da_calibracao', 'execucoes', 'melhor', 'media',
                         'ub_2025', 'lb_2025', 'status_2025', 'otimo_conhecido_atingido', 'bks_igualada', 'bks_superada', 'acima',
                         'rpd_melhor', 'rpd_medio', 'gap_lb_melhor', 'gap_lb_medio', 'otimo_por_limite_publicado',
                         'otimo_por_limite_proprio', 'taxa_sucesso', 'tempo_ate_melhor_medio_s', 'tempo_medio_s', 'tempo_solver_2025_s']
            out['regimes'][regime] = {
                'tabela_por_instancia': tabela(cols_inst, [[r6(it[c]) if isinstance(it[c], float) else it[c] for c in cols_inst]
                                                           for it in sorted(por_inst, key=lambda x: (self.catalogo[x['instancia']]['clientes'], x['instancia'], x['algoritmo']))],
                                               'tempo_solver_2025_s e da literatura (outra maquina): apenas referencia, nao comparavel diretamente.'),
                'tabela_agregada': tabela(['algoritmo', 'grupo', 'instancias', 'instancias_com_otimo_conhecido', 'otimos_conhecidos_atingidos',
                                           'bks_igualadas', 'bks_superadas', 'acima_da_referencia', 'otimalidade_comprovada_por_lb_publicado',
                                           'rpd_medio_melhores', 'rpd_medio_todas_execucoes', 'rpd_medio_das_medias', 'gap_medio_lb_melhores',
                                           'gap_medio_lb_medias', 'tempo_medio_ate_melhor_s', 'taxa_sucesso_media'], linhas_ag,
                                          'grupos: todas, fora_da_calibracao (' + NOTA_FORA_CALIBRACAO + '), classe de tamanho e quantidade de drones.')}
        out['tabela'] = (out['regimes'].get('criterio_original') or {}).get('tabela_por_instancia')
        return refs, out

    def solucoes_representativas(self) -> list[dict]:
        melhores = {}
        for l in self.linhas:
            if l['_valida'] and l['instancia_original']:
                s = l['_registro']['saida'].get('solucao')
                if s and (l['instancia'] not in melhores or l['melhor_makespan'] < melhores[l['instancia']]['melhor_makespan'] - TOL):
                    melhores[l['instancia']] = l
        out = []
        for inst, l in sorted(melhores.items(), key=lambda kv: (self.catalogo[kv[0]]['clientes'], kv[0])):
            s = l['_registro']['saida']['solucao']
            m = self.catalogo[inst]['drones']
            v = validacao_py.validar(self.catalogo[inst]['arquivo'], self.catalogo[inst]['arquivo_tau'], s)
            out.append({'instancia': inst, 'makespan': s['makespan'], 'tempo_caminhao': s['tempo_caminhao'],
                        'tempo_drones': s['tempo_drones'], 'categoria': l['categoria'], 'algoritmo': l['algoritmo'],
                        'variante': l['variante'], 'semente': l['semente'], 'rpd_bks_percent': l['rpd_bks_percent'],
                        'rota_caminhao': [0] + s['rota'] + [0],
                        'missoes_drones': validacao_py.atribuir_drones(s['missoes'], m),
                        'validacao_python': {'viavel': v['viavel'], 'erros': v['erros'], 'pico_drones': v['pico_drones']}})
        return out

    def status(self, cat: str) -> dict:
        """Status por identificadores unicos: esperados (gravados pelo executor) x concluidos."""
        p = self.progresso.get(cat, {})
        regs = {r['id']: r for r in self.brutos.get(cat, [])}
        arq = self.pasta / 'esperadas' / f'{cat}.json'
        esperados = set(json.loads(arq.read_text(encoding='utf-8'))['ids_unicos_esperados']) if arq.exists() else None
        base = {'tarefas_unicas_esperadas': len(esperados) if esperados is not None else None,
                'registros_unicos': len(regs), 'notas': p.get('notas', [])}
        if not self.cfg['experimentos'][cat].get('habilitado', True):
            return {**base, 'status': 'desabilitado'}
        if not regs:
            return {**base, 'status': 'pendente'}
        if esperados is None:
            return {**base, 'status': 'parcial', 'motivo': 'lista de tarefas esperadas ausente (categoria nao finalizada nesta pasta)'}
        presentes = esperados & set(regs)
        ok = sum(1 for i in presentes if regs[i]['status'] == 'ok')
        if presentes == esperados:
            st = 'concluido' if ok == len(esperados) else 'concluido_com_falhas'
        else:
            st = 'parcial'
        if cat == 'calibracao' and p.get('estado') == 'incompleta':
            st = 'parcial'
        return {**base, 'status': st, 'concluidas_ok': ok, 'com_falha': len(presentes) - ok,
                'ausentes': len(esperados) - len(presentes),
                'registros_fora_do_conjunto_esperado': len(set(regs) - esperados)}

    # ------------------------------------------------------------- final
    def gerar(self) -> dict:
        self.extrair_linhas()
        self.rotular_etapas()
        versoes = sorted({r.get('versao_infra') or 'ausente' for c in CATEGORIAS for r in self.brutos[c]})
        if len(versoes) > 1:
            self.falhas.append({'tipo': 'versoes_de_infraestrutura_misturadas', 'versoes': versoes})
        self.versoes_registros = versoes
        self.melhor_experimental = {}
        for l in self.linhas:
            if l['_valida'] and l['instancia_original']:
                i = l['instancia']
                self.melhor_experimental[i] = min(self.melhor_experimental.get(i, math.inf), l['melhor_makespan'])
        instancias = self.sec_instancias()
        validacao = self.sec_validacao()
        construtivos = self.sec_construtivos()
        calibracao = self.sec_calibracao()
        comparacao = self.sec_comparacao(construtivos)
        bb = self.sec_branch_bound()
        ablacao = self.sec_ablacao()
        viz = self.sec_vizinhancas()
        conv = self.sec_convergencia()
        sens = self.sec_sensibilidade()
        refs, literatura = self.sec_literatura(comparacao)
        comparacao['comparacao_literatura'] = literatura

        descritivas, testes = {}, {}
        for nome, sec in [('construtivos', construtivos)]:
            descritivas[nome] = sec.pop('_estat')
            testes[nome] = sec.get('testes')
        for regime, sec in comparacao['regimes'].items():
            if '_estat' in sec:
                descritivas[f'comparacao_principal:{regime}'] = sec.pop('_estat')
                testes[f'comparacao_principal:{regime}:todas'] = sec.get('testes_todas_instancias')
                testes[f'comparacao_principal:{regime}:fora_da_calibracao'] = (sec.get('visao_fora_da_calibracao') or {}).get('testes')
        for nome, sec in [('ablacao', ablacao)]:
            if '_estat' in sec:
                descritivas[nome] = sec.pop('_estat')
                testes[nome] = sec.get('testes_globais')
        cs = viz.get('com_e_sem_cada_estrutura')
        if cs and '_estat' in cs:
            descritivas['vizinhancas'] = cs.pop('_estat')
            testes['vizinhancas'] = cs.get('testes_globais')

        colunas = [k for k in self.linhas[0] if not k.startswith('_')] if self.linhas else []
        brutos = {'descricao': 'Uma linha por execucao de algoritmo (todas as categorias), na ordem das colunas. Unidades: makespan e tempos de rota/drones em minutos; tempos de execucao em segundos.',
                  'colunas': colunas, 'linhas': [[r6(l[c]) if isinstance(l[c], float) else l[c] for c in colunas] for l in self.linhas],
                  'parametros_por_id_config': self.parametros_por_config()}
        graficos = {
            'boxplot_rpd_por_algoritmo': self.dados_boxplot(),
            'tempo_vs_qualidade': self.dados_tempo_qualidade(),
            'perfis_de_desempenho': {r: s.get('perfil_desempenho_makespan_medio') for r, s in comparacao['regimes'].items() if isinstance(s, dict)},
            'convergencia': 'ver experimentos.convergencia.curvas_agregadas (media, mediana, quartis, min, max por ponto da grade de tempo e de avaliacoes)',
            'sensibilidade': 'ver experimentos.sensibilidade.tabela (linhas por fator e nivel)',
        }
        status = {c: self.status(c) for c in CATEGORIAS}
        status['estatistica_consolidacao'] = {'status': 'concluido', 'gerado_em': agora_iso()}
        status['nao_aplicaveis'] = {
            'branch_and_bound_integrado_pdstspc': 'nao existe metodo exato do problema completo no codigo',
            'outras_metaheuristicas': 'o codigo contem apenas o SA e suas variantes/hibridizacoes',
            'construcao_aleatoria': 'nao existe no codigo',
            'sensibilidade_peso_energia_capacidade': 'exigiria recalcular tau_kj (ver experimentos.sensibilidade.fatores_nao_aplicaveis)'}
        cfg_comp = self.cfg['experimentos']['comparacao']
        final = {
            'schema_version': '1.0',
            'arquivo': ARQUIVO_FINAL,
            'gerado_em': agora_iso(),
            'projeto': {
                'nome': 'PDSTSP-C: Simulated Annealing hibrido com drones coletivos',
                'descricao': 'Infraestrutura experimental para o artigo SBPO; reutiliza os algoritmos originais em C (SA.c, cv.c, lerInstancias.c) por meio do motor experiments/src/pdstspc_exp.c.',
                'perfil': self.cfg['perfil'], 'pasta_resultados': str(self.pasta.relative_to(RAIZ)).replace('\\', '/') if str(self.pasta).startswith(str(RAIZ)) else str(self.pasta),
                'hash_fontes': self.manifesto['assinatura']['hash_fontes'], 'fontes_sha256': self.manifesto['assinatura']['fontes'],
                'sha256_motor': self.manifesto['assinatura']['sha256_motor'],
                'versao_infraestrutura': self.manifesto['assinatura'].get('versao_infra'),
                'versao_execucao': self.manifesto['assinatura'].get('versao_execucao'),
                'versoes_nos_registros': self.versoes_registros,
                'scripts_execucao_sha256': self.manifesto['assinatura'].get('scripts_execucao'),
                'scripts_analise_sha256_na_execucao': self.manifesto['assinatura'].get('scripts_analise'),
                'scripts_analise_sha256_na_consolidacao': self.hashes_analise_atuais(),
                'git': (self.manifesto.get('ambiente_inicial') or {}).get('git')},
            'descricao_problema': DESCRICAO_PROBLEMA | {'outros_parametros_orlab': _ler_outros()},
            'metodologia': self.metodologia(),
            'ambiente_computacional': {'inicio': self.manifesto.get('ambiente_inicial'), 'consolidacao': ambiente.coletar(),
                                       'retomadas': self.manifesto.get('retomadas', [])},
            'configuracao_experimental': self.cfg,
            'algoritmos': self.algoritmos(),
            'instancias': instancias,
            'outras_copias_de_instancias_no_repositorio': self.varrer_copias(),
            'instancias_derivadas': list(self.derivadas.values()),
            'validacao': validacao,
            'referencias_literatura': refs,
            'experimentos': {'construtivos': construtivos, 'calibracao': calibracao, 'comparacao_principal': comparacao,
                             'branch_and_bound': bb, 'ablacao': ablacao, 'vizinhancas': viz, 'convergencia': conv,
                             'sensibilidade': sens},
            'resultados_brutos': brutos,
            'resultados_brutos_branch_bound': [{k: v for k, v in (r.get('saida') or {}).items() if k not in ('solucao_origem',)}
                                               | {'instancia': r['meta']['instancia'], 'status': r['status']}
                                               for r in self.brutos['branch_bound']],
            'solucoes_representativas': self.solucoes_representativas(),
            'estatisticas_descritivas': descritivas,
            'testes_estatisticos': testes,
            'tabelas_consolidadas': self.tabelas(construtivos, comparacao, ablacao, bb, sens, viz),
            'informacoes_para_graficos': graficos,
            'falhas_e_inconsistencias': self.falhas,
            'limitacoes_experimentais': LIMITACOES + self.limitacoes_dinamicas(),
            'status_experimentos': status,
            'alteracoes_codigo': ALTERACOES_CODIGO,
            'revisoes_da_infraestrutura': REVISOES_INFRA,
            'dicionario_campos': DICIONARIO,
            'resumo_executivo': None,
        }
        final['resumo_executivo'] = self.resumo(final, comparacao, cfg_comp)
        return final

    def hashes_analise_atuais(self) -> dict:
        from executar_experimentos import SCRIPTS_ANALISE
        atual = {f: sha256_arquivo(RAIZ / f) for f in SCRIPTS_ANALISE if (RAIZ / f).exists()}
        if self.manifesto['assinatura'].get('scripts_analise') not in (None, atual):
            self.falhas.append({'tipo': 'aviso_scripts_de_analise_alterados_apos_execucao',
                                'nota': 'resultados brutos inalterados; a consolidacao usou versoes diferentes dos scripts de analise',
                                'arquivos': [f for f, h in atual.items() if self.manifesto['assinatura']['scripts_analise'].get(f) != h]})
        return atual

    def parametros_por_config(self) -> dict:
        out = {}
        for l in self.linhas:
            if l['id_config'] and l['id_config'] not in out:
                out[l['id_config']] = {'parametros_alterados_em_relacao_ao_padrao': l['_registro']['meta'].get('parametros_alterados'),
                                       'inicial': l['inicial'],
                                       'parametros_efetivos': (l['_registro'].get('saida') or {}).get('parametros')}
        return out

    def dados_boxplot(self) -> dict:
        out = defaultdict(lambda: defaultdict(list))
        for l in self.linhas:
            if l['_valida'] and l['categoria'] in ('comparacao', 'construtivos') and l['rpd_bks_percent'] is not None and (l['repeticao'] or 0) == 0:
                out[l['regime'] if l['categoria'] == 'comparacao' else 'criterio_original'][l['algoritmo']].append(r6(l['rpd_bks_percent']))
        return {'descricao': 'RPD (%) em relacao a BKS de cada execucao, por regime e algoritmo', 'dados': out}

    def dados_tempo_qualidade(self) -> list:
        g = defaultdict(list)
        for l in self.linhas:
            if l['_valida'] and l['categoria'] in ('comparacao', 'construtivos', 'ablacao') and l['rpd_bks_percent'] is not None:
                g[(l['categoria'], l['regime'], l['algoritmo'], l['variante'])].append(l)
        return [{'categoria': c, 'regime': r, 'algoritmo': a, 'variante': v, 'tempo_medio_s': r6(E.media([x['tempo_total_s'] for x in ls])),
                 'rpd_medio': r6(E.media([x['rpd_bks_percent'] for x in ls])), 'execucoes': len(ls)} for (c, r, a, v), ls in g.items()]

    def tabelas(self, construtivos, comparacao, ablacao, bb, sens, viz) -> dict:
        t = {'construtivos_por_instancia': construtivos.get('tabela_por_instancia')}
        for r, s in comparacao['regimes'].items():
            if isinstance(s, dict) and 'tabela_por_instancia' in s:
                t[f'comparacao_{r}_por_instancia'] = s['tabela_por_instancia']
                t[f'comparacao_{r}_agregada'] = s['tabela_agregada']
        t['comparacao_literatura'] = comparacao['comparacao_literatura']['tabela']
        for r, sec in comparacao['comparacao_literatura']['regimes'].items():
            t[f'literatura_{r}_agregada'] = sec['tabela_agregada']
        for r, sec in comparacao['regimes'].items():
            if isinstance(sec, dict) and 'visao_fora_da_calibracao' in sec:
                t[f'comparacao_{r}_fora_da_calibracao_por_instancia'] = sec['visao_fora_da_calibracao']['tabela_por_instancia']
                t[f'comparacao_{r}_fora_da_calibracao_agregada'] = sec['visao_fora_da_calibracao']['tabela_agregada']
        t['sensibilidade_frota'] = sens['frota']['tabela']
        t['ablacao'] = ablacao.get('tabela')
        t['vizinhancas'] = viz.get('estatisticas_agregadas')
        t['vizinhancas_com_e_sem'] = (viz.get('com_e_sem_cada_estrutura') or {}).get('tabela')
        t['bb_caminhao'] = bb['bb_caminhao']
        t['bb_drones'] = bb['bb_drones_limites_de_nos']
        t['sensibilidade'] = sens['tabela']
        t['instancias_resumo'] = tabela(['instancia', 'clientes', 'drones', 'elegiveis_percent', 'peso_medio', 'uso', 'ub_2025', 'status_2025', 'lb_proprio'],
                                        [[i['nome'], i['clientes'], i['drones'], r6((i['caracterizacao'] or {}).get('percentual_elegiveis')),
                                          r6(((i['caracterizacao'] or {}).get('peso_encomendas') or {}).get('media')), i['uso'],
                                          (i['referencia_literatura'] or {}).get('ub_2025'), (i['referencia_literatura'] or {}).get('status_2025'),
                                          ((i['caracterizacao'] or {}).get('limite_inferior_proprio') or {}).get('lb')] for i in self.sec_instancias()])
        return t

    def algoritmos(self) -> list:
        out = []
        for nome, a in self.cfg['algoritmos'].items():
            out.append({'id': nome, **a})
        cal = self.pasta / 'calibracao_estado.json'
        final = json.loads(cal.read_text(encoding='utf-8')).get('configuracao_final') if cal.exists() else None
        out.append({'id': 'SA_HIBRIDO_CALIBRADO', 'tipo': 'sa', 'inicial': 'nn2opt', 'param': final,
                    'descricao': 'SA_HIBRIDO com a configuracao vencedora da calibracao (omitido se igual ao padrao ou se a calibracao nao terminou).'})
        out.append({'id': 'BB', 'tipo': 'exato_subproblemas', 'descricao': 'Avaliacao isolada dos B&B do caminhao e dos drones (categoria branch_bound).'})
        return out

    def metodologia(self) -> dict:
        c = self.cfg
        return {
            'perfil': c['perfil'], 'descricao_perfil': c.get('descricao_perfil'),
            'sementes': c['sementes'],
            'conjuntos_de_instancias': c['instancias'],
            'separacao_calibracao_avaliacao': ('as 60 instancias sao avaliadas (comparacao com a literatura); tabelas e testes completos tambem '
                                               'para as instancias fora da calibracao atual (48 no perfil full), que NAO sao um conjunto externo '
                                               'independente (todas ja foram usadas no desenvolvimento anterior); sementes de calibracao distintas'),
            'criterio_calibracao': self.cfg['experimentos']['calibracao']['selecao']['modo'],
            'orcamento_tempo_igual': 'cobre construcao, calibracao de T0, busca, hibridizacoes e reinicios; tempo restante recalculado apos cada construcao e antes de cada SA; excedentes registrados por execucao',
            'execucao': 'uma tarefa por processo, sequencial por padrao (paralelo registrado no manifesto); cada resultado gravado imediatamente',
            'medicao_de_tempo': 'relogio monotonico de parede e tempo de CPU do processo; tempo total inclui construcao inicial, calibracao de T0 e busca (exclui leitura da instancia e validacao)',
            'criterios_de_parada': 'SA: temperatura final, estagnacao (niveisParada niveis sem melhora e minimoAvaliacoes) ou teto de tempo; regime tempo igual: reinicios ate o orcamento',
            'validacao': 'dois validadores independentes do codigo do projeto (C e Python) aplicados a todas as solucoes; execucoes invalidas ficam registradas e sao excluidas das estatisticas de qualidade',
            'estatistica': {'alfa': c['estatistica']['alfa'], 'blocos': 'instancias', 'agregacao_dentro_da_instancia': 'media das sementes',
                            'testes': ['Friedman (com correcao de empates) e Iman-Davenport', 'Wilcoxon pareado (exato sem empates para n<=50; normal com correcoes caso contrario)',
                                       'correcao de Holm', 'rank medio', 'rank-biserial pareado', 'IC 95% da diferenca (t e bootstrap percentil)',
                                       'Mann-Whitney + A12 por instancia (pares configurados) com Holm'],
                            'bootstrap': {'reamostragens': c['estatistica']['bootstrap_reamostragens'], 'semente': c['estatistica']['semente_bootstrap']},
                            'quantis': 'interpolacao linear (tipo 7)'},
            'rand': 'os algoritmos usam rand()/srand() da biblioteca C; trajetorias sao reprodutiveis no mesmo compilador/plataforma (RAND_MAX difere entre glibc e MinGW).',
        }

    def limitacoes_dinamicas(self) -> list:
        out = []
        rm = (self.manifesto.get('ambiente_inicial') or {}).get('compilacao') or {}
        if self.falhas:
            out.append(f'{len(self.falhas)} falhas/inconsistencias registradas (ver falhas_e_inconsistencias).')
        pend = [c for c in CATEGORIAS if self.status(c)['status'] in ('pendente', 'parcial')]
        if pend:
            out.append('Experimentos pendentes ou parciais: ' + ', '.join(pend))
        if c := self.cfg.get('perfil'):
            if c != 'full':
                out.append(f'Perfil {c}: numeros de instancias/sementes reduzidos; resultados preliminares, nao definitivos para o artigo.')
        tempo_lim = [l for l in self.linhas if l['motivo_encerramento'] == 'limite_tempo']
        if tempo_lim:
            out.append(f'{len(tempo_lim)} execucoes do SA atingiram o teto de tempo (trajetoria dependente da maquina).')
        rr = [l for l in self.linhas if (((l['_registro'].get('saida') or {}).get('estatisticas_sa') or {}).get('reparosRegretInterrompidos') or 0) > 0]
        if rr:
            out.append(f'{len(rr)} execucoes tiveram reparo regret-2 interrompido pelo prazo de 1 s por ativacao (dependente da maquina).')
        if rm.get('avisos_compilacao'):
            out.append('Houve avisos de compilacao (ver ambiente_computacional).')
        return out

    def resumo(self, final, comparacao, cfg_comp) -> dict:
        reval = final['validacao']['revalidacao_python']
        itens = [f"{reval['execucoes']} execucoes de algoritmos registradas; {reval['execucoes_ok']} concluidas; "
                 f"{reval['viaveis_validador_python']} viaveis pelo validador Python e {reval['viaveis_validador_c']} pelo validador C; "
                 f"{reval['discordancias_c_python']} discordancias entre validadores."]
        for regime, sec in comparacao['regimes'].items():
            t = (sec or {}).get('testes_todas_instancias') if isinstance(sec, dict) else None
            if t and t.get('ranking_medio'):
                rk = ', '.join(f"{x['algoritmo']} ({x['rank_medio']:.2f})" for x in t['ranking_medio'])
                fr = t.get('friedman', {})
                p = fr.get('p_valor')
                itens.append(f"Comparacao principal [{regime}], {t['n_instancias']} instancias: rank medio (menor = melhor): {rk}; "
                             f"Friedman p = {p:.3g}" if p is not None else f"Comparacao principal [{regime}]: rank medio {rk}; Friedman nao aplicavel")
                sig = [f"{x['a']} x {x['b']}" for x in t.get('wilcoxon_pareado_holm', []) if x.get('significativo_holm')]
                itens.append(f"Pares com diferenca significativa apos Holm (alfa={self.alfa}): " + (', '.join(sig) if sig else 'nenhum'))
            tf = ((sec or {}).get('visao_fora_da_calibracao') or {}).get('testes') if isinstance(sec, dict) else None
            if tf and tf.get('ranking_medio'):
                fr = tf.get('friedman', {})
                itens.append(f"[{regime}] fora da calibracao ({tf['n_instancias']} instancias, nao independentes): rank medio "
                             + ', '.join(f"{x['algoritmo']} ({x['rank_medio']:.2f})" for x in tf['ranking_medio'])
                             + (f"; Friedman p = {fr['p_valor']:.3g}" if fr.get('p_valor') is not None else ''))
            ag = (sec or {}).get('tabela_agregada') if isinstance(sec, dict) else None
            if ag:
                for linha in ag['linhas']:
                    if linha[1] == 'todas':
                        itens.append(f"[{regime}] {linha[0]}: RPD medio {linha[3]}%, BKS atingida em {linha[5]}/{linha[2]} instancias, tempo medio {linha[6]} s")
        itens.append(f"Falhas/inconsistencias registradas: {len(self.falhas)}.")
        return {'itens': itens,
                'aviso': 'Resumo gerado automaticamente a partir dos dados; afirmacoes de superioridade so se sustentam onde os testes com correcao de Holm indicam significancia, e apenas para este conjunto de instancias e orcamentos.',
                'perfil': self.cfg['perfil']}


def _degrau(eventos, x, coluna):
    """Melhor valor ate x (eventos ordenados por tempo/avaliacoes)."""
    v = None
    for e in eventos:
        if e[coluna] <= x + 1e-12:
            v = e[2]
        else:
            break
    return v


def _ultimo(pares, t):
    v = None
    for a, b in pares:
        if a <= t + 1e-12:
            v = b
        else:
            break
    return v


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _ler_outros():
    p = RAIZ / 'instances' / 'pdstsp-c' / 'other-params.txt'
    if not p.exists():
        return None
    out = {}
    for linha in p.read_text(encoding='utf-8-sig').splitlines():
        if ',' in linha:
            k, v = linha.split(',', 1)
            out[k.strip()] = _num(v.strip())
    return out


PARAMETROS_SA = {
    'alpha': 'taxa de resfriamento geometrico (T <- alpha T a cada nivel)', 'saMax': 'iteracoes por nivel de temperatura',
    'gamma': 'taxa de aceitacao alvo usada para calibrar T0', 'tempInicial': 'substituida pela T0 calibrada',
    'tempFinal': 'temperatura final (criterio de parada)', 'niveisParada/minimoAvaliacoes': 'parada por estagnacao',
    'limiteSegundos': 'teto de tempo (calibracao + busca)', 'pesosAdaptativos/taxaAdaptacao/pesoMinimo': 'selecao adaptativa dos 7 operadores',
    'movimentosGrupo': 'transferencias em grupo', 'trocasSimultaneas/reconstrucaoParcial/probTroca/probReconstrucao/fracaoMinima/fracaoMaxima': 'macromovimentos (LNS) apos 5 niveis sem melhora',
    'folgaElite': 'folga da elite diversa', 'niveisSemMelhoraRetomada/maxRetomadas/reaquecimento': 'retomadas a partir da elite',
    'perturbacaoCaminhao/niveisPerturbacao/maxPerturbacoes/gatilhoFracaoT0/reaquecimentoFracaoT0/segundosTrocaRecursos': 'kick de remocao parcial + reparo (modo 8 = regret-2)',
    'bbPeriodico/niveisSemMelhoraBB/maxNosBB': 'B&B periodico da elite', 'refinoFinalBB': 'B&B final dos drones',
    'estagnacaoRecursoBB/segundosPorBB/apenasGargaloBBCaminhao': 'B&B por estagnacao de recurso'}

DESCRICAO_PROBLEMA = {
    'nome': 'Parallel Drone Scheduling Traveling Salesman Problem with Collective drones (PDSTSP-C)',
    'objetivo': 'minimizar o makespan = max(tempo da rota do caminhao, termino da ultima missao dos drones), em minutos',
    'caminhao': 'um caminhao parte e retorna ao deposito, atende um subconjunto de clientes; distancia Manhattan; tempo = distancia / TRUCK_SPEED * 60',
    'drones': 'frota de m drones identicos; cada missao atende um cliente partindo e retornando ao deposito, com k drones cooperando simultaneamente durante tau_kj minutos; -1 em tau_kj indica combinacao inviavel (peso/energia/autonomia)',
    'restricoes': ['cada cliente atendido exatamente uma vez', 'clientes inelegiveis somente pelo caminhao',
                   'em todo instante, soma dos k das missoes ativas <= m', 'caminhao e drones operam em paralelo, sem sincronizacao'],
    'unidades': {'tempo_solucao': 'minutos', 'tempo_computacional': 'segundos'},
}

ALTERACOES_CODIGO = [
    {'arquivo': 'SA.c', 'tipo': 'instrumentacao', 'descricao': 'relogioSA usa CLOCK_MONOTONIC em POSIX (Windows ja usava QueryPerformanceCounter); define _POSIX_C_SOURCE fora do Windows.', 'efeito_no_comportamento': 'nenhum na trajetoria; teto de tempo imune a ajustes do relogio'},
    {'arquivo': 'SA.c/SA.h', 'tipo': 'instrumentacao', 'descricao': 'contadores adicionais em EstatisticasSA (iteracoes, aceitos, melhoras, novos melhores, niveis, tempo/avaliacoes ate a melhor, motivos do B&B da elite).', 'efeito_no_comportamento': 'nenhum'},
    {'arquivo': 'SA.c/SA.h', 'tipo': 'extensao_opcional', 'descricao': 'observadores opcionais (observarMovimento, observarMelhoria), mascara de operadores desativados e teto de avaliacoes (maxAvaliacoes); todos desligados por padrao.', 'efeito_no_comportamento': 'nenhum com os valores padrao (zero/NULL); verificado por regressao bit a bit'},
    {'arquivo': 'cv.c/cv.h', 'tipo': 'instrumentacao', 'descricao': 'ResultadoBB ganhou nos podados, atualizacoes do incumbente e tempo ate o melhor (B&B do caminhao e dos drones).', 'efeito_no_comportamento': 'nenhum'},
    {'arquivo': 'cv.c/cv.h', 'tipo': 'extensao_opcional', 'descricao': 'peso exatamente zero em gerarVizinhoAvaliadoConfigurado desativa o operador (antes era entrada invalida).', 'efeito_no_comportamento': 'nenhum para chamadas existentes'},
    {'arquivo': 'cv.c', 'tipo': 'correcao_de_aviso', 'descricao': 'assinaturas das definicoes de gerarVizinhoAvaliadoConfigurado/Ponderado alinhadas as declaracoes de cv.h (aviso -Warray-parameter no GCC >= 11, que fazia tests/test_relatorio.py falhar); inicializador designado em otimizarCaminhaoBB.', 'efeito_no_comportamento': 'nenhum'},
]

REVISOES_INFRA = [
    {'versao': '1.1.0', 'itens': [
        'status por identificadores unicos de tarefa (tarefas reaproveitadas entre etapas da calibracao contam uma vez)',
        'criterio de selecao da calibracao configuravel (ranking lexicografico: rank medio, RPD medio, robustez, tempo; ou conservador com Wilcoxon) com exclusao de configuracoes invalidas/incompletas',
        'regime de tempo igual: orcamento inclui construcao; tempo restante recalculado apos cada construcao; excedentes e reinicios registrados',
        'tabelas e testes completos para as instancias fora da calibracao',
        'escopos de otimalidade explicitos no B&B; limite inferior dos drones = limite de carga',
        'frota: niveis 1-5 e 25/50/75/100 % da frota original, sem duplicatas',
        'tabelas consolidadas de comparacao com a literatura por classe e por quantidade de drones',
        'ablacao: tipo de variante, verificacao dos parametros efetivos, contagem de ativacoes e comparacao com orcamento igual',
        'hashes de scripts Python, configuracoes e modulos estatisticos; retomada recusada se a versao de execucao mudar']}]

LIMITACOES = [
    'As referencias UB/LB de 2024/2025 vem de referencias.csv do repositorio; nao houve nova consulta a literatura.',
    'tau_kj oficial e tratado como dado: peso, energia e autonomia nao foram recalculados de forma independente.',
    'Reprodutibilidade exata das trajetorias depende da implementacao de rand() (glibc x MinGW) e, quando o teto de tempo ou o prazo de 1 s do reparo regret-2 sao atingidos, da velocidade da maquina.',
    'O B&B dos drones otimiza quantidades sob ordem fixa de processamento; nao e exato para o escalonamento.',
    'O limite inferior proprio do PDSTSP-C (parametrico) e valido porem fraco em instancias grandes; gaps de otimalidade usam tambem o LB publicado (LB_2025).',
    'As instancias de calibracao fazem parte do conjunto completo de 60; por isso as conclusoes sao reportadas tambem nas instancias fora da calibracao, que nao sao um conjunto externo independente.',
    'Operacoes nao interrompiveis (construcao NN2OPT, avaliacao atomica de movimentos, macros LNS, B&B final opcional) podem exceder ligeiramente o orcamento; os excedentes sao medidos e publicados.',
    'Todas as 60 instancias ja foram usadas em decisoes de desenvolvimento anteriores do projeto (ver tuning/README.md); nao ha conjunto externo intocado.',
    'Experimentos de sensibilidade usam instancias modificadas e nao sao comparaveis com a literatura.',
]

DICIONARIO = {
    'unidades': {'makespan, tempo_caminhao, tempo_drones, tau': 'minutos', 'tempo_*_s': 'segundos de parede (monotonico)', 'tempo_cpu_s': 'segundos de CPU do processo',
                 'rpd_*_percent': 'pontos percentuais', 'gap_*_percent': 'pontos percentuais'},
    'resultados_brutos.colunas': {
        'id': 'identificador da tarefa (hash da definicao)', 'categoria': 'experimento', 'regime': 'criterio_original | tempo_igual | construcao',
        'algoritmo': 'ver algoritmos', 'variante': 'variante (ablacao/vizinhancas)', 'etapa': 'etapa da calibracao',
        'instancia_original': 'false para instancias derivadas', 'fator/nivel': 'cenario de sensibilidade',
        'semente': 'semente passada a srand()', 'id_config': 'chave de resultados_brutos.parametros_por_id_config',
        'viavel_c/viavel_python': 'resultado dos validadores independentes',
        'makespan_inicial': 'makespan da solucao inicial (null para construtivos: nao se aplica)',
        'makespan_final/melhor_makespan': 'makespan devolvido (o SA devolve a melhor solucao encontrada)',
        'makespan_corrente_final': 'solucao corrente ao terminar (null no regime com reinicios e em construtivos)',
        'tempo_ate_melhor_s': 'instante (desde o inicio da tarefa) em que a melhor solucao foi encontrada',
        'iteracoes': 'propostas locais do SA (null em construtivos: nao se aplica)', 'avaliacoes': 'avaliacoes da funcao objetivo contadas pelo SA (propostas locais + macros; exclui calibracao e reparos)',
        'movimentos_aceitos/movimentos_melhora_corrente': 'apenas operadores locais', 'novos_melhores_globais': 'atualizacoes da melhor solucao global (todas as fontes)',
        'missoes_colaborativas': 'missoes com k >= 2', 'max_drones_missao': 'maior k usado (null sem missoes)',
        'utilizacao_frota': 'soma(k*duracao)/(m * termino dos drones)', 'reinicios': 'execucoes do SA dentro do orcamento (regime tempo_igual)',
        'rpd_bks_percent': '100*(melhor_makespan - UB_2025)/UB_2025, somente instancias originais',
        'erro': 'mensagem quando status != ok; campos numericos ficam null'},
    'nulos': 'null indica valor inexistente/nao aplicavel (nunca zero); o motivo esta na descricao do campo ou em *_motivo_nulo.',
}


def validar_final(caminho: Path) -> list[str]:
    problemas = []
    texto = caminho.read_text(encoding='utf-8')
    for token in ('NaN', 'Infinity'):
        if f': {token}' in texto or f':{token}' in texto or f'[{token}' in texto or f', {token}' in texto:
            problemas.append(f'token {token} encontrado')
    dados = json.loads(texto)
    obrigatorias = ['schema_version', 'projeto', 'descricao_problema', 'metodologia', 'ambiente_computacional',
                    'configuracao_experimental', 'algoritmos', 'instancias', 'validacao', 'referencias_literatura',
                    'experimentos', 'resultados_brutos', 'solucoes_representativas', 'estatisticas_descritivas',
                    'testes_estatisticos', 'tabelas_consolidadas', 'informacoes_para_graficos', 'falhas_e_inconsistencias',
                    'limitacoes_experimentais', 'status_experimentos', 'alteracoes_codigo', 'resumo_executivo']
    problemas += [f'chave ausente: {k}' for k in obrigatorias if k not in dados]
    for k in ['construtivos', 'calibracao', 'comparacao_principal', 'branch_and_bound', 'ablacao', 'vizinhancas', 'convergencia', 'sensibilidade']:
        if k not in dados['experimentos']:
            problemas.append(f'experimento ausente: {k}')
    return problemas


def consolidar(pasta: Path) -> int:
    print(f'Consolidando {pasta} ...')
    c = Consolidador(pasta)
    final = c.gerar()
    avisos = []
    final = limpar_nao_finitos(final, '', avisos)
    destino = pasta / ARQUIVO_FINAL
    escrever_json(destino, final)
    problemas = validar_final(destino)
    if problemas:
        print('PROBLEMAS NO JSON FINAL:', problemas, file=sys.stderr)
        return 4
    tamanho = destino.stat().st_size / 1024 ** 2
    print(f'JSON final valido (UTF-8, sem NaN/Infinity): {destino} ({tamanho:.2f} MiB)')
    print(f'Falhas/inconsistencias registradas: {len(c.falhas)}')
    return 0


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('pasta')
    sys.exit(consolidar(Path(ap.parse_args().pasta).resolve()))
