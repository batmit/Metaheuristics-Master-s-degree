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

## Apresentação

- [Apresentação técnica do projeto](docs/PORTFOLIO.md).
- [Experimentos, variantes e decisões](docs/EXPERIMENTOS.md).
- [Reprodução dos resultados](docs/REPRODUCIBILIDADE.md).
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
Os macros, retomadas e B&B final anteriores continuam habilitados.

O modo 0 reproduz a base sem esse operador adicional. Os demais modos são
experimentais e não são ativados simultaneamente. Consulte o índice de
experimentos. O nome histórico `perturbacaoCaminhao` também abrange operadores
que trabalham nos dois recursos.


A configuração fica em `parametrosSARapido()` (`SA.c`). O teto de 30 segundos
fica no início de `main.c`; ele é compartilhado pela calibração e busca e não
precisa ser esgotado. A busca termina pela temperatura final ou por estagnação
(400 níveis sem melhora e pelo menos 200 mil avaliações). Pode fazer duas
retomadas e uma chamada final de B&B com até 10 mil nós.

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
