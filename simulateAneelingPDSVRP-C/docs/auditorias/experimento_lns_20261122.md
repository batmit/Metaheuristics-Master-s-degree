# Analise de outras remocoes e reinsercoes no PDSVRP-C

Data: 22/11/2026. Menor makespan e melhor; unidade: minutos.

## Protocolo e implementacao

Foram implementadas nove variantes novas e dois controles. Os operadores usam a mesma fracao de remocao (5%-15%), o mesmo gatilho (500 tentativas sem melhora global), a mesma solucao de partida (estado atual do SA), a mesma calibracao e BB e o mesmo criterio de aceitacao de Metropolis. O custo do reparo entra no limite de tempo. O SA atual continua como padrao; os perfis sao experimentais.

Remocao aleatoria, proximidade e contribuicao isolam os tres seletores antes misturados. Contribuicao usa economia de arestas nos caminhoes e menor carga viavel k*t/frota nos drones, medidas antes de remover. A remocao critica prioriza o recurso que determina o makespan (maior rota ou drones) e ordena por contribuicao. Segmento remove clientes consecutivos em ordem ciclica de uma rota sorteada, completando por contribuicao se ela for curta.

A reinsercao em ordem aleatoria escolhe a melhor posicao e recurso para cada cliente. A global escolhe tambem o proximo cliente pelo menor makespan resultante. Regret-2 e regret-3 consideram alternativas por rota de caminhao e o melhor k de drones, em vez de agrupar todos os caminhoes numa unica alternativa; regret-k soma as diferencas c_i-c_1 e prioriza clientes com menos alternativas que k. O reparo com ruido perturba somente a escolha da insercao por uniforme +/-5% do makespan anterior. O objetivo final sempre e recalculado sem ruido.

Cada checkpoint foi validado em C e independentemente em Python. A suite completa passou: 90.000 vizinhos em 180 configuracoes, 29 testes Python, verificacoes do BB e 30 combinacoes basicas LNS por configuracao (5.400 reparos oficiais), alem dos casos sinteticos analiticos. Os fontes de cada ensaio foram congelados com SHA-256. O registro results/best.json e o executavel principal nao foram substituidos.

## Triagem

Oito instancias distribuidas pelos tamanhos do catalogo, S=2 e S=5: 16 configuracoes, duas sementes, dois segundos por execucao, quatro workers; 352 execucoes. Semente base 42. A verificacao de corretude terminou durante as primeiras execucoes da triagem; esta etapa exploratoria pode conter interferencia adicional de CPU. A confirmacao foi executada depois do termino dessa verificacao.

| Variante nova | Vitorias vs mista | Empates | Derrotas | Reducao media vs mista |
| --- | ---: | ---: | ---: | ---: |
| aleatoria_greedy | 1 | 29 | 2 | -0.588% |
| proximidade_greedy | 0 | 29 | 3 | -0.820% |
| contribuicao_greedy | 0 | 31 | 1 | -0.391% |
| critica_greedy | 0 | 28 | 4 | -1.588% |
| segmento_greedy | 0 | 29 | 3 | -2.674% |
| critica_global | 0 | 28 | 4 | -2.790% |
| critica_regret2_rotas | 0 | 28 | 4 | -2.790% |
| critica_regret3_rotas | 0 | 28 | 4 | -2.790% |
| critica_ruido | 0 | 28 | 4 | -1.845% |

A variante selecionada foi **contribuicao_greedy**, pela maior reducao media contra mista_greedy. Nenhuma variante nova teve media melhor que esse controle na triagem; a selecao indica a menos desfavoravel nesta amostra, nao uma vencedora comprovada.

## Confirmacao com novas sementes

Todas as 120 configuracoes grandes (30 instancias, S=2,3,4,5), duas sementes, tres segundos por execucao, quatro workers: 720 execucoes e 240 comparacoes pareadas por controle. Semente base 1729; semente efetiva = base + 10*n + S + 1000003*repeticao, modulo 2^32. Os controles foram executados novamente no mesmo lote. As sementes sao novas; as configuracoes incluem as da triagem, portanto nao ha separacao total de instancias.

| Comparacao | Vitorias | Empates | Derrotas | Reducao media | Mediana |
| --- | ---: | ---: | ---: | ---: | ---: |
| mista_greedy vs base | 29 | 206 | 5 | 1.050% | 0.000% |
| contribuicao_greedy vs base | 25 | 211 | 4 | 1.017% | 0.000% |
| contribuicao_greedy vs mista_greedy | 11 | 219 | 10 | -0.069% | 0.000% |

Reducao positiva favorece a primeira variante. Percentuais sao medias aritmeticas por configuracao/semente, e nao razoes entre medias de makespan.

| S | Contribuicao vs mista: vitorias | Empates | Derrotas | Reducao media |
| --- | ---: | ---: | ---: | ---: |
| 2 | 2 | 58 | 0 | 0.115% |
| 3 | 2 | 52 | 6 | -0.648% |
| 4 | 3 | 54 | 3 | -0.020% |
| 5 | 4 | 55 | 1 | 0.276% |

## Trabalho realizado pelos reparos

| Variante na confirmacao | Execucoes com reparo | Reparos concluidos | Melhoraram estado atual |
| --- | ---: | ---: | ---: |
| base | 0 | 0 | 0 |
| mista_greedy | 240 | 122597 | 83325 |
| contribuicao_greedy | 240 | 115864 | 87190 |

Checkpoints validados: 472 na triagem e 1153 na confirmacao; total 1625.

## Interpretacao

A remocao exclusiva por contribuicao nao melhorou a media do controle misto neste ensaio. A selecao usa uma amostra pequena e o tempo de tres segundos continua curto. Os resultados permitem comparar estes perfis nestes orcamentos, mas nao estabelecem superioridade geral nem otimo. O teste de sinais descritivo esta nos resumos, sem correcao por multiplas comparacoes; sementes e frotas da mesma instancia sao correlacionadas.

As remocoes direcionadas e os reparos mais elaborados podem melhorar muitos estados atuais sem produzir novos melhores certificados. Por isso, a taxa de reparos que melhoram o estado atual nao foi usada para escolher o perfil. As versoes global e regret gastaram mais tempo por reparo e nao trouxeram novos melhores na triagem. Nao se deve estender esse resultado a outros gatilhos, percentuais de remocao ou orcamentos.

Hipoteses para os resultados (nao causas demonstradas pelo experimento): foco exclusivo no maior recurso pode apenas deslocar o gargalo; remocao mista preserva diversidade; muitas insercoes ficam em plato de makespan, reduzindo a informacao do regret; reparo global/regret avalia todos os clientes pendentes em cada passo, enquanto a ordem aleatoria avalia apenas um, o que reduz a quantidade de tentativas dentro do prazo. As contagens observadas apoiam a diferenca de custo, mas nao isolam sua contribuicao para a qualidade final.

A instrumentacao emite uma linha por reparo concluido e seu custo tambem entra no prazo. As comparacoes com base incluem esse custo; o controle misto e a variante por contribuicao usam a mesma instrumentacao. O tempo medido inclui inicializacao e calibracao.

Mantido o SA base como padrao. Os perfis permanecem disponiveis para ensaios futuros.

## Reproducao e artefatos

`python scripts/experimentar_lns.py --phase screen --seconds 2 --repetitions 2 --workers 4 --output output/lns_triagem_20261122`

`python scripts/experimentar_lns.py --phase confirm --seconds 3 --repetitions 2 --workers 4 --seed-base 1729 --variants base,mista_greedy,contribuicao_greedy --output output/lns_confirmacao_20261122`

Destinos existentes exigem --resume e fontes/parametros identicos. Para apenas revalidar certificados e recalcular tabelas: `python scripts/experimentar_lns.py --summarize --output DIRETORIO`.

`python scripts/relatar_lns.py` revalida fontes arquivados e melhores certificados e regenera este relatorio.

Cada diretorio inclui manifest.json, fontes/, runs.jsonl, comparison.csv, summary.json e relatorio.md.

Referencias: [Ropke e Pisinger, 2006](https://doi.org/10.1287/trsc.1050.0135) e [Hemmelmayr et al., 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3587400/). Foram usadas familias de operadores adaptadas ao PDSVRP-C; nao foi implementada selecao adaptativa de pesos de um ALNS completo.
