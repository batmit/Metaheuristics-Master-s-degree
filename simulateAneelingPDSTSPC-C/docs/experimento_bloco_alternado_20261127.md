# Regret-2 alternado com reparo do bloco crítico — 27/11/2026

## Pergunta e implementação

Testamos se alternar a remoção e reinserção regret-2 (modo 8) com a
reconstrução do bloco crítico das missões drone (modo 9) reduz gaps em relação
ao regret-2 usado atualmente. O modo experimental 12 alterna as escolhas por
ativação. Se os drones não forem o gargalo, ou houver menos de duas missões
drone, a escolha correspondente usa regret-2. O perfil padrão continua no
modo 8.

## Protocolo

Foram comparados modo 8 e modo 12 em oito instâncias difíceis e sementes 11,
29 e 47 (24 pares). Os tratamentos compartilharam o perfil, gatilhos, até duas
ativações, orçamento de até um segundo por ativação e limite total de 30 s.
A ordem foi alternada entre pares e todas as soluções finais foram validadas
independentemente. Os arquivos de proveniência registram hashes das fontes e
do binário. O modo 8 não escolhe operadores alternados, então seus contadores
de seleção ficam zerados.

## Resultado agregado

| Variante | Gap médio | Gap mediano | Tempo médio | Gaps zero |
|---|---:|---:|---:|---:|
| Modo 8 — regret-2 | 5,496% | 3,571% | 6,24 s | 1/24 |
| Modo 12 — alternado | 5,674% | 3,913% | 6,71 s | 0/24 |

Nos 24 pares, o modo 12 venceu 2, empatou 18 e perdeu 4. A diferença no gap
médio foi de +0,178 ponto percentual para o modo alternado. O tempo médio
aumentou 0,46 s. O reparo do bloco crítico foi escolhido em 11 dos 48 gatilhos
do modo 12; nos outros 37, a solução não permitiu essa escolha e foi usado
regret-2.

| Instância | Gap médio modo 8 | Gap médio modo 12 | Melhor makespan modo 8 | Melhor makespan modo 12 |
|---|---:|---:|---:|---:|
| 24-rc-c | 1,905% | 2,857% | 70 | 72 |
| 67-c-c | 2,703% | 2,703% | 76 | 76 |
| 99-rc-c | 2,357% | 2,357% | 100 | 100 |
| 105-rc-e | 4,762% | 4,762% | 116 | 116 |
| 126-r-c | 2,632% | 3,509% | 156 | 156 |
| 144-rc-c | 13,978% | 12,903% | 140 | 132 |
| 187-rc-e | 4,965% | 4,965% | 196 | 196 |
| 200-r-e | 10,667% | 11,333% | 220 | 220 |

## Conclusão

Esta amostra não mostra melhora agregada com a alternância. Houve melhora
clara em 144-rc-c, mas piora em 24-rc-c, 126-r-c e 200-r-e; nas demais, os
gaps médios empataram. O bloco crítico só foi usado em cerca de 23% dos
gatilhos, pois o caminhão era o gargalo na maior parte das ativações. Portanto,
mantemos o modo 12 como variante experimental e o modo 8 como padrão. Três
sementes por instância são evidência limitada e não sustentam uma conclusão
geral de superioridade.

## Artefatos

`resultados/experimento_bloco_alternado_20261127/` contém os 48 resultados
brutos, CSV, resumo JSON, proveniência e hash do executável. O runner é
`tests/comparar_bloco_alternado.py`.
