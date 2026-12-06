# Remocao e regret-2 no PDSVRP-C

Data: 22/11/2026. Tempos em minutos; menor makespan e melhor.

120 configuracoes grandes, 3 sementes, 2 segundos por execucao e 4 workers.
Sementes pareadas: (42 + 10*n + S + 1000003*repeticao) modulo 2^32.

Base: SA atual. Greedy e regret-2: substituem uma tentativa apos 500 tentativas sem melhora global, removendo de 5% a 15% dos clientes da solucao atual. Selecao equiprovavel: aleatoria, proximidade Manhattan ou contribuicao (economia de arestas; carga k*t/frota para drones). Aceitacao por Metropolis; calibracao e BB iguais entre versoes.

Adaptado de reconstruirParcialRegretCV do projeto irmao PDSTSP-C. Regret = diferenca entre a melhor insercao em qualquer rota de caminhao e a melhor missao drone entre todos os k viaveis. Clientes sem alternativa drone tem prioridade. O controle greedy usa ordem aleatoria e as mesmas alternativas. Diferencas desta adaptacao: varias rotas, desempates deterministas e sem polimento 2-opt adicional no reparo.

Cada checkpoint foi validado integralmente em C e independentemente em Python. O executavel principal e results/best.json foram preservados.

| Comparacao por configuracao/semente | Vitorias | Empates | Derrotas | Reducao media |
| --- | ---: | ---: | ---: | ---: |
| greedy_vs_base | 27 | 328 | 5 | 0.729% |
| regret2_vs_base | 6 | 334 | 20 | -0.603% |
| regret2_vs_greedy | 0 | 326 | 34 | -1.449% |

Checkpoints validados: 1422.

Reducao positiva favorece a primeira versao. Media aritmetica dos percentuais por configuracao/semente. Orcamento curto, concorrencia e ausencia de teste estatistico limitam a conclusao; este ensaio nao demonstra superioridade geral nem otimo. Os perfis permanecem experimentais (SA_REGRET_MODE=0/1/2); padrao 0.

Reproducao: `python scripts/experimentar_regret2.py --seconds 2 --repetitions 3 --workers 4`.
Artefatos: runs.jsonl com certificados, comparison.csv, summary.json e copias dos fontes.

Conclusao deste ensaio: manter o SA base como padrao. O controle com remocao e reparo greedy foi mais promissor; o regret-2 neste gatilho e orcamento nao apresentou ganho. Comparacoes mais longas sao necessarias antes de promover qualquer perfil.

Os fontes arquivados correspondem ao ensaio. A versao de trabalho acrescenta retorno imediato para instancia sem clientes e validacao do valor de SA_REGRET_MODE; as configuracoes medidas nao sao afetadas.
