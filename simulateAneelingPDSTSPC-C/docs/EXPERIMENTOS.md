# Experimentos e configurações

## Perfil adotado em 20/11/2026

`parametrosSARapido()` habilita `perturbacaoCaminhao=8`: remoção parcial e
regret-2 entre recursos, com o gatilho e os limites validados nos experimentos.
A adoção muda o perfil padrão; os relatórios históricos descrevem o código
e o padrão vigentes quando foram produzidos. Seus snapshots são preservados.

O bloco crítico dos drones e os experimentos de B&B do caminhão continuam
opcionais. Não houve fusão de todos os operadores em uma única execução.

## Catálogo

| Estudo | Pergunta | Conclusão na amostra | Evidência |
|---|---|---|---|
| B&B após 5 propostas | Refinar frequentemente os recursos ajuda? | Custo dominante; reduz fortemente a exploração do SA. | [Relatório BB5](experimento_bb5_20261119.md) |
| B&B com filtro de gargalo | Evitar chamadas no caminhão sem gargalo compensa? | Reduz custo frente a BB5; benefício de qualidade não consistente. | [Relatório do filtro](experimento_bb5_gargalo_20261119.md) |
| B&B do caminhão ao final | Melhorar apenas a rota final ajuda o makespan? | Nenhuma melhoria nas rotas da amostra, com custo adicional. | [Relatório final](experimento_bb_final_20261119.md) |
| Double-bridge | Perturbar a rota e reaquecer ajuda? | Sem calor adicional foi mais promissor; reaquecer não compensou. | [Relatório de perturbação](experimento_perturbacao_20261119.md) |
| Troca entre recursos | Transferências com compensação ajudam? | Ganho agregado no teste; combinar com bridge não o ampliou. | [Relatório de trocas](experimento_troca_recursos_20261119.md) |
| Somente caminhão → drones | B&B imediato após transferência ajuda? | Pequeno ganho adicional; retirar macros antigos prejudicou o controle. | [Relatório unidirecional](experimento_unidirecional_20261119.md) |
| Remoção/regret-2 | Priorizar arrependimento supera reinserção greedy? | Melhor gap agregado que base e controle greedy; adotado no padrão. | [Relatório regret-2](experimento_regret2_20261120.md) |
| Bloco crítico dos drones | Alterar ordem e quantidades das missões ajuda? | Melhora a base e é barato; regret-2 ainda melhor no agregado. | [Relatório do bloco](experimento_bloco_drone_20261120.md) |

As comparações e tempos só devem ser usados dentro do respectivo protocolo.
O teste unidirecional tem controles com mecanismos antigos desativados; não
é diretamente intercambiável com os testes que preservam esses mecanismos.

## Seleção de variantes

O runner `tests/benchmark_perturbacao.c` recebe o modo explicitamente, sem
depender do perfil padrão. O nome `perturbacaoCaminhao` é histórico.

| Modo | Perturbação adicional |
|---:|---|
| 0 | Desativada; base anterior. |
| 1 | Double-bridge e até dois passes de 2-opt no caminhão. |
| 2 | Double-bridge com reaquecimento adicional. |
| 3 | Transferências entre recursos com compensação. |
| 4 | Transferências com compensação e double-bridge. |
| 5 | Transferência somente caminhão → drones. |
| 6 | Transferência somente caminhão → drones e B&B imediato dos drones. |
| 7 | Remoção parcial com reinserção greedy adicional. |
| **8** | **Remoção parcial com regret-2; padrão atual.** |
| 9 | Remoção e reinserção de bloco crítico dos drones. |

Os modos são alternativas, não flags combináveis. O B&B após estagnação de
recurso usa `estagnacaoRecursoBB` e permanece desativado no padrão. Os runners
históricos `benchmark_bb5.c` e `benchmark_bb_final.c` fixam o modo 0 para
preservar suas bases anteriores à adoção do regret-2.

## Dados de cada estudo

Os diretórios `resultados/experimento_*/` contêm os artefatos disponíveis de
cada lote: execuções, certificados, resumo, proveniência e fontes congeladas.
Os estudos mais recentes também registram trilhas de temperatura e elite.
Repetições por anomalia ou remedição não contam como sementes independentes.
As condições e os arquivos exatos estão descritos em cada relatório.

Os snapshots são evidência histórica: não devem ser atualizados quando o
código ativo muda. O CSV `resultados/relatorio.csv` é um histórico separado,
com recordes acumulados e tempo da última execução.
