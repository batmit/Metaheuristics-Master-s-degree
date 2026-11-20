# Perturbacao do caminhao com double-bridge e reaquecimento limitado

## Referencias e adaptacao

[Martin, Otto e Felten (1991), Large-Step Markov Chains for the Traveling
Salesman Problem](https://www.complex-systems.com/abstracts/v05_i03_a03/)
utilizam uma perturbacao de quatro arestas seguida de busca local para escapar
de bacias de atracao no TSP.
[Lourenco, Martin e Stutzle, Iterated Local Search: Framework and Applications](https://iridia.ulb.ac.be/~stuetzle/publications/LouMarStu10.pdf)
explicam o equilibrio entre perturbacoes pequenas, que retornam a mesma bacia,
e excessivas, que se aproximam de reinicios aleatorios. O double-bridge e uma
perturbacao estruturada de rotas. Esses trabalhos motivam o operador; nao
demonstram que esta adaptacao sera superior no PDSTSP-C.

Implementacao: corta quatro conexoes da rota e reordena cinco blocos
`A|B|C|D|E -> A|D|C|B|E`, preservando a orientacao interna dos blocos. Os tres
blocos intermediarios possuem pelo menos dois clientes; a rota precisa de
oito clientes. Aplica ate dois passes de 2-opt como reparo local. Mantem os
clientes de cada recurso e todo o cronograma dos drones no momento do kick.
As vizinhancas normais do SA continuam podendo modificar as atribuicoes depois.

## Gatilho e protecao da intensificacao

O gatilho exige simultaneamente:

- pelo menos 20 niveis de temperatura sem melhora da melhor solucao global;
- caminhao estritamente dominante na melhor solucao (`tempoCaminhao > tempoDrones + 1e-9`);
- pelo menos oito clientes nessa rota;
- temperatura corrente <= 15% da temperatura inicial calibrada;
- menos de duas tentativas de perturbacao nessa execucao.

Cada tentativa testa ate tres cortes a partir da elite. So muda a solucao
corrente se a rota ficar diferente e o makespan reparado estiver ate 10% acima
do melhor (margem `folgaElite`). Se todos os cortes forem anulados pelo reparo
ou excederem a margem, a tentativa e consumida sem substituir o estado.

Tres tratamentos:

0. Base: perfil atual sem perturbacao adicional.
1. Double-bridge com reparo; mantem a temperatura corrente.
2. Mesmo operador; eleva a temperatura a 30% de T0 quando aplicado e retoma
   o resfriamento geometrico a partir desse ponto.

As proporcoes 15%/30%, o gatilho de 20 niveis e o limite de duas tentativas
sao escolhas experimentais deste projeto, nao parametros otimos recomendados
pelos artigos. O tratamento 2 e um reinicio termico parcial; nao reconstroi
aleatoriamente a solucao inteira nem reinicia a calibracao.

A elite nunca e descartada. O relogio global, os pesos aprendidos e o criterio
global de parada por estagnacao nao sao reiniciados por um kick sem melhora.
Quando o kick melhora efetivamente o recorde, o contador de estagnacao e
reiniciado como para qualquer melhora real. Ha no maximo dois reaquecimentos
adicionais; as retomadas originais da base continuam existindo. Uma retomada
original nao sobrescreve um kick no mesmo nivel em que ele e aplicado.

Essas regras preservam o melhor resultado da execucao e limitam as interrupcoes
do resfriamento. Elas nao provam convergencia global do SA. A temperatura e o
estado corrente podem aumentar; monotonicidade e exigida apenas da elite.
O perfil ja usa resfriamento geometrico, parada finita e operadores adaptativos,
portanto nao se deve confundir a preservacao pratica da intensificacao com
uma demonstracao teorica de convergencia assintotica.

## Testes e reproducao

12 instancias: `18-r-e`, `24-rc-c`, `30-c-c`, `67-c-c`, `99-rc-c`, `105-rc-e`,
`126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`, `181-r-e`, `200-r-e`.
Sementes 11, 29 e 47; tres tratamentos; 108 buscas. Teto de 30 s, incluindo
calibracao, preservando parada natural. Execucao sequencial, alternando seis
ordens dos tratamentos. As buscas usam sementes pareadas, mas divergem depois
dos kicks e podem diferir com cortes de tempo.

Macros, retomadas e B&B final de drones da base foram mantidos. B&B periodico
permanece desligado. O tempo medido inclui a perturbacao e as avaliacoes
adicionais que ela ocasiona. O logger registra em memoria um ponto por nivel,
com temperatura, melhor makespan, makespan corrente, avaliacoes e numero de
kicks; a escrita dos JSONs ocorre depois da medicao.

Validacao independente em Python: cobertura unica, duracoes oficiais, distancias
Manhattan, capacidade simultanea e makespan final. Cada trilha e verificada
quanto a elite nao crescente, compatibilidade entre elite e estado corrente,
limites de tentativas e reaquecimentos e concordancia com a solucao final.
Tambem se contam resfriamentos posteriores ao ultimo aumento de temperatura
e a fracao de T0 na qual a execucao terminou.

O teste C especifico verifica 100 perturbacoes, preservacao da entrada e dos
drones, cobertura exata, rejeicao de rotas curtas e aliasing, limite de dois
reaquecimentos, elite monotona e retorno ao resfriamento ate a temperatura
final em um ensaio controlado sem retomadas originais.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_perturbacao.exe
python tests/comparar_perturbacao.py
python tests/executar.py
```

Fontes modificados: `SA.c`, `SA.h`, `cv.c`, `cv.h`; opcao
`ParametrosSA.perturbacaoCaminhao`, zero no perfil padrao. O executavel de
producao nao e recompilado pelo experimento. Certificados, trilhas, fontes e
hashes estao em `resultados/experimento_perturbacao_20261119/`. Recordes de
producao e resultados dos testes anteriores sao preservados.

## Resultados das 108 buscas

36 pares por comparacao, com tres sementes em cada uma das 12 instancias.
Tempo de parede local; a base pode encerrar naturalmente antes do teto de 30 s.

| Tratamento | Melhor / igual / pior que a base | Gap medio a UB2025 | Tempo medio | Propostas medias |
|---|---|---:|---:|---:|
| Base | - | 5.8216% | 2.7695 s | 408030 |
| Double-bridge sem reaquecimento | 7 / 24 / 5 | 5.4668% | 2.6746 s | 409905 |
| Double-bridge com reaquecimento | 6 / 20 / 10 | 7.8677% | 3.3043 s | 455350 |

O gap e calculado como 100*(makespan/UB2025-1), com media por execucao.
Contra a variante sem reaquecimento, a reaquecida venceu sete vezes, empatou
18 e perdeu 11. Os resultados nao estabelecem superioridade estatistica.

A mediana da razao de tempo pareada sem-reaquecimento/base foi 1.0113
(aproximadamente +1.1%). A media absoluta foi menor, mas isso nao comprova
ganho de velocidade. Para a variante reaquecida, a mediana da razao frente a
base foi 1.1953 (+19.5%). Tempos dependem tambem de parada natural e numero
de propostas: nao se deve atribuir toda diferenca ao custo do operador.

### Custo e acionamentos

| Variante | Execucoes com kick | Kicks efetivos | Tentativas | Reaquecimentos adicionais | Tempo total no operador | Fracao do tempo no operador |
|---|---:|---:|---:|---:|---:|---:|
| Sem reaquecimento | 31/36 | 61 | 65 | 0 | 0.09813 s | 0.1019% |
| Com reaquecimento | 31/36 | 62 | 66 | 62 | 0.08977 s | 0.0755% |

As cinco execucoes sem kick efetivo nao devem ser tratadas como tentativas de
perturbacao bem-sucedidas. Os gatilhos e o reparo podem impedir a aplicacao.
O maior custo da variante reaquecida vem principalmente da busca posterior,
nao do tempo de cortar/reconectar a rota.

### Verificacao do afunilamento

- 108/108 trilhas com melhor makespan nao crescente e resultado final valido.
- Nenhuma execucao ultrapassou duas tentativas de kick ou dois reaquecimentos
  adicionais; nenhuma atingiu o teto global de 30 s.
- 36/36 execucoes de cada tratamento terminaram com temperatura abaixo de
  15% de T0. O maximo observado foi 1.7071% de T0 na base e na variante sem
  reaquecimento; na reaquecida, 6.7784% de T0.
- A mediana de passos de resfriamento apos o ultimo aumento foi 697.5 na
  variante reaquecida. Quando nao houve aumento, a contagem parte do inicio.
- A temperatura final nominal 0.01 foi atingida em 18/36 buscas base, 19/36
  sem reaquecimento e 15/36 reaquecidas. As demais terminaram naturalmente por
  estagnacao; o perfil ja permite esse encerramento antes da temperatura final.

Portanto, os kicks nao descartaram a elite nem causaram reaquecimento infinito.
Isso nao significa que preservaram o mesmo resultado que a base teria obtido:
ao mudar a trajetoria, podem melhorar ou piorar o melhor resultado final de
uma execucao comparada com outra. A tabela de qualidade mostra esse efeito.

### Exemplos e recordes locais

| Instancia / semente | Base | Sem reaquecimento | Com reaquecimento |
|---|---:|---:|---:|
| 99-rc-c / 11 | 104 | 100 | 104 |
| 99-rc-c / 47 | 104 | 104 | 136 |
| 144-rc-c / 11 | 144 | 144 | 128 |
| 144-rc-c / 47 | 144 | 132 | 164 |
| 165-r-c / 11 | 172 | 160 | 164 |
| 200-r-e / 29 | 232 | 220 | 276 |

O melhor resultado experimental de `144-rc-c` foi 128, abaixo do recorde local
132, mas acima da referencia de literatura 124. Em `165-r-c`, atingiu-se 160,
abaixo do recorde local 162 e empatando a referencia de 2025 (sem nova prova
de otimalidade). Os recordes locais nao foram sobrescritos. As testemunhas
correspondentes estao em `solucoes_destaque.json` na pasta dos resultados.

## Avaliacao

O double-bridge sem reaquecimento foi a direcao mais promissora neste ensaio:
ganho medio de qualidade pequeno, sete vitorias contra cinco derrotas e custo
direto baixo. O reaquecimento automatico a 30% de T0 nao foi vantajoso no
agregado e nao deve ser considerado necessario apenas por haver estagnacao.

A opcao permanece experimental e desligada no perfil padrao. Este ensaio
avaliou uma reinicializacao termica parcial; nao testou um reinicio completo
do SA, nem autoriza conclusoes sobre qualquer politica de restart. Antes de
adotar um perfil padrao, cabem mais sementes e avaliacao com orcamento de
trabalho/tempo estritamente comparavel.

O runner compilou sem avisos. Ao final, os 15 testes C e o teste de integracao
passaram, incluindo o teste especifico do operador e do resfriamento limitado.
