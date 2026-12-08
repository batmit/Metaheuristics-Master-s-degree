"""Registro automatico do ambiente computacional (Linux, Windows e macOS)."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from comum import BIN, RAIZ, agora_iso, python_info


def _cmd(args: list[str], timeout: float = 20) -> str | None:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=RAIZ)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def cpu() -> dict:
    info = {'modelo': platform.processor() or None, 'nucleos_logicos': os.cpu_count(),
            'nucleos_fisicos': None, 'fonte': 'platform'}
    sistema = platform.system()
    if sistema == 'Linux' and Path('/proc/cpuinfo').exists():
        texto = Path('/proc/cpuinfo').read_text(errors='ignore')
        m = re.search(r'model name\s*:\s*(.+)', texto)
        if m:
            info['modelo'] = m.group(1).strip()
        pares = set(re.findall(r'physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)', texto, re.S))
        info['nucleos_fisicos'] = len(pares) or None
        info['fonte'] = '/proc/cpuinfo'
    elif sistema == 'Windows':
        saida = _cmd(['powershell', '-NoProfile', '-Command',
                      'Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json'])
        try:
            dados = json.loads(saida) if saida else None
            dados = dados[0] if isinstance(dados, list) else dados
            if dados:
                info.update(modelo=dados.get('Name'), nucleos_fisicos=dados.get('NumberOfCores'),
                            nucleos_logicos=dados.get('NumberOfLogicalProcessors'), fonte='Win32_Processor')
        except (json.JSONDecodeError, TypeError):
            pass
    elif sistema == 'Darwin':
        info['modelo'] = _cmd(['sysctl', '-n', 'machdep.cpu.brand_string']) or info['modelo']
        fis = _cmd(['sysctl', '-n', 'hw.physicalcpu'])
        info['nucleos_fisicos'] = int(fis) if fis and fis.isdigit() else None
        info['fonte'] = 'sysctl'
    return info


def memoria_gib() -> float | None:
    sistema = platform.system()
    try:
        if sistema == 'Linux':
            m = re.search(r'MemTotal:\s*(\d+) kB', Path('/proc/meminfo').read_text())
            return round(int(m.group(1)) / 1024 ** 2, 2) if m else None
        if sistema == 'Windows':
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('sullAvailExtendedVirtual', ctypes.c_ulonglong)]
            st = MEM()
            st.dwLength = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return round(st.ullTotalPhys / 1024 ** 3, 2)
        if sistema == 'Darwin':
            v = _cmd(['sysctl', '-n', 'hw.memsize'])
            return round(int(v) / 1024 ** 3, 2) if v else None
    except Exception:  # noqa: BLE001 - registro informativo
        return None
    return None


def git() -> dict:
    if not shutil.which('git'):
        return {'disponivel': False, 'commit': None, 'alteracoes_nao_commitadas': None,
                'motivo': 'git nao encontrado no PATH'}
    commit = _cmd(['git', 'rev-parse', 'HEAD'])
    if commit is None:
        return {'disponivel': False, 'commit': None, 'alteracoes_nao_commitadas': None,
                'motivo': 'diretorio nao e um repositorio git'}
    status = _cmd(['git', 'status', '--porcelain']) or ''
    linhas = [l for l in status.splitlines() if l.strip() and 'experiments/results/' not in l]
    return {'disponivel': True, 'commit': commit, 'ramo': _cmd(['git', 'rev-parse', '--abbrev-ref', 'HEAD']),
            'alteracoes_nao_commitadas': bool(linhas), 'arquivos_alterados': linhas[:50]}


def coletar(paralelo: int = 1) -> dict:
    build = BIN / 'build_info.json'
    info_build = json.loads(build.read_text(encoding='utf-8')) if build.exists() else None
    return {
        'coletado_em': agora_iso(),
        'sistema_operacional': {'sistema': platform.system(), 'versao': platform.version(),
                                'release': platform.release(), 'plataforma': platform.platform()},
        'arquitetura': platform.machine(),
        'processador': cpu(),
        'memoria_ram_gib': memoria_gib(),
        'compilacao': info_build,
        'python': python_info(),
        'bibliotecas': {'c': 'biblioteca padrao C (libm); sem dependencias externas',
                        'python': 'somente biblioteca padrao; SciPy opcional apenas nos testes de conferencia'},
        'git': git(),
        'threads_por_execucao': 1,
        'execucoes_simultaneas': paralelo,
        'relogios': {'parede': 'monotonico (QueryPerformanceCounter no Windows; CLOCK_MONOTONIC em POSIX)',
                     'cpu': 'tempo de CPU do processo (GetProcessTimes; CLOCK_PROCESS_CPUTIME_ID)'},
    }


if __name__ == '__main__':
    print(json.dumps(coletar(), indent=1, ensure_ascii=False))
