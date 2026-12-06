# Ablação fatorial do perfil atual — 02/12/2026

## Protocolo executado

Foram usadas todas as 60 instâncias do conjunto local, cinco sementes pareadas
(11, 29, 47, 71, 101) e quatro tratamentos: regret-2 desligado/ligado × B&B
periódico desligado/ligado. O B&B final ficou desligado em todos. São 300 blocos
instância × semente e 1.200 buscas, executadas sequencialmente com ordem dos
tratamentos rotativa. Cada busca teve teto de 30 segundos de parede, incluindo
calibração, com parada natural permitida. Nenhuma atingiu o teto.

O executável foi compilado do código atual com GCC 10.3.0, C11, `-O2`,
`-Wall -Wextra -pedantic`. Cada certificado passou pela verificação independente
de cobertura, rota do caminhão, duração e capacidade das missões, makespan e
monotonicidade da trilha do melhor valor. Os hashes do executável, das fontes e
das entradas estão em `resultados/experimento_fatorial_atual_20261202/proveniencia.json`.
O arquivo bruto é `execucoes.jsonl` e a análise reproduzível é
`tests/analisar_fatorial_atual.py`.

## Resultados das quatro células

O gap abaixo é relativo ao limite superior arquivado de 2025, **não** uma
lacuna de otimalidade.

| Regret-2 | B&B periódico | Gap médio (%) | Makespan médio (min) | Tempo médio (s) | Chamadas B&B | Melhoras globais diretas |
|---|---|---:|---:|---:|---:|---:|
| Não | Não | 2,2154 | 104,267 | 2,023 | 0 | 0 |
| Não | Sim | 2,2989 | 104,330 | 2,252 | 7.580 | 273 |
| Sim | Não | 2,0567 | 104,020 | 2,073 | 0 | 0 |
| Sim | Sim | **1,8931** | **103,763** | 2,238 | 7.544 | 262 |

As médias dos 300 pares por célula atribuem o mesmo peso a cada uma das 60
instâncias, pois há cinco sementes para todas. Diferenças negativas são
favoráveis ao componente acrescentado.

| Contraste | Diferença de gap (p.p.) | Intervalo 95% por instância (p.p.) | Diferença de makespan (min) | Vitórias/empates/derrotas em 300 pares |
|---|---:|---:|---:|---:|
| Regret-2 sem B&B | −0,1587 | [−0,4989; +0,1252] | −0,247 | 43/223/34 |
| Regret-2 com B&B | −0,4058 | [−0,7905; −0,0813] | −0,567 | 53/213/34 |
| B&B sem regret-2 | +0,0835 | [−0,3397; +0,4782] | +0,063 | 39/218/43 |
| **B&B com regret-2** | **−0,1637** | **[−0,5143; +0,1805]** | **−0,257** | **44/219/37** |
| Interação B&B × regret-2 | −0,2471 | [−0,6954; +0,1662] | −0,320 | — |

O intervalo é o percentil de 20.000 reamostragens das **60 instâncias** com
semente fixa; dentro de cada instância as cinco sementes são agregadas primeiro.
Ele descreve a sensibilidade ao conjunto de instâncias e não é uma prova de
generalização para outra população de problemas.

## O que mudou em relação ao ensaio de 12 instâncias

O subconjunto antigo com sementes 11 e 29 foi reproduzido exatamente:
4 vitórias, 18 empates e 2 derrotas para o B&B com regret-2, com diferença
média de −0,792 minuto. Com cinco sementes, o mesmo subconjunto de 12 instâncias
tem diferença média de −0,733 ponto percentual de gap. Nas **outras 48**,
o efeito médio é apenas −0,021 ponto percentual; nas 60, −0,164.

No perfil com regret-2, o B&B melhora a média nas 30 instâncias com mais de
30 clientes (−0,482 p.p.), mas a piora nas 30 de até 30 clientes (+0,155 p.p.).
Há 16 instâncias com melhora média de makespan, 27 empatadas e 17 com piora.
Os casos `173-rc-c` (−4,31 p.p.), `50-r-e` (−3,45) e `200-r-e` (−3,20)
ajudam a média; `173-r-c` (+4,00), `103-rc-c` (+3,67) e `126-r-c` (+2,11)
a prejudicam. Retirar uma instância de cada vez mantém o efeito médio do B&B
com regret-2 entre −0,234 e −0,093 p.p.; entretanto, o intervalo por
reamostragem inclui zero.

As 262 melhoras diretas do melhor global dentro do B&B não são equivalentes
a 262 vitórias finais: o refinamento altera a trajetória estocástica posterior.
O tempo médio sobe de 2,073 para 2,238 s no perfil com regret-2, diferença
de 0,165 s (aproximadamente 7,9% nesta medição).

## Conclusão para o artigo

O B&B periódico funciona e pode melhorar o makespan, mas o ganho médio final
no conjunto completo é pequeno, heterogêneo e sensível à instância. Os dados
**não sustentam afirmar superioridade geral** do B&B periódico. A interação
com regret-2 tem sinal favorável nesta amostra, porém seu intervalo também
inclui zero. O artigo deve substituir a conclusão baseada apenas nos 12 casos
pela análise fatorial completa e apresentar o subconjunto antigo como estudo
piloto reproduzido.

## Reproduzir

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_fatorial_atual.exe
python tests/experimento_fatorial_atual.py
python tests/analisar_fatorial_atual.py
```

O runner preserva um lote existente: para nova repetição, usar uma cópia do
projeto ou alterar explicitamente o diretório de saída, sem apagar os dados
originais.
