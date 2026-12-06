# Protocolo experimental do artigo: SA, regret-2 e B&B final

Fixado em 01/12/2026, antes das execuções da ablação abaixo. Este documento
separa resultados históricos dos resultados obtidos com as fontes ativas.

Nota de 02/12/2026: o perfil padrão voltou a usar B&B periódico da elite,
conforme [o ensaio posterior](RETORNO_BB_OUTUBRO.md). A ablação abaixo
permanece histórica e testa apenas o B&B final; o runner com sétimo argumento
mantém o periódico desligado ao reproduzi-la.

## Perguntas e tratamentos

A contribuição investigada é a heurística híbrida para o PDSTSP-C: Simulated
Annealing (SA) com remoção parcial e reparo regret-2, seguido de uma chamada
final de Branch and Bound (B&B) para as **quantidades dos drones**. O B&B
preserva a atribuição dos clientes e a ordem das missões; não prova ótimo
global do PDSTSP-C. Não confundir com os experimentos de B&B da rota do
caminhão ou com o B&B periódico, ambos opcionais e fora deste protocolo.

Quatro tratamentos formam uma ablação 2 × 2, variando apenas:

| Código | Reparo regret-2 | B&B final dos drones |
|---|---|---|
| SA | não | não |
| SA+BB | não | sim |
| SA+R2 | sim | não |
| SA+R2+BB | sim | sim (perfil híbrido) |

Comparação primária: SA+R2+BB versus SA+BB, para medir o reparo no contexto do
perfil final. Comparação secundária: SA+R2+BB versus SA+R2 e SA+BB versus SA,
para medir o B&B final sobre cada trajetória. SA+R2 versus SA isola o reparo
sem B&B. O ensaio histórico com reparo greedy é apoio exploratório separado;
seus números não devem ser misturados aos deste lote, pois as fontes mudaram.

## Amostra, orçamento e execução

Instâncias: `18-r-e`, `24-rc-c`, `30-c-c`, `67-c-c`, `99-rc-c`, `105-rc-e`,
`126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`, `181-r-e`, `200-r-e`.
Sementes: 11, 29 e 47. São 36 blocos instância × semente, quatro tratamentos
por bloco e 144 execuções. A ordem dos tratamentos roda ciclicamente entre
quatro posições, de forma sequencial na mesma máquina, sem concorrência.

O teto de cada execução é 30 s de parede, incluindo calibração e SA; a busca
pode parar antes por seus critérios naturais. O B&B final compartilha o prazo
restante, usa até 10 mil nós e só roda se os drones forem gargalo. As demais
configurações vêm de `parametrosSARapido()`: `saMax=500`, `alpha=0,99`, duas
tentativas de regret após 20 níveis sem melhora e temperatura até 15% de T0,
remoção de 5–15% e até 1 s por tentativa. Não há B&B periódico. O runner
mantém macros, pesos adaptativos e retomadas em todos os tratamentos.

O runner carrega a instância e constrói a solução inicial antes de iniciar o
cronômetro. O tempo medido inclui calibração, busca e eventual B&B final. A validação independente fica
fora do tempo medido. A diferença entre tratamentos com e sem B&B na mesma
semente deve ser interpretada como ablação do refinamento final, não como
quatro buscas com condições aleatórias independentes.

## Desfechos e análise predefinida

Desfecho primário: makespan final em minutos. Relatar média do gap
`100 × (makespan/UB_2025 − 1)` por execução, média dos makespans por instância
e vitórias/empates/derrotas pareadas. A UB de 2025 é a referência local em
`instances/pdstsp-c/referencias.csv`, não ótimo provado em todos os casos.
Desfechos secundários: tempo total, avaliações SA, chamadas/nós/tempo/melhorias
do B&B final, chamadas/avaliações/tempo do reparo, interrupções pelo prazo e
monotonicidade da elite. Relatar também a variação por instância; as três
sementes de uma mesma instância não são 36 problemas independentes.

Cada certificado final é validado em Python a partir das entradas oficiais:
cobertura uma vez por cliente, rota Manhattan, duração `tau_kj`, capacidade
simultânea da frota e makespan. A trilha da elite deve ser monótona. Resultados
inválidos, falhas de processo ou tempo nativo acima de 31 s são registrados e
investigados antes da análise; não se descartam casos desfavoráveis.
Preservar JSONL bruto, resumo e hashes das fontes/binário/entradas. Não alterar
`resultados/relatorio.csv` nem os arquivos dos experimentos anteriores.

## Reproduzir

```powershell
New-Item -ItemType Directory -Force tmp
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_artigo.exe
python tests/experimento_artigo.py
python tests/executar.py
```

Os resultados deste lote são gravados em
`resultados/experimento_artigo_hibrido_20261201/`.

## Controle suplementar acrescentado após a ablação

Depois de observar o resultado da ablação principal, foi acrescentado um
controle com remoção parcial e reparo ganancioso (modo 7), mantendo o B&B final
ligado. São as mesmas 12 instâncias e três sementes, totalizando 36 novas
execuções com o mesmo binário. O objetivo é separar o ganho da remoção parcial
do ganho da prioridade regret-2. Esta comparação é **exploratória e posterior
à análise principal**, não deve ser apresentada como hipótese predefinida.
Executar com `python tests/controle_greedy_artigo.py`; os resultados ficam na
mesma pasta, em arquivos `controle_greedy.jsonl` e
`resumo_controle_greedy.json`.
O texto do protocolo anterior a este adendo está preservado em
`resultados/experimento_artigo_hibrido_20261201/protocolo_previo.md`; seu hash
corresponde ao registrado na proveniência do lote principal.
