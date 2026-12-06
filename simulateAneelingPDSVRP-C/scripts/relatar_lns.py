"""Consolida os ensaios LNS de 22/11/2026 sem alterar o registro principal."""
import csv
import hashlib
import json
from pathlib import Path
from executar_benchmark import ROOT, validar


def load(name):
    out=ROOT/'output'/name
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    result=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    runs=[json.loads(s) for s in (out/'runs.jsonl').read_text(encoding='utf-8').splitlines()]
    expected={(r['instance'],r['trucks'],rep+1,m) for r in manifest['configurations']
              for rep in range(manifest['repetitions']) for m in manifest['variants']}
    actual={(r['instance'],r['trucks'],r['repetition'],r['variant']) for r in runs}
    if actual!=expected or len(runs)!=len(expected):raise RuntimeError('Ensaio incompleto: '+name)
    if result['runs']!=len(runs):raise RuntimeError('Resumo inconsistente: '+name)
    for source,sha in manifest['sha256'].items():
        file=out/'fontes'/Path(source).name
        if hashlib.sha256(file.read_bytes()).hexdigest()!=sha:raise RuntimeError('Fonte alterado: '+str(file))
    for r in runs:validar(r['best'],r['instance'],r['trucks'])
    return manifest,result,runs


def main():
    sm,s,sruns=load('lns_triagem_20261122');cm,c,cruns=load('lns_confirmacao_20261122')
    winner=s['selected']
    if winner not in cm['variants'] or sm['seed_base']==cm['seed_base']:raise RuntimeError('Confirmacao nao corresponde ao protocolo')
    pairs=list(csv.DictReader((ROOT/'output/lns_confirmacao_20261122/comparison.csv').open(encoding='utf-8')))
    controls=('base','mista_greedy')
    lines=['# Analise de outras remocoes e reinsercoes no PDSVRP-C', '',
           'Data: 22/11/2026. Menor makespan e melhor; unidade: minutos.', '',
           '## Protocolo e implementacao', '',
           'Foram implementadas nove variantes novas e dois controles. Os operadores usam a mesma '
           'fracao de remocao (5%-15%), o mesmo gatilho (500 tentativas sem melhora global), a mesma '
           'solucao de partida (estado atual do SA), a mesma calibracao e BB e o mesmo criterio de '
           'aceitacao de Metropolis. O custo do reparo entra no limite de tempo. O SA atual continua '
           'como padrao; os perfis sao experimentais.', '',
           'Remocao aleatoria, proximidade e contribuicao isolam os tres seletores antes misturados. '
           'Contribuicao usa economia de arestas nos caminhoes e menor carga viavel k*t/frota nos drones, '
           'medidas antes de remover. A remocao critica prioriza o recurso que determina o makespan '
           '(maior rota ou drones) e ordena por contribuicao. Segmento remove clientes consecutivos '
           'em ordem ciclica de uma rota sorteada, completando por contribuicao se ela for curta.', '',
           'A reinsercao em ordem aleatoria escolhe a melhor posicao e recurso para cada cliente. '
           'A global escolhe tambem o proximo cliente pelo menor makespan resultante. Regret-2 e regret-3 '
           'consideram alternativas por rota de caminhao e o melhor k de drones, em vez de agrupar todos '
           'os caminhoes numa unica alternativa; regret-k soma as diferencas c_i-c_1 e prioriza clientes '
           'com menos alternativas que k. O reparo com ruido perturba somente a escolha da insercao '
           'por uniforme +/-5% do makespan anterior. O objetivo final sempre e recalculado sem ruido.', '',
           'Cada checkpoint foi validado em C e independentemente em Python. A suite completa passou: '
           '90.000 vizinhos em 180 configuracoes, 29 testes Python, verificacoes do BB e 30 combinacoes '
           'basicas LNS por configuracao (5.400 reparos oficiais), alem dos casos sinteticos analiticos. '
           'Os fontes de cada ensaio foram congelados com SHA-256. O registro results/best.json e o '
           'executavel principal nao foram substituidos.', '',
           '## Triagem', '',
           'Oito instancias distribuidas pelos tamanhos do catalogo, S=2 e S=5: 16 configuracoes, '
           'duas sementes, dois segundos por execucao, quatro workers; 352 execucoes. '
           'Semente base 42. A verificacao de corretude terminou durante as primeiras execucoes da '
           'triagem; esta etapa exploratoria pode conter interferencia adicional de CPU. '
           'A confirmacao foi executada depois do termino dessa verificacao.', '',
           '| Variante nova | Vitorias vs mista | Empates | Derrotas | Reducao media vs mista |',
           '| --- | ---: | ---: | ---: | ---: |']
    for mode in sm['variants']:
        if mode in controls:continue
        v=s['comparisons'][mode]['mista_greedy']
        lines.append(f"| {mode} | {v['wins']} | {v['ties']} | {v['losses']} | {v['mean_reduction_pct']:.3f}% |")
    lines+=['',f'A variante selecionada foi **{winner}**, pela maior reducao media contra mista_greedy. '
            'Nenhuma variante nova teve media melhor que esse controle na triagem; a selecao indica '
            'a menos desfavoravel nesta amostra, nao uma vencedora comprovada.', '',
            '## Confirmacao com novas sementes', '',
            'Todas as 120 configuracoes grandes (30 instancias, S=2,3,4,5), duas sementes, tres segundos '
            'por execucao, quatro workers: 720 execucoes e 240 comparacoes pareadas por controle. '
            'Semente base 1729; semente efetiva = base + 10*n + S + 1000003*repeticao, modulo 2^32. '
            'Os controles foram executados novamente no mesmo lote. As sementes sao novas; as '
            'configuracoes incluem as da triagem, portanto nao ha separacao total de instancias.', '',
            '| Comparacao | Vitorias | Empates | Derrotas | Reducao media | Mediana |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    for mode in ('mista_greedy',winner):
        for control in controls:
            if mode==control:continue
            v=c['comparisons'][mode][control]
            lines.append(f"| {mode} vs {control} | {v['wins']} | {v['ties']} | {v['losses']} | {v['mean_reduction_pct']:.3f}% | {v['median_reduction_pct']:.3f}% |")
    lines+=['','Reducao positiva favorece a primeira variante. Percentuais sao medias aritmeticas '
            'por configuracao/semente, e nao razoes entre medias de makespan.', '',
            '| S | Contribuicao vs mista: vitorias | Empates | Derrotas | Reducao media |',
            '| --- | ---: | ---: | ---: | ---: |']
    for trucks in (2,3,4,5):
        group=[r for r in pairs if int(r['trucks'])==trucks]
        wins=sum(float(r[winner])<float(r['mista_greedy'])-1e-7 for r in group)
        losses=sum(float(r[winner])>float(r['mista_greedy'])+1e-7 for r in group)
        mean=sum(100*(float(r['mista_greedy'])-float(r[winner]))/float(r['mista_greedy']) for r in group)/len(group)
        lines.append(f'| {trucks} | {wins} | {len(group)-wins-losses} | {losses} | {mean:.3f}% |')
    lines+=['','## Trabalho realizado pelos reparos','',
            '| Variante na confirmacao | Execucoes com reparo | Reparos concluidos | Melhoraram estado atual |',
            '| --- | ---: | ---: | ---: |']
    for mode in cm['variants']:
        v=c['metrics'][mode]
        lines.append(f"| {mode} | {v['runs_with_repairs']} | {v['repairs']} | {v['improving_repairs']} |")
    v=c['comparisons'][winner]['mista_greedy']
    conclusion=('A contribuicao apresentou reducao media contra o controle misto neste ensaio.' if v['mean_reduction_pct']>0
                else 'A remocao exclusiva por contribuicao nao melhorou a media do controle misto neste ensaio.')
    lines+=['',f"Checkpoints validados: {s['checkpoints']} na triagem e {c['checkpoints']} na confirmacao; total {s['checkpoints']+c['checkpoints']}.", '',
            '## Interpretacao', '',conclusion+' A selecao usa uma amostra pequena e o tempo de tres segundos '
            'continua curto. Os resultados permitem comparar estes perfis nestes orcamentos, mas nao '
            'estabelecem superioridade geral nem otimo. O teste de sinais descritivo esta nos resumos, '
            'sem correcao por multiplas comparacoes; sementes e frotas da mesma instancia sao correlacionadas.', '',
            'As remocoes direcionadas e os reparos mais elaborados podem melhorar muitos estados atuais '
            'sem produzir novos melhores certificados. Por isso, a taxa de reparos que melhoram o estado '
            'atual nao foi usada para escolher o perfil. As versoes global e regret gastaram mais tempo '
            'por reparo e nao trouxeram novos melhores na triagem. Nao se deve estender esse resultado '
            'a outros gatilhos, percentuais de remocao ou orcamentos.', '',
            'Hipoteses para os resultados (nao causas demonstradas pelo experimento): foco exclusivo '
            'no maior recurso pode apenas deslocar o gargalo; remocao mista preserva diversidade; '
            'muitas insercoes ficam em plato de makespan, reduzindo a informacao do regret; '
            'reparo global/regret avalia todos os clientes pendentes em cada passo, enquanto a ordem '
            'aleatoria avalia apenas um, o que reduz a quantidade de tentativas dentro do prazo. '
            'As contagens observadas apoiam a diferenca de custo, mas nao isolam sua contribuicao '
            'para a qualidade final.', '',
            'A instrumentacao emite uma linha por reparo concluido e seu custo tambem entra no prazo. '
            'As comparacoes com base incluem esse custo; o controle misto e a variante por contribuicao '
            'usam a mesma instrumentacao. O tempo medido inclui inicializacao e calibracao.', '',
            'Mantido o SA base como padrao. Os perfis permanecem disponiveis para ensaios futuros.', '',
            '## Reproducao e artefatos', '',
            '`python scripts/experimentar_lns.py --phase screen --seconds 2 --repetitions 2 --workers 4 --output output/lns_triagem_20261122`', '',
            f'`python scripts/experimentar_lns.py --phase confirm --seconds 3 --repetitions 2 --workers 4 --seed-base 1729 --variants base,mista_greedy,{winner} --output output/lns_confirmacao_20261122`', '',
            'Destinos existentes exigem --resume e fontes/parametros identicos. '
            'Para apenas revalidar certificados e recalcular tabelas: '
            '`python scripts/experimentar_lns.py --summarize --output DIRETORIO`.', '',
            '`python scripts/relatar_lns.py` revalida fontes arquivados e melhores certificados e regenera este relatorio.', '',
            'Cada diretorio inclui manifest.json, fontes/, runs.jsonl, comparison.csv, summary.json e relatorio.md.', '',
            'Referencias: [Ropke e Pisinger, 2006](https://doi.org/10.1287/trsc.1050.0135) '
            'e [Hemmelmayr et al., 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3587400/). '
            'Foram usadas familias de operadores adaptadas ao PDSVRP-C; nao foi implementada '
            'selecao adaptativa de pesos de um ALNS completo.']
    target=ROOT/'docs/auditorias/experimento_lns_20261122.md'
    target.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(target)

if __name__=='__main__':main()
