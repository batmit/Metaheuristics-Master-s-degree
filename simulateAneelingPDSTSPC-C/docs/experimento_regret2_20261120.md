# Remocao parcial e reparo regret-2

## Momento do acionamento

O mecanismo adicional e acionado depois de pelo menos 20 niveis de temperatura
sem melhora da elite (aproximadamente 10000 propostas locais com saMax=500),
quando a temperatura corrente esta em ate 15% de T0. Ha no maximo duas
tentativas por execucao, com ate tres propostas por tentativa e prazo
compartilhado de 1 s, limitado tambem pelo prazo global restante do SA.

O gatilho independe de qual recurso e o gargalo: a reconstrucao pode atuar
tanto no caminhao quanto nos drones. A candidata deve diferir da origem e
ficar ate 10% acima do melhor makespan para substituir a solucao corrente.
Preserva a elite, o relogio e o resfriamento; nao acrescenta reaquecimento.
Somente melhorias reais reiniciam a estagnacao global.

O perfil de producao permanece intacto: os macros, pesos adaptativos, retomadas
e B&B final de drones antigos continuam habilitados nos tres tratamentos.
Assim evitamos confundir a remocao desses mecanismos com o efeito do reparo.
Os parametros do novo gatilho sao escolhas experimentais, nao valores otimos
estabelecidos pela literatura.

## Remocao compartilhada e duas alternativas por cliente

Usa a mesma distribuicao de remocao parcial da base: sorteia entre 5% e 15%
dos clientes e escolhe entre remocao aleatoria, por proximidade de uma ancora
ou pela contribuicao de custo/carga. Pode remover clientes dos dois recursos;
nao obriga que todo lote contenha ambos. Segue-se uma ordem aleatoria inicial.
Como na reconstrucao da base, os clientes sao unidades de remocao; nao ha
obrigacao de retirar uma coordenada inteira. Se so um cliente for removido,
o regret nao tem outra ordem de reinsercao para escolher.

Para cada cliente ainda removido sao avaliadas duas classes de alternativa:

1. melhor insercao na rota do caminhao;
2. melhor insercao nos drones, testando inicio, fim e um slot aleatorio distinto,
   para todas as quantidades de drones com tempo oficial viavel.

As posicoes consideradas sao as mesmas da reconstrucao gananciosa da base.
Os dois tratamentos adicionais usam o mesmo avaliador de alternativas, para
isolar a escolha de ordem. O reparo greedy insere o primeiro cliente da lista
aleatoria. O regret-2 recalcula as opcoes de todos os pendentes, priorizando
primeiro clientes com uma unica classe viavel e, entre os demais, maior
`c2-c1`, onde c1 e c2 sao os makespans das duas classes ordenados.

Usar makespan absoluto ou seu incremento a partir da mesma solucao parcial
produz a mesma diferenca c2-c1. No empate do regret, prefere menor c1, depois
menor soma dos tempos e desempate aleatorio. Em cada classe tambem usa soma
de tempos e sorteio nos empates. Depois de cada insercao, reavalia as opcoes.
Ao final aplica ate dois passes de 2-opt no caminhao e valida a solucao completa.

Nao conta slots praticamente equivalentes como duas alternativas separadas:
este e um regret-2 por recurso. Nao e uma enumeracao conjunta de todas as
atribuicoes, quantidades ou ordens, nem uma reproducao integral da ALNS de
[Ropke e Pisinger (2006)](https://doi.org/10.1287/trsc.1050.0135).
E uma adaptacao ao objetivo min-max do PDSTSP-C.

O controle greedy usa essa mesma infraestrutura de alternativas e remocao;
nao se exige reproducao bit a bit dos desempates do helper antigo. O helper
original da producao nao foi substituido. A comparacao relevante para o
regret e com esse controle greedy pareado, alem da base sem o kick adicional.

## Seguranca e testes

Um reparo interrompido nao publica uma atribuicao parcial: devolve copia da
origem e nao altera a elite. O prazo e cooperativo, podendo haver pequeno
excesso por uma avaliacao em andamento. Os contadores de avaliacao incluem
propostas rejeitadas e reparos interrompidos.

O teste C verifica:

- igualdade do conjunto removido entre greedy/regret com a mesma entrada e semente;
- prioridade de cliente com unica opcao viavel;
- um caso de custos conhecidos em que os regrets sao 99, 2 e 1, exigindo
  selecionar primeiro o cliente de regret 99;
- cobertura, preservacao da entrada, deadline e integracao dos modos 7/8.

## Experimentos

Base original, remocao + greedy e remocao + regret-2. Doze instancias, sementes
11, 29 e 47: 108 buscas, 36 comparacoes pareadas por par de tratamentos.
Instancias: `18-r-e`, `24-rc-c`, `30-c-c`, `67-c-c`, `99-rc-c`, `105-rc-e`,
`126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`, `181-r-e`, `200-r-e`.
Teto igual de 30 s incluindo calibracao, preservando parada natural. Execucao
sequencial em seis ordens ciclicas. Mede tempo total, custo direto dos kicks,
avaliacoes de reparo, transferencias entre recursos e preservacao da elite.

Validacao independente em Python confere cobertura, rota Manhattan, duracoes
oficiais, capacidade simultanea e makespan. As trilhas por nivel verificam
elite monotona e limite de tentativas. Sementes iguais nao impedem divergencia
de trajetoria depois do reparo, que consome sorteios e altera o estado.

Politica temporal predefinida: tempo nativo acima de 31 s para teto 30 s implica
repeticao da tripla inteira uma vez, preservando todas as tentativas. Excesso
persistente interrompe o estudo para investigacao. Os tempos de processo
Python sao registrados para diagnostico.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_regret2.exe
python tests/comparar_regret2.py
python tests/executar.py
```

`ParametrosSA.perturbacaoCaminhao=7` usa o novo controle greedy e `8` o regret-2.
O perfil padrao continua em zero. Fontes modificados: `SA.c`, `SA.h`, `cv.c`,
`cv.h`, runner e testes. Dados, certificados, fontes e hashes ficam em
`resultados/experimento_regret2_20261120/`. Os recordes de producao e os
experimentos anteriores sao preservados. O estudo e exploratorio, com tres
sementes por instancia e sem afirmacao de superioridade estatistica.

## Resultados de 20/11/2026

108 resultados comparativos e 108 tentativas totais; nenhuma repeticao temporal
foi necessaria. Nenhuma busca atingiu o teto de 30 s. Todas as solucoes e trilhas
foram validadas independentemente.

| Tratamento | Melhor / igual / pior que a base | Gap medio a UB2025 | Tempo medio | Propostas medias |
|---|---|---:|---:|---:|
| Base original | - | 5.8216% | 3.4306 s | 408030 |
| Remocao + greedy pareado | 7 / 23 / 6 | 4.3991% | 3.7039 s | 406781 |
| Remocao + regret-2 | 13 / 19 / 4 | 4.1813% | 3.6717 s | 420735 |

O regret-2 venceu o greedy em oito pares, empatou em 24 e perdeu em quatro.
O gap medio caiu 1.6403 ponto percentual frente a base e 0.2178 ponto frente
ao controle greedy. A maior parte da diferenca frente a base tambem aparece
no controle, portanto nao deve ser atribuida exclusivamente a prioridade regret.
Gap e a media de 100*(makespan/UB2025-1) por execucao.

O tempo medio do regret foi cerca de 7.0% maior que o da base. A mediana da
razao pareada de tempo foi 1.0065 (+0.65%). Frente ao greedy, a mediana foi
0.9925. A diferenca entre essas medidas reflete a variacao por instancia e
trajetoria; nao demonstra um ganho universal de velocidade ou custo fixo.

### Custo direto e cobertura do reparo

Totais das 36 buscas por tratamento; remocoes e transferencias sao eventos,
nao numeros de clientes distintos entre as buscas.

| Medida | Greedy | Regret-2 |
|---|---:|---:|
| Buscas com kick aceito | 36/36 | 36/36 |
| Chamadas de reparo / kicks aceitos | 72 / 72 | 72 / 72 |
| Avaliacoes de alternativas | 10197 | 93842 |
| Clientes removidos do caminhao | 323 | 380 |
| Clientes removidos dos drones | 479 | 429 |
| Transferencias C->D aceitas | 68 | 59 |
| Transferencias D->C aceitas | 253 | 201 |
| Reparos interrompidos | 0 | 0 |
| Tempo direto total | 0.091718 s | 0.364776 s |
| Tempo direto medio por busca | 2.548 ms | 10.133 ms |
| Fracao do tempo total no operador | 0.0688% | 0.2760% |

O regret realizou aproximadamente 9.2 vezes mais avaliacoes de reparo, pois
reavalia todos os clientes pendentes. O custo direto cresceu cerca de quatro
vezes, mas a raridade do acionamento manteve-o pequeno no tempo total.
Os numeros de clientes removidos nao precisam coincidir entre tratamentos:
depois da primeira perturbacao, solucoes e sorteios divergem. O seletor de
remocao e compartilhado e o teste C confirma igualdade com a mesma entrada
e semente, nao igualdade de todos os lotes ao longo de buscas divergentes.

### Makespans representativos

| Instancia / semente | Base | Greedy | Regret-2 |
|---|---:|---:|---:|
| 24-rc-c / 47 | 72 | 72 | 70 |
| 99-rc-c / 29 | 101 | 104 | 100 |
| 105-rc-e / 11 | 116 | 116 | 120 |
| 126-r-c / 11 | 160 | 160 | 156 |
| 144-rc-c / 11 | 144 | 128 | 140 |
| 200-r-e / 11 | 289 | 216 | 224 |
| 200-r-e / 47 | 224 | 232 | 220 |

Em `24-rc-c`, o valor 70 empata o otimo conhecido e melhora o recorde local
salvo de 71. A solucao tem caminhao 68 e drones 70; o B&B final de drones nao
produziu uma melhora adicional nesse caso. A testemunha esta em
`solucoes_destaque.json`. Em `144-rc-c`, o controle greedy atingiu 128, mas esse
valor ja havia aparecido em um experimento anterior e nao supera a referencia
da literatura, 124. Os recordes de producao nao foram sobrescritos.

## Preservacao da intensificacao e avaliacao

108/108 trilhas preservaram a elite monotona. Nao houve reaquecimento adicional,
e as 36 buscas de cada tratamento terminaram abaixo de 15% de T0. O mecanismo
foi aplicado duas vezes por busca, sem reparos incompletos, respeitando o limite
experimental. Isso verifica a preservacao operacional da elite e do retorno
ao regime frio; nao e uma prova de convergencia global.

A prioridade regret-2 foi promissora: mais vitorias que derrotas frente a base
e ao controle greedy, menor gap medio e custo direto pequeno. O ganho adicional
sobre o greedy foi modesto, com apenas tres sementes por instancia. Portanto,
mantem-se como opcao experimental, sem substituir automaticamente o perfil de
producao ou afirmar superioridade estatistica.

O runner compilou sem avisos. Ao final passaram os 17 testes C e o teste de
integracao, incluindo as verificacoes independentes da prioridade regret-2.
