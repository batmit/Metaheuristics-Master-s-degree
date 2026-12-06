# Inserção ampliada nas missões dos drones

## Variante

O modo experimental 11 parte do reparo regret-2 atual. Mantém a seleção de
clientes para remoção, mas limita cada destruição a cinco clientes. Para cada
cliente pendente, avalia sua inserção no caminhão e testa **todos os slots da
sequência de missões dos drones**, em todas as quantidades viáveis. Continua
usando o mesmo escalonador e o objetivo makespan completo. O prazo cooperativo
de cada ativação limita a enumeração; uma reconstrução interrompida não publica
uma solução parcial.

O perfil padrão permanece no modo 8. O modo 11 testa a sugestão de enumeração
exaustiva para um reparo pequeno; não altera os slots do reparo padrão.

## Protocolo

Comparamos modo 8 com modo 11 em oito instâncias difíceis, sementes 11, 29 e
47: 24 pares, ordem alternada, mesmas condições de SA, até duas ativações,
orçamento de um segundo por ativação e teto total de 30 segundos. Todas as
soluções foram verificadas independentemente. Fontes, parâmetros e hashes
estão em `resultados/experimento_insercao_expandida_20261127/proveniencia.json`.

## Resultados

| Variante | Gap médio | Gap mediano | Tempo médio | Avaliações de reparo médias | Gap zero |
|---|---:|---:|---:|---:|---:|
| Regret-2 atual, modo 8 | 5,496% | 3,571% | 6,96 s | 2.470 | 1/24 |
| Inserção ampliada, modo 11 | 5,327% | 3,571% | 6,95 s | 5.791 | 0/24 |

O modo 11 venceu 5 pares, empatou 11 e perdeu 8. A redução média foi de
0,169 ponto percentual, aproximadamente 3,1% do gap médio da base. As maiores
melhorias médias apareceram em `144-rc-c` (13,98% para 9,68%) e `200-r-e`
(10,67% para 9,33%). Houve regressões em `99-rc-c`, `126-r-c` e `187-rc-e`.
Em `24-rc-c`, o controle atingiu gap zero uma vez; o modo 11 não atingiu.

A enumeração fez 2,34 vezes mais avaliações de reparo em média, mas o tempo
médio observado ficou praticamente igual nesta amostra. O maior custo cresce
com o número de missões existentes e quantidades viáveis; instâncias e
trajetórias diferentes podem atingir o orçamento do reparo com maior frequência.

O sinal médio é favorável, mas pequeno e inconsistente em somente três sementes
por instância. Mantemos o modo 11 experimental e o modo 8 como padrão. Uma
continuação natural é avaliar uma lista de candidatos perto das missões que
terminam por último, em vez de enumerar todos os slots, e comparar com mais
sementes nas instâncias `144-rc-c` e `200-r-e`.

## Reproduzir

```powershell
python tests/comparar_insercao_expandida.py
python tests/executar.py
```
