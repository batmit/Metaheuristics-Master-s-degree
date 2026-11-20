# Perturbacao apenas caminhao -> drones e momento do B&B dos drones

## O que significa unidirecional

O kick transfere somente clientes do caminhao para os drones. Clientes ja
atribuidos aos drones nunca voltam ao caminhao por esse operador. Desativa-se
o cenario compensatorio do experimento anterior. O alvo continua sendo 2 a 4
clientes, com preservacao de grupos inteiros de coordenadas, que podem exceder
quatro. Todas as posicoes e quantidades viaveis sao avaliadas na reinsercao
construtiva, por makespan; segue-se reparo 2-opt do caminhao.

Para que nao existam outros kicks bidirecionais nas variantes novas,
`trocasSimultaneas`, `reconstrucaoParcial` e as retomadas antigas sao desligadas.
As vizinhancas normais do SA continuam bidirecionais, inclusive a possibilidade
de mover um cliente dos drones ao caminhao em um passo normal. A restricao e
das perturbacoes, nao de todo o espaco de busca. Sao mantidos os pesos
adaptativos e os movimentos de grupo da vizinhanca normal.

## Quatro tratamentos

0. Base original: perfil de producao, sem kick experimental.
1. Controle: mesmo SA, sem os macros e retomadas antigos e sem kick novo.
2. C->D + BB somente existente: controle com kick unidirecional; nao acrescenta
   BB imediatamente depois do kick.
3. C->D + BB imediato: mesmo kick, seguido de B&B dos drones na candidata,
   antes do filtro de aceitacao da perturbacao.

O controle e necessario: comparar apenas com a base original confundiria o
efeito do novo kick com a retirada dos macros e retomadas.

"B&B existente" significa a chamada final que a base ja realiza: depois do SA,
na melhor solucao, apenas se os drones forem gargalo estrito e ainda houver
tempo disponivel. Ele continua habilitado nos quatro tratamentos. Nao ha B&B
periodico por contador de cinco propostas e nao ha B&B final de caminhao neste
experimento.

O B&B imediato recebe o cronograma recem-reconstruido e ajusta quantidades
de drones, mantendo fixa a ordem das missoes. Nao altera clientes entre recursos.
Usa ate 10000 nos e prazo de 20 ms, reduzido aos prazos restantes do kick e do
SA. A meta e igualar o tempo do caminhao: nao precisa provar o minimo isolado
dos drones para melhorar o makespan. Se os drones ja terminarem antes do
caminhao, a meta pode encerrar a chamada sem explorar nos.

O B&B imediato pode resgatar uma candidata antes que ela seja rejeitada pelo
limite de piora. Caso nao reste tempo para chama-lo, a candidata nao e aceita
como kick do tratamento 3. As contagens de B&B incluem candidatas posteriormente
rejeitadas; ganhos imediatos de makespan sao ganhos da candidata, nao provas
de ganhos do resultado final da execucao.

## Gatilho e orcamentos

Melhor solucao com caminhao estritamente dominante; pelo menos 20 niveis sem
melhora global; temperatura <= 15% de T0; pelo menos dois clientes no caminhao;
ate duas tentativas de kick por busca. Cada gatilho tenta ate tres grupos,
sob um prazo compartilhado de 1 s. A candidata deve mudar a atribuicao e ficar
ate 10% acima da elite. Nao ha reaquecimento adicional, reset do relogio ou
descarte da elite. Melhoras reais reiniciam o contador de estagnacao normalmente.

O tempo direto do kick inclui o B&B imediato, quando presente. O campo
`bb_pos_segundos` e uma parcela desse tempo e nao deve ser somado novamente.
A chamada final existente e medida separadamente e tambem esta no tempo total.
Os prazos sao cooperativos, podendo ter pequenos excessos por uma avaliacao
em andamento.

## Protocolo, reproducao e validacao

12 instancias x sementes 11, 29 e 47 x quatro tratamentos: 144 resultados
comparativos. Instancias: `18-r-e`, `24-rc-c`, `30-c-c`, `67-c-c`, `99-rc-c`,
`105-rc-e`, `126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`, `181-r-e`, `200-r-e`.
Teto igual de 30 s incluindo calibracao; parada natural preservada. Tratamentos
executados sequencialmente, em ordens rotativas/reversas balanceadas.
Tempos de parede excluem carga, construcao inicial e escrita dos certificados.
Um tempo de processo medido por Python tambem e registrado como diagnostico.

Os tres tratamentos controlados compartilham a configuracao de calibracao.
Desligar os macros muda tambem a caminhada usada para calibrar T0; isso reforca
a necessidade de comparar o B&B imediato com o controle e com a versao C->D
sem B&B imediato, em vez de atribuir toda diferenca a esse B&B.

O verificador independente confere cobertura, distancia Manhattan, matriz
oficial, duracoes, capacidade e makespan. Confere tambem elite monotona, ausencia
de transferencias D->C nos kicks, ausencia dos macros/retomadas antigos nos
tratamentos controlados e temperatura nao crescente nesses tratamentos.
Toda perturbacao aceita no tratamento 3 deve ter recebido o B&B imediato.
Os testes C verificam manutencao de todos os clientes originais dos drones,
ganho do B&B em um caso sintetico e integracao dos modos 5 e 6.

Politica temporal predefinida: qualquer tempo nativo acima de 31 s para teto
de 30 s leva a repetir a quadra inteira uma vez, preservando todas as tentativas.
Se persistir, o experimento para para investigacao. Isso nao seleciona resultados
pela qualidade. `tentativas.jsonl` conserva a passagem completa e
`execucoes.jsonl` os registros usados na comparacao.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_unidirecional.exe
python tests/comparar_unidirecional.py
python tests/executar.py
```

O runner aceita um argumento final opcional de controle: `1` desliga os macros
e retomadas. `ParametrosSA.perturbacaoCaminhao=5` habilita C->D; `6` acrescenta
o B&B imediato. O perfil padrao continua com zero. Fontes modificados:
`SA.c`, `SA.h`, `cv.c`, `cv.h`, runner e teste de recursos.

Resultados, fontes, certificados, trilhas e hashes:
`resultados/experimento_unidirecional_20261119/`. Experimentos anteriores e
recordes de producao sao preservados. Trata-se de um ensaio exploratorio com
tres sementes por instancia, sem demonstracao de superioridade estatistica.

## Resultados concluidos

144 buscas no comparativo e 144 tentativas totais: nenhuma repeticao temporal
foi necessaria. Todas as solucoes e trilhas foram validadas independentemente.

| Tratamento | Gap medio a UB2025 | Tempo medio | Propostas medias |
|---|---:|---:|---:|
| Base original | 5.8216% | 2.9833 s | 408030 |
| Controle sem macros/retomadas antigos | 22.5582% | 1.5959 s | 380833 |
| C->D, somente B&B existente | 11.0347% | 1.9628 s | 422722 |
| C->D e B&B imediato | 10.0237% | 1.9680 s | 428819 |

Gap e a media por execucao de 100*(makespan/UB2025-1). As duas variantes C->D
compartilham a mesma configuracao do controle. A comparacao com a base original
inclui o efeito de desligar os macros e retomadas; nao mede somente o kick.

### Comparacoes pareadas, 36 pares cada

| Comparacao | Melhor | Empate | Pior |
|---|---:|---:|---:|
| C->D somente B&B existente vs controle | 12 | 19 | 5 |
| C->D com BB imediato vs controle | 15 | 18 | 3 |
| BB imediato vs somente B&B existente | 8 | 24 | 4 |
| C->D somente B&B existente vs base original | 1 | 15 | 20 |
| C->D com BB imediato vs base original | 1 | 16 | 19 |

A variante imediata reduziu o gap medio em 1.0110 ponto percentual frente a
C->D sem BB imediato. O tempo medio aumentou 0.27% (aproximadamente 5.25 ms
por busca); a mediana da razao pareada de tempo foi 1.02341 (+2.34%). Essa
pequena diferenca de custo total deve ser interpretada com ruido de medicao
e diferencas na trajetoria/numero de propostas, nao como custo fixo universal.

### Chamadas e custo do B&B

| Medida | C->D somente existente | C->D com BB imediato |
|---|---:|---:|
| Buscas com kick efetivo | 35/36 | 36/36 |
| Kicks aceitos | 65 | 70 |
| Clientes C->D nos kicks | 290 | 291 |
| Clientes D->C nos kicks | 0 | 0 |
| Maior grupo transferido | 12 | 15 |
| Chamadas imediatas BB | 0 | 74 |
| Nos BB imediato | 0 | 56131 |
| Reducoes do tempo dos drones nas candidatas | 0 | 45 |
| Reducoes de makespan nas candidatas pelo BB | 0 | 21 |
| Tempo total do BB imediato | 0 | 0.027865 s |
| Chamadas finais ja existentes | 0 | 1 |
| Nos do BB final | 0 | 4290 |
| Melhorias de makespan pelo BB final | 0 | 1 |

O B&B imediato custou em media 0.774 ms por busca (0.0393% do tempo total da
variante). O tempo direto de todos os kicks, incluindo esse B&B, foi 0.157793 s
nas 36 buscas, ou 0.2227% do tempo total. Sem B&B imediato, os kicks custaram
0.140268 s (0.1985%). Nao se deve somar duas vezes o tempo do BB imediato.

Houve mais chamadas do que kicks aceitos porque o BB atua antes do filtro da
perturbacao. As 21 reducoes de makespan sao de candidatas, nao 21 vitorias no
resultado final. A chamada final original permaneceu habilitada: nao ocorreu
na variante sem BB imediato porque as solucoes finais nao satisfizeram o
gatilho de gargalo dos drones. Na base original houve tres chamadas finais,
10537 nos e nenhuma melhora final de makespan.

Nenhum reparo de transferencia foi interrompido pelo prazo. Grupos maiores que
quatro refletem a regra de transferir a coordenada inteira. A direcao restrita
foi verificada nos eventos de kick; movimentos normais do SA continuaram podendo
devolver clientes ao caminhao, conforme o protocolo.

### Exemplos de makespan

| Instancia / semente | Base original | Controle | C->D existente | C->D BB imediato |
|---|---:|---:|---:|---:|
| 99-rc-c / 29 | 101 | 108 | 116 | 108 |
| 105-rc-e / 47 | 116 | 120 | 128 | 120 |
| 126-r-c / 29 | 160 | 172 | 176 | 180 |
| 154-c-c / 11 | 68 | 76 | 76 | 68 |
| 165-r-c / 11 | 172 | 184 | 184 | 204 |
| 181-r-e / 47 | 224 | 396 | 264 | 244 |
| 200-r-e / 11 | 289 | 376 | 240 | 240 |

## Conclusao do teste

Entre as duas variantes unidirecionais, o BB imediato foi mais promissor nesta
amostra: oito vitorias contra quatro derrotas, menor gap medio e custo direto
baixo. Entretanto, ambas ficaram abaixo da qualidade da base original no
agregado. Desligar os mecanismos anteriores teve forte efeito negativo no
controle, parcialmente recuperado pelo kick C->D; nao ha evidencia aqui para
substituir o perfil original por uma versao com apenas esses kicks.

Todas as 144 trilhas preservaram a elite; as variantes controladas nao tiveram
aumento de temperatura. Todas terminaram naturalmente, antes do teto, com
temperatura inferior a 15% de T0. Essas verificacoes nao provam convergencia
global nem garantem superioridade sobre outras configuracoes.

A opcao permanece experimental e desligada no perfil padrao. Os resultados
anteriores e os recordes de producao foram preservados.

O runner compilou sem avisos. Ao final, os 16 testes C e o teste de integracao
passaram, incluindo as verificacoes da direcao C->D e do B&B imediato.
