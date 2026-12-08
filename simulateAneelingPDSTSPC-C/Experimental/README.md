# PDSTSP-C: Simulated Annealing e drones coletivos em C

Projeto de otimização combinatória para planejar entregas com um caminhão e
uma frota de drones que podem cooperar em uma missão. Implementa Simulated
Annealing com pesos adaptativos, busca local, diversidade e **remoção parcial
com regret-2**, agora habilitada no perfil padrão. Inclui experimentos com
Branch and Bound e outras perturbações.

```text
makespan = max(tempo da rota do caminhão, término da última missão dos drones)
```

Cada cliente é atendido uma única vez. As missões partem do depósito e
retornam a ele, ocupando simultaneamente a quantidade escolhida de drones.

## Resultados em destaque

Comparação em 12 instâncias, três sementes e três variantes: **108 buscas**,
com teto comum de 30 s incluindo calibração e paradas naturais preservadas.
Todos os certificados finais passaram por validação independente.

| Variante | Gap médio para a referência de 2025 | Tempo médio de parede |
|---|---:|---:|
| Base anterior, sem perturbação adicional | 5,82% | 3,317 s |
| **Base + remoção/regret-2: perfil atual** | **4,18%** | 3,694 s |
| Base + bloco crítico dos drones | 4,51% | 3,410 s |

O regret-2 venceu a base em 13 pares, empatou em 19 e perdeu em 4. As
variantes foram executadas separadamente; o perfil atual não combina
regret-2 com bloco crítico. Os tempos pertencem ao mesmo experimento e
dependem da máquina e da trajetória da busca.

O gap usa soluções publicadas como referência e não prova otimalidade.
Três sementes por instância não estabelecem superioridade geral sobre a
literatura. [Protocolo e limitações](docs/experimento_bloco_drone_20261120.md).
Um teste posterior em oito instâncias não observou ganho agregado ao alternar
regret-2 com o reparo do bloco crítico; essa variante segue experimental
([resultados](docs/experimento_bloco_alternado_20261127.md)).

## Infraestrutura experimental do artigo

`experiments/` contém o executor automatizado, retomável e validado que gera
todos os resultados do artigo SBPO em um único arquivo
(`experiments/results/full/resultados_artigo_pdstspc.json`):

```powershell
python experiments/scripts/compilar.py
python experiments/scripts/executar_experimentos.py --profile full --resume
```

Detalhes em [experiments/README.md](experiments/README.md).

## Apresentação

- [Apresentação técnica do projeto](docs/PORTFOLIO.md).
- [Experimentos, variantes e decisões](docs/EXPERIMENTOS.md).
- [Protocolo experimental do artigo SBPO](docs/PROTOCOLO_ARTIGO_SBPO.md) e [resultados da ablação](docs/RESULTADOS_ARTIGO_SBPO.md).
- [Auditoria do efeito do B&B sobre o makespan](docs/ANALISE_BB_MAKESPAN.md).
- [Auditoria do histórico de ganhos com B&B](docs/AUDITORIA_HISTORICO_BB.md).
- [Reprodução dos resultados](docs/REPRODUCIBILIDADE.md).
- [Configuração automática dos parâmetros com irace](tuning/README.md).
- [Origem das instâncias](instances/pdstsp-c/README.md).

## Compilar e executar

Na raiz do projeto, com GCC no PATH:

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic main.c cv.c lerInstancias.c SA.c -lm -o benchmark.exe
.\benchmark.exe
```

Também é possível abrir `benchmark.exe` com duplo clique. No Git Bash,
use `./benchmark.exe`. Não é preciso passar argumentos. Mantenha o executável
junto à pasta `instances`. A execução do algoritmo não precisa de Python.

Para consultar os recordes salvos, abra `melhores_resultados.exe`. Ele apenas
lê `resultados/relatorio.csv` e imprime a tabela, sem executar a busca ou alterar
o arquivo. O tempo exibido é o da última execução, não necessariamente o da obtenção do recorde.
Para recompilar esse visualizador:

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -DMOSTRAR_RECORDES=1 main.c cv.c lerInstancias.c SA.c -lm -o melhores_resultados.exe
```

## Documentação

- [Guia simplificado do código](docs/GUIA_CODIGO.md): lógica, dados, fórmulas, exemplos e catálogo das funções.
- [Verificação da limpeza](docs/verificacao_limpeza.json): comparação de rotas, quantidades, horários, temperaturas e makespans antes/depois.
- [Experimento de B&B após cinco propostas sem melhora](docs/experimento_bb5_20261119.md): variante opcional, protocolo pareado e resultados isolados.
- [Experimento com B&B do caminhão somente no gargalo](docs/experimento_bb5_gargalo_20261119.md): comparação entre base, BB5 e BB5 com filtro.
- [Experimento com B&B do caminhão após o SA](docs/experimento_bb_final_20261119.md): uma chamada sobre a melhor solução final, com custo adicional separado.
- [Perturbação double-bridge e reaquecimento](docs/experimento_perturbacao_20261119.md): referência na literatura, preservação da elite e testes de intensificação.
- [Perturbação entre caminhão e drones](docs/experimento_troca_recursos_20261119.md): makespan, transferências efetivas e custo computacional em quatro variantes.
- [Perturbação somente caminhão → drones e B&B imediato](docs/experimento_unidirecional_20261119.md): comparação com o acionamento final já existente e controle sem os mecanismos antigos.
- [Bloco crítico dos drones](docs/experimento_bloco_drone_20261120.md): reorganização de missões, quantidades e custo computacional.
- [Remoção e reparo regret-2](docs/experimento_regret2_20261120.md): acionamento após estagnação, controle ganancioso pareado e custo computacional.
- [Ruin-and-recreate adaptativo](docs/experimento_ruin_recreate_adaptativo_20261127.md): mais ativações e escolha adaptativa entre greedy/regret-2; variante experimental.
- [Inserção ampliada nos drones](docs/experimento_insercao_expandida_20261127.md): enumeração de slots para reparos pequenos; variante experimental.

## Arquivos ativos

| Caminho | Conteúdo |
|---|---|
| `main.c`, `main.h` | Lote, tabela, CSV e estruturas de dados. |
| `lerInstancias.c`, `lerInstancias.h` | Leitura e liberação das entradas. |
| `cv.c`, `cv.h` | Construção, vizinhanças, avaliação e escalonamento. |
| `SA.c`, `SA.h` | Calibração, aceitação, diversidade e encerramento. |
| `instances/pdstsp-c/` | Entradas oficiais, tempos, catálogo, referências e proveniência. |
| `resultados/relatorio.csv` | Recordes acumulados; não representa somente o perfil atual. |
| `resultados/experimento_*/` | Certificados, trilhas, estatísticas e snapshots das fontes. |
| `tests/` | Testes do código mantido. |
| `docs/` | Guia do código e registro da comparação histórica. |
| `historico/pesquisas_e_versoes_anteriores.zip` | Pesquisa anterior e código retirado, com manifesto e integridade verificada. |

O diretório `tmp/` é criado somente para compilações e testes temporários.

## Configuração e resultado

O perfil padrão usa `perturbacaoCaminhao=8`: remove entre 5% e 15% dos
clientes e aplica regret-2 entre as melhores alternativas de caminhão e
drones. Clientes com uma única classe viável têm prioridade. O gatilho exige
20 níveis sem melhora e temperatura até 15% de T0; permite duas ativações,
com 1 s por ativação limitado pelo prazo global. Não adiciona reaquecimento.
Os macros e retomadas continuam habilitados. Em 01/12/2026, o perfil
padrão voltou a refinar periodicamente a elite com B&B, após cinco níveis de
temperatura sem melhora global. O B&B final ficou desligado no padrão.

O modo 0 reproduz a base sem esse operador adicional. Os demais modos são
experimentais e não são ativados simultaneamente. Consulte o índice de
experimentos. O nome histórico `perturbacaoCaminhao` também abrange operadores
que trabalham nos dois recursos.


A configuração fica em `parametrosSARapido()` (`SA.c`). O teto de 30 segundos
fica no início de `main.c`; ele é compartilhado pela calibração e busca e não
precisa ser esgotado. A busca termina pela temperatura final ou por estagnação
(400 níveis sem melhora e pelo menos 200 mil avaliações). Pode fazer duas
retomadas e chamadas periódicas de B&B com até 10 mil nós cada, somente quando
os drones são o gargalo. O histórico de subproblemas evita buscas repetidas.

O CSV contém `instancia`, `melhor_algoritmo`, `literatura_2024`,
`literatura_2025` e `gap_percentual`. Os tempos são minutos e o gap usa a
referência de 2025. Após cada instância, um valor menor atualiza o CSV e o gap; valores iguais ou
piores preservam o recorde. O arquivo é recarregado a cada execução e não é
zerado automaticamente. Na tela, a coluna `Resultado atual` e o gap usam sempre
o resultado da rodada atual, mesmo quando ele é pior que o recorde salvo.
Em caso de falha, o resultado atual aparece como `--`. As referências
são soluções viáveis publicadas; não provam otimalidade em todos os casos.

A leitura aceita UTF-8 com ou sem BOM e quebras de linha LF/CRLF. O Windows
resolve os caminhos a partir da pasta do executável. Execute um processo por
vez para evitar disputa pelo mesmo CSV.

## Verificar

### Repetir instancias com gap acima de 5%

Abra `repetir_gap5.exe` para executar 100 buscas por instancia selecionada em
`resultados/execucao_atual.csv`. A selecao usa o resultado atual comparado a
referencia de 2025, com gap estritamente maior que 5%. O perfil atual e o teto
de 30 s por busca sao preservados, com sementes distintas por rodada.

A tabela mostra resultado e gap da rodada, melhor, media, pior e tempo.
Cada lote cria uma pasta `resultados/repeticoes_gap5_DATA_HORA_N/`, contendo
`execucoes.csv` (rodadas e sementes) e `resumo.csv` (estatisticas por instancia).
Os recordes e o CSV usado na selecao permanecem preservados. O tempo medido
inclui alocacao da solucao, construcao inicial, calibracao e busca; as entradas
sao carregadas uma vez por instancia, fora desse tempo.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic repetir_gap5.c cv.c lerInstancias.c SA.c -lm -o repetir_gap5.exe
.\repetir_gap5.exe
```

### Repetir as 22 instancias sem gap zero registrado

Abra `repetir_sem_gap_zero.exe` para executar ate 100 buscas em cada uma das
22 instancias listadas na consulta de 21/11/2026 (no maximo 2200 buscas).
A lista e fixa, independente dos CSVs. Ao atingir ou superar a referencia de
2025 (gap zero ou negativo), encerra as repeticoes da instancia e passa para
a proxima. O resumo registra a quantidade efetivamente executada.
Usa o perfil atual, teto de 30 s por busca, sementes distintas e a mesma tabela
de acompanhamento do lote acima. Cada lote salva `execucoes.csv` e `resumo.csv`
em uma nova pasta `resultados/repeticoes_sem_gap_zero_DATA_HORA_N/`.
Os recordes existentes sao preservados.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic repetir_sem_gap_zero.c cv.c lerInstancias.c SA.c -lm -o repetir_sem_gap_zero.exe
.\repetir_sem_gap_zero.exe
```

```powershell
python tests/executar.py
```

Esse comando compila e executa os 18 testes C e o teste de integração do CSV.
Os testes usam as instâncias canônicas e pastas temporárias próprias.
O histórico real de resultados é preservado.

## Referências e alcance

- [Nguyen e Hà (2023): PDSTSP com drones coletivos](https://doi.org/10.1287/trsc.2022.1192).
- [Ropke e Pisinger (2006): remoção e reinserção em ALNS](https://doi.org/10.1287/trsc.1050.0135).

Os operadores são adaptações próprias, não reproduções integrais desses
algoritmos. O B&B dos drones busca quantidades mantendo a ordem das missões;
não prova o ótimo do PDSTSP-C. As fontes das instâncias e parâmetros estão
registradas em `instances/pdstsp-c/`. As referências e os recordes históricos
não substituem uma comparação com os mesmos orçamentos e número de sementes.
