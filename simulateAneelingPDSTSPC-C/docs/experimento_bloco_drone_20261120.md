# Perturbacao de bloco critico dos drones

## Operador experimental

Modo 9 de `perturbacaoCaminhao` (nome historico do parametro). Preserva a
atribuicao de todos os clientes e a ordem da rota do caminhao. Remove de 2 a 5
missoes, limitado ao numero existente. A primeira e uma missao de maior
termino. As seguintes maximizam `termino + inicio + U[0,0.25*Cmax_drones)`.
Como todas estao liberadas no deposito no instante zero, o inicio mede a
espera antes da missao; esse criterio e uma aproximacao de criticidade, nao
uma extracao formal de caminho critico. As missoes selecionadas podem estar
separadas no vetor: bloco significa um conjunto removido, nao um trecho
necessariamente contiguo.

Embaralha a ordem das removidas e reinsere uma a uma, enumerando todos os
slots do vetor e todos os k com duracao oficial finita e nao negativa.
Escolhe menor makespan parcial, depois menor Cmax dos drones, menor k*t da
missao inserida, e sorteia empates. Cada alternativa reconstroi o cronograma
por primeiro intervalo com capacidade disponivel. As missoes nao removidas
mantem sua ordem relativa e quantidade. Seus horarios podem mudar.

Isso nao enumera conjuntamente todas as ordens e quantidades do bloco nem
otimiza todos os cronogramas possiveis; e uma perturbacao com reparo greedy.
Nao acrescenta B&B imediato. O B&B final antigo continua ativo.

A literatura de referencia e a remocao/reinsercao especializada para drones
coletivos de [Nguyen e Ha (2023)](https://doi.org/10.1287/trsc.2022.1192).
O criterio de selecao e este reparo sao adaptacoes nossas, nao uma reproducao
de um operador especifico do artigo.

## Gatilho e preservacao da busca

Exige drones como gargalo (inclui empate, com tolerancia 1e-9), ao menos duas
missoes, 20 niveis consecutivos sem melhora da elite, temperatura ate 15% de
T0 e no maximo duas ativacoes por busca. Em cada ativacao tenta ate tres
propostas, com prazo compartilhado de 1 s limitado pelo tempo global restante.
Aceita candidata diferente e ate 10% acima do melhor makespan para continuar
o SA. Preserva a elite e o relogio; nao adiciona reaquecimento. Somente uma
melhoria reinicia a estagnacao global. Um reparo incompleto devolve a origem.
Os prazos sao cooperativos, podendo exceder por uma avaliacao em andamento.

O modo padrao continua 0 (desativado). O executavel de producao e o relatorio
historico de recordes nao sao atualizados pelo experimento.

## Comparacao

12 instancias: 18-r-e, 24-rc-c, 30-c-c, 67-c-c, 99-rc-c, 105-rc-e, 126-r-c,
144-rc-c, 154-c-c, 165-r-c, 181-r-e e 200-r-e. Sementes 11, 29 e 47.
Tres tratamentos: base original (0), remocao + regret-2 (8), bloco drone (9).
108 buscas, com seis ordens de execucao alternadas entre triplas pareadas.
Teto comum de 30 s incluindo calibracao, com parada natural da base mantida;
nao se trata de trabalho fixo nem de forcar todos os tratamentos a gastar 30 s.
Macros, pesos adaptativos, retomadas antigas e refino final sao preservados.
O regret-2 e um comparador pratico: seus gatilhos e conjunto de movimentos
diferem do bloco. Portanto, a comparacao nao isola somente o criterio de
reparo desses dois operadores.

Validacao independente em Python recomputa cobertura exata, tempos oficiais,
capacidade simultanea dos drones, rota Manhattan e makespan dos certificados.
Trilhas verificam elite monotona e temperatura final. O teste C inclui o
caso conhecido 2,2,3 em dois drones: a ordem inicial custa 5 e uma ordem
melhor custa 4, sem modificar o caminhao. Verifica tambem preservacao da
origem, prazos, alias de buffers e integracao do modo 9 com o SA.

Os campos `rr_*` do benchmark sao contadores compartilhados de reparo:
no modo 9 representam chamadas, avaliacoes, missoes removidas e kicks deste
operador, apesar do nome historico regret. `bloco_melhorias_*` conta melhorias
diretas das propostas completas frente a origem, nao vitorias finais.

Execucao reproduzivel:

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_bloco_drone.exe
python tests/comparar_bloco_drone.py
python tests/repetir_inicio_bloco.py
```

As seis primeiras triplas sao remedidas conservadoramente apos todos os
testes para afastar possivel sobreposicao inicial de processos. A primeira
passagem integral permanece arquivada. A analise usa 108 buscas; as 18
remedicoes sao repeticoes, nao novas sementes independentes.

Certificados, trilhas, CSV, resumo e hashes/fontes estao em
`resultados/experimento_bloco_drone_20261120/`.


## Resultados finais

108 buscas analisadas, mais 18 remedicoes conservadoras das primeiras seis
triplas. Todas as remedicoes reproduziram os mesmos makespans. Nenhuma
busca atingiu o teto de 30 s; nao houve anomalia temporal acima de 31 s.
Os 108 certificados passaram pela validacao independente. Todas as elites
foram monotonas e todas as buscas terminaram frias.

| Tratamento | Gap medio (%) | Tempo medio (s) | Avaliacoes locais medias |
|---|---:|---:|---:|
| base_original | 5.8216 | 3.3170 | 408030 |
| remocao_regret2 | 4.1813 | 3.6939 | 420735 |
| bloco_critico_drone | 4.5106 | 3.4103 | 411698 |

Gap = 100*(makespan/referencia_2025 - 1), media sobre as 36 buscas, com mesmo
peso por instancia e semente. Usa os valores arquivados em referencias.csv.
Nao e uma medida de prova de otimalidade do algoritmo.

O bloco venceu a base em 7 pares, empatou 26 e perdeu 3. Reduziu o gap medio
em 1.3110 pontos percentuais. Frente ao regret-2: 7 vitorias, 19 empates e
10 derrotas; gap 0.3293 ponto percentual maior. Esta amostra de tres sementes
por instancia nao estabelece superioridade estatistica ou generalizacao
para todas as instancias.

O tempo medio total do bloco aumentou 2.81% frente a base, mas a mediana das
razoes de tempo pareadas foi 0.9951 (aproximadamente -0.49%). Essas medidas
nao se contradizem: a media e mais sensivel aos casos longos. Frente ao
regret-2, a mediana pareada foi 0.9568 (-4.32%). Tempos de parede tem ruido;
as diferencas totais tambem refletem trajetorias e paradas diferentes do SA.

O custo direto do bloco foi 0.202707 s nas 36 buscas: 5.631 ms por busca,
0.1651% do tempo agregado. Foram 46 ativacoes/propostas completas aceitas,
em 25 das 36 buscas, com 46618 avaliacoes de insercao e 166 missoes removidas.
Nao houve reparo interrompido nem transferencia entre recursos pelo novo
operador. O regret-2 consumiu diretamente 0.346902 s (9.636 ms/busca).
Os 11 casos sem kick de bloco permaneceram sem ativacao: nao se deve
interpretar seu custo zero como velocidade maior do operador quando ativo.

Das 46 propostas do bloco, 33 reduziram diretamente Cmax dos drones e 31
reduziram o makespan frente a origem. Esses numeros nao sao vitorias finais:
o SA pode encontrar os mesmos resultados por outros caminhos. Mesmo uma
melhoria imediata pode levar a uma trajetoria final pior que a base.

Destaques (makespans finais):

| Instancia/semente | Base | Regret-2 | Bloco drone |
|---|---:|---:|---:|
| 200-r-e / 11 | 289 | 224 | 216 |
| 200-r-e / 47 | 224 | 220 | 208 |
| 99-rc-c / 29 | 101 | 100 | 108 |
| 181-r-e / 47 | 224 | 228 | 232 |

O operador se mostrou barato e complementar: melhorou a base nesta amostra,
mas nao superou o regret-2 no agregado. Mantem-se experimental e desligado
por padrao. Uma eventual combinacao dos dois exigira novo teste; este
experimento nao a avaliou.

18 testes C e integracao aprovados. O teste especifico adicional tambem
passou ao verificar troca de quantidades: tres missoes custando 100 com um
drone e 1 com dois podem ser reparadas para makespan 3. A versao dos testes
usada na bateria principal e a versao com essa verificacao adicional estao
arquivadas separadamente na proveniencia.
