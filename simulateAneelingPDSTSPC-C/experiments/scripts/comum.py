"""Utilitarios comuns da infraestrutura experimental (somente biblioteca padrao)."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

EXP = Path(__file__).resolve().parents[1]          # experiments/
RAIZ = EXP.parent                                  # raiz do projeto
INST = RAIZ / 'instances' / 'pdstsp-c'
CONFIG = EXP / 'config'
BIN = EXP / 'bin'
RESULTADOS = EXP / 'results'
EXE = '.exe' if os.name == 'nt' else ''
MOTOR = BIN / ('pdstspc_exp' + EXE)

FONTES_ALGORITMO = ['SA.c', 'SA.h', 'cv.c', 'cv.h', 'main.h', 'lerInstancias.c', 'lerInstancias.h']
FONTES_MOTOR = ['experiments/src/pdstspc_exp.c', 'experiments/src/exp_util.c',
                'experiments/src/exp_validador.c', 'experiments/include/exp_util.h',
                'experiments/include/exp_validador.h']


def caminho_relativo(p: Path) -> str:
    """Caminho relativo a raiz do projeto (com '/'), ou absoluto se estiver fora."""
    try:
        return str(Path(p).resolve().relative_to(RAIZ.resolve())).replace('\\', '/')
    except ValueError:
        return str(Path(p).resolve())


def agora_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def sha256_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def json_canonico(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def mesclar(base: dict, sobre: dict) -> dict:
    """Mescla profunda (dicionarios); listas e valores sao substituidos.
    Um dicionario com "__substituir__": true substitui integralmente o da base."""
    saida = copy.deepcopy(base)
    for k, v in sobre.items():
        if isinstance(v, dict) and v.get('__substituir__'):
            saida[k] = {kk: copy.deepcopy(vv) for kk, vv in v.items() if kk != '__substituir__'}
        elif isinstance(v, dict) and isinstance(saida.get(k), dict):
            saida[k] = mesclar(saida[k], v)
        else:
            saida[k] = copy.deepcopy(v)
    return saida


def carregar_config(perfil: str) -> dict:
    base = json.loads((CONFIG / 'base.json').read_text(encoding='utf-8'))
    arquivo = CONFIG / f'perfil_{perfil}.json'
    if not arquivo.exists():
        raise SystemExit(f'Perfil desconhecido: {perfil} (esperado {arquivo})')
    sobre = json.loads(arquivo.read_text(encoding='utf-8'))
    cfg = mesclar(base, sobre)
    cfg['perfil'] = perfil
    return cfg


def limpar_nao_finitos(obj: Any, caminho: str = '', avisos: list | None = None) -> Any:
    """Troca NaN/Infinity por null (JSON estrito), registrando o campo."""
    if isinstance(obj, float) and not math.isfinite(obj):
        if avisos is not None:
            avisos.append(caminho)
        return None
    if isinstance(obj, dict):
        return {k: limpar_nao_finitos(v, f'{caminho}.{k}', avisos) for k, v in obj.items()}
    if isinstance(obj, list):
        return [limpar_nao_finitos(v, f'{caminho}[]', avisos) for v in obj]
    return obj


# ------------------------------------------------------------- instancias
def catalogo_instancias() -> list[dict]:
    """Instancias oficiais (catalog.csv + referencias.csv)."""
    with open(INST / 'catalog.csv', encoding='utf-8-sig') as f:
        cat = {r['instance']: r for r in csv.DictReader(f)}
    with open(INST / 'referencias.csv', encoding='utf-8-sig') as f:
        refs = {r['instance']: r for r in csv.DictReader(f)}
    saida = []
    for nome, r in cat.items():
        saida.append({
            'nome': nome,
            'clientes': int(r['customers']),
            'drones': int(r['drones']),
            'arquivo': f"instances/pdstsp-c/{r['instance_file']}",
            'arquivo_tau': f"instances/pdstsp-c/{r['drone_times_file']}",
            'sha256_catalogo': r['instance_sha256'],
            'sha256_tau_catalogo': r['drone_times_sha256'],
            'referencia': refs.get(nome),
        })
    saida.sort(key=lambda x: (x['clientes'], x['nome']))
    return saida


def familia(nome: str) -> dict:
    """Sufixos do nome N-a-b. O significado dos sufixos nao e declarado no
    repositorio; registram-se os rotulos e a posicao medida do deposito."""
    partes = nome.split('-')
    return {
        'clientes_no_nome': int(partes[0]) if partes and partes[0].isdigit() else None,
        'rotulo_distribuicao': partes[1] if len(partes) > 1 else None,
        'rotulo_secundario': partes[2] if len(partes) > 2 else None,
        'classe_tamanho': 'pequena' if partes and partes[0].isdigit() and int(partes[0]) <= 30 else 'grande',
    }


# ------------------------------------------------------------- execucao
def executar_motor(args: list[str], timeout: float, cwd: Path = RAIZ) -> dict:
    """Executa o motor C; devolve status, codigo, duracao, saida JSON e stderr."""
    inicio = time.monotonic()
    try:
        proc = subprocess.run([str(MOTOR), *args], cwd=cwd, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return {'status': 'timeout', 'codigo': None, 'duracao_processo_s': time.monotonic() - inicio,
                'saida': None, 'stderr': (e.stderr or '')[-2000:] if isinstance(e.stderr, str) else '',
                'erro': f'processo encerrado apos {timeout:.0f} s'}
    except OSError as e:
        return {'status': 'erro_execucao', 'codigo': None, 'duracao_processo_s': time.monotonic() - inicio,
                'saida': None, 'stderr': '', 'erro': str(e)}
    duracao = time.monotonic() - inicio
    saida = None
    erro = None
    try:
        linhas = [l for l in proc.stdout.splitlines() if l.strip()]
        saida = json.loads(linhas[-1]) if linhas else None
    except (json.JSONDecodeError, IndexError) as e:
        erro = f'saida JSON invalida: {e}'
    if saida is None and erro is None:
        erro = 'sem saida'
    status = 'ok' if proc.returncode == 0 and saida is not None and saida.get('status', 'ok') == 'ok' else 'falha'
    if status == 'falha' and erro is None:
        erro = (saida or {}).get('erro') or f'codigo de retorno {proc.returncode}'
    return {'status': status, 'codigo': proc.returncode, 'duracao_processo_s': duracao,
            'saida': saida, 'stderr': proc.stderr[-2000:], 'erro': erro}


def anexar_jsonl(caminho: Path, registro: dict) -> None:
    """Grava um registro imediatamente (flush + fsync): checkpoint por execucao."""
    linha = json.dumps(limpar_nao_finitos(registro), ensure_ascii=False, allow_nan=False)
    with open(caminho, 'a', encoding='utf-8') as f:
        f.write(linha + '\n')
        f.flush()
        os.fsync(f.fileno())


def ler_jsonl(caminho: Path) -> list[dict]:
    """Le registros; ignora uma ultima linha truncada por interrupcao."""
    if not caminho.exists():
        return []
    saida = []
    with open(caminho, encoding='utf-8') as f:
        for linha in f:
            linha = linha.strip()
            if not linha:
                continue
            try:
                saida.append(json.loads(linha))
            except json.JSONDecodeError:
                continue
    return saida


def escrever_json(caminho: Path, obj: Any) -> None:
    tmp = caminho.with_suffix(caminho.suffix + '.tmp')
    tmp.write_text(json.dumps(limpar_nao_finitos(obj), ensure_ascii=False, indent=1, allow_nan=False),
                   encoding='utf-8')
    os.replace(tmp, caminho)


def id_tarefa(definicao: dict) -> str:
    return hashlib.sha1(json_canonico(definicao).encode('utf-8')).hexdigest()[:20]


def formatar_duracao(segundos: float) -> str:
    segundos = max(0, int(segundos))
    h, r = divmod(segundos, 3600)
    m, s = divmod(r, 60)
    return f'{h:d}h{m:02d}m{s:02d}s'


def python_info() -> dict:
    return {'versao': platform.python_version(), 'implementacao': platform.python_implementation(),
            'executavel': sys.executable}


def iterar_lotes(itens: Iterable, tamanho: int):
    lote = []
    for x in itens:
        lote.append(x)
        if len(lote) == tamanho:
            yield lote
            lote = []
    if lote:
        yield lote
