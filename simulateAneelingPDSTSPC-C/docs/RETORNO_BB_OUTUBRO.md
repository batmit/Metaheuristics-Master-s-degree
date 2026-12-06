# Retorno do B&B periódico da elite

Concluído em 02/12/2026. O código ativo voltou a usar o **mecanismo de outubro**:
após cinco níveis de temperatura sem melhora global, sorteia uma solução da
elite cujo gargalo são os drones e refina as quantidades das missões por B&B,
com até 10 mil nós e histórico dos subproblemas. Uma melhora do melhor global
passa a ser o estado corrente do SA. O B&B final está desligado no perfil
padrão. O reparo regret-2 e os demais recursos do código atual foram mantidos;
portanto, esta versão não é o binário integral de outubro.

## Interferência encontrada e corrigida

A primeira integração reutilizava o contador de estagnação dos macromovimentos
para acionar o B&B e o zerava após cada gatilho. Isso suprimiu todos os
macromovimentos no tratamento: 0 contra 18.361 no controle. Na execução
isolada de 24 pares, esse perfil venceu 1, empatou 11 e perdeu 12, embora
tivesse 29 melhoras globais diretas via B&B. Os dados foram preservados em
`resultados/experimento_bb_outubro_20261201/*_contador_compartilhado.*`.

O código agora usa um contador próprio para o B&B. O contador geral só é
zerado quando o melhor makespan global realmente melhora. Assim, o B&B
periódico não desliga os macromovimentos nem adia a parada por estagnação.
Essa é uma adaptação necessária para conviver com a busca atual; difere do
acoplamento dos contadores na fonte antiga.

## Protocolo da ablação corrigida

Foram usadas as 12 instâncias do protocolo do artigo, sementes 11 e 29,
regret-2 ligado e B&B final desligado. Em cada bloco instância × semente,
somente o B&B periódico foi alternado. A ordem dos tratamentos foi alternada
entre blocos, sem processos concorrentes. Cada execução teve teto de 30 s,
incluindo calibração; a parada natural pôde ocorrer antes. Os 48 certificados
foram validados contra as entradas oficiais, incluindo cobertura, rota,
duração das missões, capacidade simultânea e makespan; a trilha do melhor foi
verificada como monótona. Nenhuma busca atingiu o teto de 30 s.

## Resultado

| Medida | Sem B&B periódico | Com B&B periódico |
|---|---:|---:|
| Gap médio para a referência local de 2025 | 4,162% | **3,743%** |
| Makespan médio | 128,500 min | 127,708 min |
| Tempo médio da execução | 2,384 s | 2,485 s |
| Avaliações médias do SA | 413.953 | 402.698 |
| Macromovimentos no lote | 18.361 | 17.752 |
| Chamadas efetivas de B&B | 0 | 694 |
| Nós explorados | 0 | 5.175.523 |
| Melhoras diretas do melhor global via B&B | 0 | 29 |
| Tempo acumulado dentro do B&B | 0 | 3,066 s |

Resultado pareado: **4 melhores, 18 iguais e 2 piores** com B&B. A redução
do gap médio é 0,419 ponto percentual. O tempo médio cresceu 0,101 s, cerca
de 4,3% nesta medição. Os 29 eventos de melhora global durante as buscas não equivalem a
29 vitórias finais; o B&B também altera a trajetória estocástica posterior.

| Instância × semente | Sem B&B | Com B&B | Diferença |
|---|---:|---:|---:|
| `105-rc-e` × 11 | 120 | 116 | −4 |
| `126-r-c` × 11 | 156 | 160 | +4 |
| `126-r-c` × 29 | 156 | 160 | +4 |
| `165-r-c` × 29 | 168 | 164 | −4 |
| `181-r-e` × 29 | 232 | 225 | −7 |
| `200-r-e` × 11 | 224 | 212 | −12 |

Os 18 pares restantes empataram. Em `105-rc-e` × 11, `181-r-e` × 29 e
`200-r-e` × 11, houve vitória final sem redução direta do melhor global na
chamada de B&B; a mudança ocorreu na busca subsequente. Em `126-r-c`, houve
uma melhora direta do B&B em cada semente, mas o resultado final ficou 4 min
pior do que o controle. Isso mostra por que eventos internos e benefício final
precisam ser relatados separadamente.

O histórico não produziu reutilizações neste lote. O contador de 3.714
gatilhos inclui ocasiões sem elite elegível; 694 abriram o B&B. A amostra de
duas sementes por instância é exploratória e não sustenta afirmação de ganho
estatístico geral. Ela sustenta que o mecanismo voltou a funcionar e que, com
os contadores separados, o desempenho final foi ligeiramente melhor nesta
amostra. A ablação anterior do artigo testava B&B **final**; seus resultados
continuam válidos para aquele tratamento, não para o mecanismo periódico.

## Reproduzir

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_outubro.exe
python tests/experimento_bb_outubro.py
python tests/executar.py
```

Dados brutos, resumo e hashes estão em
`resultados/experimento_bb_outubro_20261201/`. O oitavo argumento do runner
`benchmark_perturbacao` controla o B&B periódico, após modo, flag de
macromovimentos/retomadas e flag de B&B final. O ensaio usou `8 0 0 0/1`.
