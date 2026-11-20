# Perturbacao entre caminhao e drones: makespan e custo computacional

## Operador testado

Adaptacao da proposta de remocao/reinsercao direcionada, inspirada no
[Ruin-and-Recreate de Nguyen e Ha (2023)](https://doi.org/10.1287/trsc.2022.1192).
Nao e uma reproducao integral da heuristica do artigo.

1. Sorteia alvo de 2 a 4 clientes do caminhao elegiveis para drones.
2. Seleciona locais inteiros. Com 80% de probabilidade prioriza o maior ganho
   marginal real de retirada na rota; com 20%, sorteia um local elegivel.
   Recalcula o ganho depois de cada grupo escolhido. Um grupo de clientes
   na mesma coordenada e transferido inteiro, podendo exceder quatro clientes.
   Um local com alguma entrega inelegivel nao e removido parcialmente.
3. Remove os selecionados e os reinsere nos drones em ordem aleatoria.
   Para cada cliente, testa todas as posicoes da sequencia e todas as quantidades
   k com tempo oficial viavel. Reconstroi o cronograma e minimiza o makespan
   da atribuicao parcial; desempata pela soma dos tempos e por sorteio.
   E uma construcao sequencial com busca exaustiva local de insercao, nao uma
   enumeracao conjunta de todas as ordens/configuracoes do grupo.
4. Compara dois cenarios completos: sem retorno; e com retorno de um cliente
   originalmente dos drones para o caminhao. O candidato a retorno e escolhido
   pela carga efetiva de drones liberada dividida por 1 + custo de insercao
   no caminhao. Retorna no maximo um cliente; nao enumera todos os retornos.
   A escolha entre os cenarios usa makespan real e, no empate, soma de tempos.
5. Faz ate dois passes de 2-opt na rota resultante e valida a cobertura completa.

O tempo da operacao e limitado a 1 s por gatilho, compartilhado entre ate tres
tentativas de grupo e limitado pelo prazo restante do SA. O prazo e cooperativo:
uma avaliacao em andamento pode terminar depois dele. Apenas candidatos completos
sao publicados. Se houver interrupcao, preserva o melhor cenario completo ja
avaliado; se nenhum estiver pronto, devolve a entrada intacta.

## Integracao ao SA e tratamentos

Mesmo gatilho do experimento double-bridge: caminhao estritamente dominante na
melhor solucao, 20 niveis sem melhora global, temperatura <= 15% de T0 e no
maximo duas tentativas de perturbacao por busca. Cada gatilho permite ate tres
propostas, sob o mesmo prazo de 1 s. A solucao corrente so e substituida quando
a atribuicao muda e o makespan fica ate 10% acima da elite. A elite, o relogio
e o criterio global de estagnacao nao sao reiniciados por pioras. Nao ha
reaquecimento adicional.

Quatro tratamentos no mesmo binario:

- Base: perfil atual, sem kicks adicionais.
- Double-bridge: operador anterior sem reaquecimento.
- Troca entre recursos: novo operador descrito acima.
- Combinado: troca entre recursos seguida de double-bridge e reparo 2-opt.
  Se restarem menos de oito clientes no caminhao, somente a troca e aplicada,
  pois o double-bridge nao admite esse tamanho. Contagem separada registra
  quantas combinacoes foram efetivamente aplicadas.

A troca entre recursos exige pelo menos dois clientes no caminhao; o
double-bridge exige oito. Os macros de troca/reconstrucao e as retomadas
originais da base permanecem iguais em todos os tratamentos. Portanto, a base
ja pode transferir clientes: medimos o ganho incremental do novo kick direcionado.
O B&B periodico permanece desligado e o B&B final de drones da base e mantido.

## Protocolo e verificacoes

12 instancias e sementes 11, 29 e 47: `18-r-e`, `24-rc-c`, `30-c-c`, `67-c-c`,
`99-rc-c`, `105-rc-e`, `126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`, `181-r-e`,
`200-r-e`. Quatro tratamentos por par, total de 144 buscas e 36 comparacoes
pareadas por par de tratamentos. Teto igual de 30 s, incluindo calibracao,
preservando a parada natural. Ordem sequencial, rotativa e reversa balanceada.
Os tempos medidos excluem carregamento/construcao inicial e escrita dos JSONs.

Medimos makespan, gap a UB2025, tempo total, tempo direto dos kicks, propostas
SA, avaliacoes de insercao, transferencias nos dois sentidos, maior grupo,
interrupcoes e cobertura efetiva do mecanismo. As contagens de transferencias
registram os kicks aceitos; avaliacoes de reparo incluem propostas rejeitadas.

Cada solucao final e validada por Python independentemente: cobertura unica,
rota Manhattan, duracoes oficiais, sincronizacao/capacidade e makespan.
Cada trilha verifica elite nao crescente e limite de tentativas. O teste C
especifico verifica transferencias reais, compensacao, grupos completos inclusive
com seis clientes, elegibilidade, prazo, preservacao da entrada e integracao
dos modos 3 e 4.

Sementes pareadas nao implicam trajetorias iguais. Tentativas rejeitadas tambem
consomem sorteios, podendo alterar o caminho posterior mesmo sem kick aceito.
Os resultados sao exploratorios, com tres sementes por instancia; nao provam
superioridade estatistica nem eficiencia em hardware da literatura. O tempo
total inclui tanto o custo direto do operador quanto a busca posterior, que
pode durar mais ou menos por mudancas no resfriamento/estagnacao e nas melhorias.

## Reproducao

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_troca_recursos.exe
python tests/comparar_troca_recursos.py
python tests/executar.py
```

`ParametrosSA.perturbacaoCaminhao`: 0 desliga, 1 double-bridge, 2 double-bridge
reaquecido (experimento anterior), 3 troca entre recursos, 4 combinado. A nova
opcao e experimental e o perfil padrao continua em zero. Os fontes modificados
sao `SA.c`, `SA.h`, `cv.c`, `cv.h`, alem do runner e testes.

Dados, certificados, trilhas, fontes exatos e hashes ficam em
`resultados/experimento_troca_recursos_20261119/`. Recordes de producao e
experimentos anteriores permanecem preservados.

## Anomalia temporal e repeticao

Na primeira passagem, double-bridge em `165-r-c`, semente 11, registrou
178.075448 s apesar do teto de 30 s e terminou por tempo com makespan 172.
A causa nao foi determinada. Nenhuma outra busca da passagem apresentou
excesso acima de 31 s. Esse registro nao foi tratado como custo tipico.

Repetimos os quatro tratamentos dessa quadra, independentemente de qualidade,
preservando todos os dados iniciais em `primeira_passagem/`. Na repeticao,
double-bridge terminou em 4.3519998 s (4.3812719 s medidos pelo processo Python),
sem atingir o prazo, com makespan 160. O excesso nao se reproduziu. Os tempos
dos outros tratamentos repetidos ficaram entre 4.43 e 5.10 s. A tabela principal
usa a quadra repetida inteira; nao seleciona individualmente a melhor tentativa.

Ha 144 resultados no comparativo e quatro buscas adicionais de repeticao,
totalizando 148 solucoes validadas. `diagnostico_repeticao.json` registra o antes
e depois. `tests/repetir_anomalias_troca_recursos.py` documenta o criterio e a
substituicao. Nao se atribui conclusivamente o excesso a pausa externa ou a
qualquer componente especifico do algoritmo.

## Resultados principais

36 pares por comparacao. Menor gap/makespan e melhor. Gap medio aritmetico:
100*(makespan/UB2025-1), sem ponderacao pelo tamanho da instancia.

| Tratamento | Melhor / igual / pior que a base | Gap medio | Tempo medio | Propostas medias |
|---|---|---:|---:|---:|
| Base | - | 5.8216% | 2.6137 s | 408030 |
| Double-bridge | 7 / 24 / 5 | 5.4668% | 2.5702 s | 409905 |
| Troca entre recursos | 9 / 23 / 4 | 4.9466% | 2.7570 s | 407279 |
| Troca + double-bridge | 6 / 24 / 6 | 5.7910% | 2.7162 s | 407546 |

A troca sozinha venceu o double-bridge em oito pares, empatou em 23 e perdeu
em cinco. O combinado venceu a troca sozinha em tres, empatou em 23 e perdeu
em dez. A combinacao nao foi vantajosa no agregado desta amostra.

O tempo medio da troca foi 5.48% maior que o da base; a mediana da razao
pareada de tempo foi 1.02155 (+2.15%). Para o combinado, a mediana foi 1.02005
(+2.00%). Para double-bridge, foi 0.99147. Diferencas pequenas de velocidade
nao devem ser generalizadas com apenas tres sementes e ruido de maquina local.

### Custo direto e transferencias

Totais das 36 execucoes por tratamento. Contagens de clientes sao eventos de
transferencia em kicks aceitos, nao clientes distintos entre todas as buscas.

| Medida | Troca | Combinado |
|---|---:|---:|
| Buscas com troca efetivamente aceita | 27/36 | 29/36 |
| Kicks entre recursos aceitos | 50 | 53 |
| Clientes caminhao -> drones | 192 | 189 |
| Clientes drones -> caminhao | 48 | 51 |
| Maior grupo transferido | 12 | 9 |
| Candidatas de insercao avaliadas | 171137 | 148796 |
| Reparos interrompidos pelo prazo | 0 | 0 |
| Tempo direto total nos kicks | 0.56684 s | 0.62535 s |
| Fracao do tempo total nos kicks | 0.5711% | 0.6395% |

O custo direto medio por busca foi 15.75 ms na troca e 17.37 ms no combinado.
O maior grupo acima de quatro decorre da regra de preservar a coordenada
inteira, explicitada na proposta e no protocolo. No combinado, o double-bridge
foi executado em 52 dos 53 kicks aceitos; uma rota ficou abaixo do tamanho
minimo. Essa contagem registra a chamada, nao garante que o reparo 2-opt nao
tenha desfeito a mudanca adicional de ordem.

O limite de 1 s nao interrompeu nenhum reparo no comparativo corrigido. O
tempo adicional total do SA nao e apenas o tempo direto do operador: sorteios,
trajetorias, quantidade de niveis e criterios de estagnacao tambem mudam.

### Exemplos de makespan (minutos)

| Instancia / semente | Base | Double-bridge | Troca | Combinado |
|---|---:|---:|---:|---:|
| 99-rc-c / 29 | 101 | 104 | 100 | 104 |
| 105-rc-e / 29 | 120 | 120 | 116 | 116 |
| 126-r-c / 47 | 160 | 160 | 164 | 164 |
| 144-rc-c / 11 | 144 | 144 | 128 | 140 |
| 165-r-c / 29 | 168 | 168 | 164 | 164 |
| 181-r-e / 11 | 228 | 224 | 232 | 224 |
| 200-r-e / 47 | 224 | 228 | 220 | 224 |

As solucoes sao novas buscas, nao os melhores historicos acumulados. Atingir
128 em `144-rc-c` repete um valor observado no experimento anterior; a referencia
de 2025 e 124, portanto nao e um novo recorde da literatura.

## Avaliacao da preservacao e decisao

As 144 trilhas principais e as quatro repeticoes tiveram elite monotona,
resultados finais viaveis e nenhum reaquecimento adicional. No comparativo
corrigido, todas as buscas terminaram naturalmente, antes do teto de 30 s, com
temperatura abaixo de 15% de T0. Isso preserva operacionalmente a elite e o
retorno a intensificacao; nao prova convergencia global nem garante vencer a base.

A troca dirigida entre recursos foi a opcao mais promissora desta amostra:
menor gap medio, nove vitorias contra quatro derrotas e custo direto baixo,
com pequeno aumento de tempo total. Combinar com double-bridge nao trouxe
vantagem agregada. Mais sementes e comparacoes sob trabalho/tempo estritamente
iguais ainda sao necessarias antes de adotar como perfil padrao. A funcionalidade
permanece experimental e desativada por padrao.

Ao final, os 16 testes C e o teste de integracao passaram. O runner e os
testes novos compilaram sem avisos. Os hashes dos fontes e das entradas foram
conferidos e as testemunhas finais continuam disponiveis para reproducao.
