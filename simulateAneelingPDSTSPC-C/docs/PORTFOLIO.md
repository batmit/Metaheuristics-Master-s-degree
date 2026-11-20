# Entregas com caminhão e drones coletivos

## Objetivo

Implementar e avaliar uma metaheurística em C para o PDSTSP-C: um caminhão e
drones idênticos atendem clientes em paralelo. Uma missão pode precisar de
vários drones simultaneamente. Minimiza-se o maior tempo de conclusão entre
o caminhão e a programação dos drones.

O desafio é conjunto: encurtar a rota do caminhão pode sobrecarregar os
drones; reduzir a duração de uma missão com mais drones pode atrasar outras.
É necessário decidir atribuição, sequência de visitas, prioridade das
missões e quantidade de drones por missão.

## Implementação

O projeto usa C11, alocação explícita de memória, matrizes oficiais de tempos,
avaliação incremental e caches de cronograma. O SA combina sete vizinhanças,
pesos adaptativos, diversidade de atribuições e macromovimentos.

O perfil atual incorpora remoção de 5–15% dos clientes e reparo regret-2
entre recursos. Em vez de inserir imediatamente o cliente mais barato,
prioriza quem perde mais ao ficar sem sua melhor alternativa. Recalcula as
opções a cada inserção e prioriza clientes com apenas um recurso viável.
O reparo compara classes de recurso; não é um regret-2 entre todos os slots.

O gatilho é condicionado à estagnação e à temperatura, com orçamento próprio,
preservação da melhor solução e continuidade do resfriamento. O B&B final
dos drones otimiza quantidades sob uma ordem fixa e a mesma regra de
inserção de intervalos usada pela heurística.

## Processo experimental

Além da solução final, o projeto registra os caminhos que não compensaram:

- B&B frequente consumiu grande parte do orçamento de busca.
- B&B somente no caminhão gargalo reduziu chamadas, mas não justificou seu custo.
- B&B ao final do SA não melhorou as rotas da amostra daquele experimento.
- Double-bridge foi mais promissor sem reaquecimento adicional.
- Remoção/regret-2 melhorou a qualidade agregada frente à base anterior.
- Reorganização de blocos dos drones foi barata, mas perdeu para regret-2
  na média; pode ser objeto de uma futura combinação, ainda não avaliada.

Cada conclusão está vinculada ao seu protocolo. Resultados de lotes com
orçamentos e controles diferentes não são um ranking único de operadores.
[Índice completo e evidências](EXPERIMENTOS.md).

## Evidência principal

A comparação mais recente tem 12 instâncias, três sementes pareadas e três
tratamentos, totalizando 108 buscas. Mantém os mecanismos antigos e um teto
comum de 30 s, sem obrigar cada busca a esgotá-lo. Alterna a ordem das variantes.

| Variante | Gap médio | Tempo médio | Pares contra a base: melhor/igual/pior |
|---|---:|---:|---:|
| Base anterior | 5,82% | 3,317 s | — |
| Remoção/regret-2 | 4,18% | 3,694 s | 13 / 19 / 4 |
| Bloco crítico dos drones | 4,51% | 3,410 s | 7 / 26 / 3 |

O regret-2 reduz o gap médio em 1,64 ponto percentual. Seu custo direto no
mesmo lote é 9,64 ms por busca, mas o tempo total também depende da trajetória
e da parada do SA. Não se deve confundir custo direto com variação total.

O benchmark completo contém 60 instâncias; esta comparação usa um subconjunto
de 12. Os certificados são verificados por um avaliador Python independente:
cobertura exata, tempos, capacidade simultânea, rota e makespan. Fontes,
sementes, trilhas e hashes ficam arquivados com os resultados.

## Demonstração sugerida

1. Apresentar a decisão de atender um cliente por caminhão ou por drones.
2. Mostrar a fórmula min-max e por que melhorar um recurso isolado pode não ajudar.
3. Percorrer `main.h`, a configuração em `SA.c` e os contratos em `cv.h`.
4. Executar `python tests/executar.py` e mostrar os certificados de um experimento.
5. Explicar a comparação acima e uma tentativa descartada pelo custo computacional.
6. Mostrar a compilação e o lote das 60 instâncias, distinguindo o resultado
   da rodada dos recordes acumulados no CSV.

## Limites e próximos passos

Os resultados não provam uma resolução geral do PDSTSP-C nem superioridade
sobre as melhores heurísticas publicadas sob orçamento equivalente. Os
recordes históricos acumulam execuções e não medem exclusivamente o perfil
atual. O B&B dos drones não enumera todas as ordens; o B&B do caminhão trata
um conjunto fixo de clientes e permanece experimental.

Os próximos estudos naturais são mais sementes e instâncias para o perfil
adotado, comparação de literatura com orçamento equivalente e combinação
controlada de regret-2 com blocos dos drones.

## Competências demonstradas

Modelagem combinatória, implementação em C, gerenciamento de memória,
avaliação incremental, metaheurísticas, limites inferiores, desenho de
experimentos, validação independente e comunicação de resultados negativos
e positivos com limites explícitos.
