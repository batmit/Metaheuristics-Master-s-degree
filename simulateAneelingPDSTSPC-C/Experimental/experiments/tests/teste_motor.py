"""Testes do motor C: validador independente (casos invalidos fabricados),
exatos de referencia versus forca bruta e otimos de instancias minusculas
versus os metodos do projeto. Requer o motor compilado."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from comum import MOTOR, catalogo_instancias, executar_motor  # noqa: E402
from instancias_derivadas import gerar  # noqa: E402


def main() -> int:
    if not MOTOR.exists():
        print('Motor nao compilado: execute python experiments/scripts/compilar.py', file=sys.stderr)
        return 2
    cat = {c['nome']: c for c in catalogo_instancias()}
    falhas = 0
    for nome in ['20-r-c', '24-rc-c', '67-c-c', '200-r-e']:
        c = cat[nome]
        r = executar_motor(['testes', '--instancia', c['arquivo'], '--tau', c['arquivo_tau']], 300)
        s = r['saida'] or {}
        ok = r['status'] == 'ok' and s.get('aprovados') == s.get('total')
        falhas += not ok
        print(f"testes {nome}: {s.get('aprovados')}/{s.get('total')} {'OK' if ok else 'FALHOU'}")
        for t in s.get('testes', []):
            if not t['aprovado']:
                print('   falhou:', t['teste'], t['detalhe'])
    with tempfile.TemporaryDirectory() as pasta:
        for nome, q in [('15-r-e', 6), ('25-r-e', 9), ('27-rc-e', 10)]:
            m = gerar(cat[nome], 'truncar_clientes', q, Path(pasta))
            r = executar_motor(['exato', '--instancia', m['arquivo'], '--tau', m['arquivo_tau'], '--sementes', '1,2'], 600)
            s = r['saida'] or {}
            ok = (r['status'] == 'ok' and s.get('prova_otimalidade') and s['validacao_otimo']['viavel']
                  and s['limite_inferior_valido']
                  and not any(x['abaixo_do_otimo_inconsistente'] or not x['viavel'] for x in s['metodos']))
            falhas += not ok
            print(f"exato {m['nome']}: otimo={s.get('otimo')} {'OK' if ok else 'FALHOU'}")
    print(json.dumps({'teste': 'motor', 'falhas': falhas}))
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
