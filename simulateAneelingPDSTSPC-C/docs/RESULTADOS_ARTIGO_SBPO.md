# Resultados para o esboço do artigo SBPO

Lote de 01/12/2026 conforme [protocolo](PROTOCOLO_ARTIGO_SBPO.md). Dados brutos,
hashes e resumos estão em `resultados/experimento_artigo_hibrido_20261201/`.
Foram 12 instâncias × três sementes × quatro tratamentos = 144 buscas no
experimento principal. Um controle ganancioso posterior acrescentou 36 buscas.
Todos os 180 certificados passaram pela validação independente de cobertura,
rota, durações, frota e makespan. A suíte do projeto passou com 18 testes C e
um teste de integração. Nenhuma busca do lote principal terminou pelo teto
de 30 s; não houve reparo regret-2 interrompido.

## Ablação principal

O gap é a média por execução de `100 × (makespan/UB_2025 − 1)`; menor é melhor.
Os tempos são medições de parede de execuções separadas na mesma máquina, com
calibração e SA, sujeitas a ruído e variação de carga.

| Tratamento | Gap médio | Tempo médio | Chamadas B&B final | Melhorias B&B final |
|---|---:|---:|---:|---:|
| SA | 5,8216% | 3,208 s | 0 | 0 |
| SA+B&B | 5,8216% | 3,311 s | 3 | 0 |
| SA+regret-2 | 4,1813% | 3,584 s | 0 | 0 |
| SA+regret-2+B&B | 4,1813% | 3,834 s | 1 | 0 |

Comparação primária, híbrido contra SA+B&B: **13 melhorias, 19 empates e
4 pioras** nos 36 pares instância × semente. A redução média do gap é de
**1,6403 ponto percentual**; a diferença média de makespan é −2,778 min.
Nos dois pares de tratamentos que diferem apenas pelo B&B final, todas as
36 comparações empataram. As trajetórias do SA foram conferidas por número de
avaliações, rota e sequência de clientes dos drones.

O B&B final dos drones explorou 10.537 nós em três chamadas no SA+B&B e um nó
em uma chamada no híbrido. Seu tempo direto somado foi, respectivamente,
22,46 ms e 0,030 ms. Ele não melhorou o makespan desta amostra. Como quase
sempre não foi acionado, as diferenças de **tempo total** entre tratamentos
com/sem B&B são principalmente ruído de execuções separadas e não devem ser
atribuídas ao algoritmo exato. O B&B é um refinamento condicional do método,
sem ganho empírico de qualidade demonstrado neste lote.

Esta conclusão é específica desta ablação. Em outro protocolo, o B&B final
reduziu um makespan de 69 para 68 e o B&B imediato reduziu 21 candidatas.
Ver a [auditoria dos mecanismos de B&B](ANALISE_BB_MAKESPAN.md).

Como conferência de estabilidade, os 72 makespans dos tratamentos SA+B&B e
híbrido coincidiram com os pares correspondentes do experimento histórico de
regret-2, apesar das otimizações recentes do código e da nova medição de tempo.

## Controle ganancioso suplementar

O controle com a mesma remoção parcial e reparo ganancioso, B&B final ligado,
foi adicionado depois da análise principal e executado com o mesmo binário.
Seu gap médio foi **4,3991%**. O híbrido com regret-2 teve **8 melhorias,
24 empates e 4 pioras** contra esse controle; a diferença média de makespan
foi −0,389 min. Logo, parte substancial do ganho frente ao SA básico vem da
remoção/reinserção, enquanto o efeito adicional da prioridade regret-2 é
menor e heterogêneo.

## Sensibilidade e limites

Agrupando as três sementes por instância, o híbrido foi melhor em cinco
instâncias, empatou em seis e piorou em uma. A instância `200-r-e` teve
diferença média de −13,5 pontos percentuais de gap e influencia fortemente a
média total. Sem ela, o ganho médio de gap permanece em **0,5621 ponto
percentual**. O intervalo percentil de 95% de bootstrap por instância, com
20.000 reamostragens e semente fixa, foi [−4,052; −0,093] pontos percentuais
para híbrido menos SA+B&B. Esse intervalo descreve a sensibilidade da amostra;
as instâncias foram selecionadas para o estudo e três sementes não estabelecem
superioridade geral.

As UBs de 2025 são referências arquivadas, não ótimos provados em todos os
casos. O B&B final otimiza somente as quantidades dos drones para uma atribuição
e ordem de missões fixas, não certifica o ótimo global do PDSTSP-C. O artigo
deve descrever a contribuição como **heurística híbrida com refinamento exato
condicional** e atribuir os ganhos observados principalmente ao componente de
remoção/reinserção. Não afirmar que o B&B melhorou os resultados desta amostra.

## Arquivos para auditoria

- `resultados/experimento_artigo_hibrido_20261201/execucoes.jsonl`: 144
  certificados com rotas, missões, trilhas e contadores.
- `resultados/experimento_artigo_hibrido_20261201/controle_greedy.jsonl`: 36
  certificados do controle suplementar.
- `resultados/experimento_artigo_hibrido_20261201/resumo.json`,
  `resumo_controle_greedy.json` e `analise_sensibilidade.json`: agregações.
- `resultados/experimento_artigo_hibrido_20261201/proveniencia.json` e
  `protocolo_previo.md`: hashes, ambiente e protocolo anterior à execução.

Reproduzir as agregações com `python tests/analisar_artigo.py`. Para repetir
as buscas, utilizar os comandos do protocolo em uma cópia do projeto ou outro
diretório de saída, preservando os dados originais.
