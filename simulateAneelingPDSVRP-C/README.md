# Simulated Annealing para o PDSVRP-C

Referências atualizadas em 22/11/2026: a tabela usa a **Melhor referência**
conhecida nas fontes verificadas, incluindo UBs publicados transferíveis de
frotas menores e certificados públicos ORLab de 2025 validados. Foram reduzidos
17 valores. Isso não significa ótimo comprovado nem garantia de recorde mundial.
Os valores anteriores e a procedência ficam em `references/comparison_sources.json`
e nas colunas `original_ub`, `source_trucks`, `reference_kind` e `source_url` do catálogo.
As três incompatibilidades da 126-rc-e continuam com gap `N/C`.

O programa minimiza o instante em que todos os caminhões e drones terminam suas entregas. A saída normal contém somente uma tabela: instância (com a quantidade S de caminhões), melhor referência verificada, melhor valor validado da execução atual, gap percentual e tempo de execução. No início aparece apenas o cabeçalho, sem listar resultados salvos; cada configuração acrescenta uma única linha ao encerrar, mesmo quando não houve melhora. As melhorias intermediárias são validadas e salvas sem aparecer na tabela. Com processos paralelos, as linhas seguem a ordem de encerramento. Para consultar os resultados salvos, use `--list`.

## Compilar e executar

Compilação automática, usando o GCC do ambiente atual e todos os módulos C:

```sh
# Linux / WSL
python3 scripts/compilar.py
./pdsvrp_sa --list
```

No Windows, use `python scripts/compilar.py` e `.\pdsvrp_sa.exe --list`.
Compilar somente `main.c` deixa referências sem definição para as funções dos
outros módulos. O script inclui todos os fontes e `-lm`, e funciona mesmo
quando chamado de outro diretório.

Windows / PowerShell (GCC e Python 3 no PATH):

```powershell
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror -O2 main.c lerInstancias.c cv.c drone_bb.c SA.c -o pdsvrp_sa.exe -lm
.\pdsvrp_sa.exe
```

Linux / WSL (GCC e Python 3 instalados):

```sh
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror -O2 main.c lerInstancias.c cv.c drone_bb.c SA.c -o pdsvrp_sa -lm
./pdsvrp_sa
```

Execute o algoritmo na raiz do projeto. O lançador procura `python3` primeiro no Linux. No Windows, procura `python`, `python3` e `py -3`. Recompile sempre que alterar os fontes C. O executor exige um binário nativo: ELF `pdsvrp_sa` no Linux/WSL ou PE `pdsvrp_sa.exe` no Windows. Ele não usa o executável Windows como alternativa no WSL.

Sem argumentos, executa uma repetição das 120 configurações sem ótimo comprovado. As 60 configurações já comprovadas são ignoradas pelo SA. O padrão não tem limite de tempo: as linhas da tabela aparecem somente ao encerrar cada configuração, sem listar o histórico no início. Erros continuam no stderr, com código de saída diferente de zero.

```powershell
.\pdsvrp_sa.exe --list
.\pdsvrp_sa.exe --repetitions 3
.\pdsvrp_sa.exe --limit 1 --seconds 10 --workers 1
```

No Linux, substitua `.\pdsvrp_sa.exe` por `./pdsvrp_sa`. `--list` apenas valida os resultados salvos e mostra a tabela. `--limit` limita configurações abertas; `--seconds` limita o tempo por configuração; `--workers` define os processos paralelos. Um corte de tempo conserva o melhor checkpoint já validado. Também é possível chamar `python3 scripts/executar_benchmark.py` no Linux ou `python scripts/executar_benchmark.py` no Windows.

Execução individual, com semente opcional, usando os arquivos oficiais do catálogo:

```sh
./pdsvrp_sa instances/benchmark/large/50-r-e.txt instances/drone_times/tau_kj_50-r-e.txt 2 42
```

O gap é `100 * (encontrado - literatura) / literatura`. `--` indica ausência de solução do algoritmo, inclusive em casos ignorados. Durante a busca, a coluna Encontrado mostra o melhor checkpoint validado da execução atual, e o gap corresponde a esse valor. Se não houver checkpoint recebido, mostra `--`, sem reutilizar o recorde histórico. Com `--list`, a tabela continua mostrando o melhor certificado histórico acumulado. A busca continua partindo do melhor histórico disponível, portanto o resultado atual pode coincidir com ele. Não se copia o valor da literatura para essa coluna.

`N/C` na coluna Gap indica uma referência comprovadamente incompatível com os dados locais: seu valor é menor que um limite inferior calculado diretamente das entradas. Na `126-rc-e`, o cliente 46 está em (14,14), não admite drones e exige no mínimo `2*(14+14)/30*60 = 112` minutos de caminhão. Assim, os UBs 100, 84 e 76 (S=3,4,5) não são alcançáveis com essas entradas. O registro conserva o valor publicado, o limite local e o cliente que o comprova. Os gaps das demais configurações continuam numéricos; passar essa verificação necessária não prova que todos os dados da literatura sejam idênticos.

Em diretórios Windows/OneDrive, bloqueios temporários podem impedir a substituição do JSON. O executor tenta novamente até oito vezes, mantendo a gravação atômica. Se o bloqueio persistir, conserva o arquivo anterior, deixa uma cópia completa `best.<identificador>.tmp` para recuperação e informa seu caminho no erro. Não apague o arquivo anterior para contornar o erro. No WSL, é possível manter o registro no sistema de arquivos Linux:

```sh
mkdir -p "$HOME/pdsvrp-results"
cp -n results/best.json "$HOME/pdsvrp-results/best.json"
python3 scripts/executar_benchmark.py --results "$HOME/pdsvrp-results/best.json"
```

Use o mesmo `--results` ao consultar com `--list`. O bloqueio acompanha o diretório do registro escolhido. Evite executar simultaneamente Windows e WSL sobre o mesmo registro: seus mecanismos de bloqueio não são garantidamente interoperáveis.

`Execucao (s)` mede tempo real com relógio monotônico, desde o lançamento do worker até seu encerramento, incluindo leitura, comunicação e validação dos checkpoints. A linha de encerramento mostra a duração total. `--list` mostra o tempo da última execução registrada, que pode ser diferente da execução que obteve o melhor acumulado. Todas as repetições ficam em `runs` no JSON, com semente, número da repetição e status (concluída, prazo, cancelamento ou erro). Resultados antigos sem medição mostram `--`.

A tabela contém somente instância, melhor referência, encontrado, gap e tempo de execução. O histórico no JSON continua guardando o status de cada execução. Os metadados de tempos da literatura ficam disponíveis em `references/literature_times.json`, sem coluna na tabela.

Sem `--seed`, a semente base vem do horário atual. Para repetir o padrão antigo do lote, use `--seed 42` no mesmo ambiente. A semente efetiva de cada configuração é `(base + 10*clientes + S + 1000003*repeticao) % 2**32`, com repetição começando em zero. Assim, `--seed 42` no lote não significa que todos os workers recebem 42: a `88-c-e/S=2` recebe 924. Na chamada individual com semente explícita, o worker recebe exatamente o valor informado. Windows e Linux podem produzir sequências diferentes de `rand()` com o mesmo número; para comparar versões, mantenha plataforma, compilador, dados e sementes iguais.

## Algoritmo e validação

A construção inicial usa inserção gulosa de clientes distantes e 2-opt. O worker compara essa construção com o melhor certificado histórico da mesma instância e quantidade de caminhões e inicia pela melhor das duas soluções, preservando os horários já validados dos drones. O SA combina troca, transferência entre recursos, alteração de k drones, 2-opt e reinserção. Após 500 tentativas sem melhora global, uma tentativa é substituída por remoção mista de 5% a 15% dos clientes e reinserção gulosa em ordem aleatória, considerando todas as posições de caminhões e todos os k viáveis dos drones. A remoção sorteia entre seleção aleatória, proximidade e contribuição. A cada temperatura faz 500 tentativas e aceita pioras com probabilidade `exp(-delta/T)`. Padrões: alpha=0,99, beta=1,1, gamma=0,95 e temperatura final=0,01. A temperatura inicial é calibrada a partir de 10.

Os drones são escalonados pelo primeiro intervalo viável. Após cinco tentativas sem melhora global, o Branch and Bound refina a ordem e os horários da melhor solução, com k fixo e teto de 100.000 nós. Ele para também quando os drones terminam até o tempo dos caminhões. Atingir esses limites não prova ótimo global.

Cada melhor solução publicada é recalculada integralmente em C e conferida por uma implementação independente em Python antes de ser salva em `results/best.json`. São exigidos cobertura exata dos clientes, retorno implícito ao depósito, número correto de rotas, pares cliente/k permitidos, durações corretas, horários finitos e não negativos, capacidade simultânea da frota e makespan consistente. A validação permanece ativa com `python -O`.

O registro usa substituição atômica, sincronização e bloqueio entre executores. Resultados iguais ou piores não substituem o melhor salvo. O arquivo `.execution.lock` pode permanecer no disco: o bloqueio é liberado pelo sistema quando o processo termina.

`Ctrl+C` interrompe a execução, encerra os workers e preserva os melhores já
salvos. A saída tem código 130 e uma mensagem curta no stderr, sem traceback.
Pode haver intervalos sem novas linhas durante a calibração ou quando não há
melhoras. Para uma execução curta, use `--limit 1 --seconds 10`.

```sh
python3 scripts/verificar_projeto.py
```

No Windows, use `python`. Esse comando compila os testes em diretório temporário, confere os dados contra o ZIP oficial, verifica 90.000 vizinhos nas 180 configurações, compara BB com enumeração exaustiva, testa trajetórias do SA, persistência, cancelamento e saída somente em tabela. Uma execução integrada de um segundo usa registro isolado; o lote completo não é iniciado e os melhores reais não são alterados. O resumo fica em `output/verificacao.json`.

O registro `results/best.json` conserva o melhor certificado validado de cada par instância/S ao longo de todas as execuções. Em 22/11/2026, os históricos locais foram consolidados, recuperando melhorias em 22 configurações. As 180 configurações possuem certificado salvo. Cada repetição parte do melhor disponível no início daquele worker; resultados iguais ou piores não substituem o recorde. Configurações comprovadas continuam ignoradas pelo SA.

## Estrutura e documentação

### Experimento com distância euclidiana

`python scripts/experimentar_metricas.py --seconds 2 --repetitions 3 --workers 4`
compara Manhattan e Euclidiana nos caminhões nas 120 configurações grandes,
com sementes pareadas e validação independente. O script compila cópias em
`output/experimento_metricas`, mantém os tempos oficiais dos drones e grava
CSV, certificados JSONL, resumo e relatório. O executável principal e o registro
`results/best.json` são preservados. O padrão do algoritmo continua Manhattan.

O [relatório de 17/11/2026](docs/auditorias/experimento_metricas_20261117.md)
registra os resultados. A literatura usa Manhattan nos caminhões: diferenças
euclidianas contra os valores publicados são comparações entre variantes,
sem constituir novos recordes. O orçamento de dois segundos é exploratório.

### Experimento com as equações físicas do fundador

`python scripts/experimentar_equacoes.py --seconds 2 --repetitions 3 --workers 4`
recalcula as 60 tabelas físicas e executa as 180 configurações PDSVRP-C mais
as 60 configurações com um caminhão. Compara tabelas oficiais, equações
impressas com preparo de um minuto e a sensibilidade com preparo de um segundo.
As contradições do artigo são explicitadas; a restrição de consumo segue o
texto de no máximo 90% da capacidade. As saídas ficam isoladas em
`output/experimento_equacoes`. O executor retoma registros existentes com
os mesmos parâmetros; use outro `--output` para iniciar um experimento novo.

`python scripts/relatar_equacoes.py` revalida os resultados e gera o
[relatório completo](docs/auditorias/equacoes_completas_20261117.md), incluindo
as diferenças físicas, resultados por configuração e recálculo das mesmas
soluções para separar o efeito das equações do efeito da busca.

| Arquivo | Responsabilidade |
| --- | --- |
| `main.c` | Lançador e worker; emite certificados internos capturados pelo executor |
| `lerInstancias.c` | Leitura, conferência e liberação das entradas |
| `cv.c` | Soluções, custos, validação integral e vizinhanças |
| `drone_bb.c` | Escalonamento guloso e Branch and Bound |
| `SA.c` | Calibração, aceitação e resfriamento |
| `scripts/executar_benchmark.py` | Catálogo, validação independente, execução, registro e tabela |
| `scripts/verificar_*.c`, `test_*.py` | Verificações necessárias para manter a correção |
| `scripts/preparar_literatura.py` | Transcrição auditável dos valores publicados |
| `scripts/validate_instances.py` | Integridade e comparação byte a byte com o ZIP oficial |

Explicação do algoritmo: [docs/algoritmo.md](docs/algoritmo.md). Para gerar uma versão PDF, execute `python scripts/gerar_pdf.py` com ReportLab instalado. A execução do algoritmo usa apenas a biblioteca padrão do Python.

Os relatórios de rastreabilidade física estão em `docs/auditorias/`. Logs, certificados antigos, binários obsoletos e scripts de experimentos pontuais foram removidos. Entradas oficiais, referências, auditoria física reproduzível e testes de correção foram preservados.

### Experimento com remocao e regret-2

`python scripts/experimentar_regret2.py --seconds 2 --repetitions 3 --workers 4`
compara o SA atual, remocao com reparo guloso em ordem aleatoria e remocao com
regret-2 nas 120 configuracoes grandes, com sementes pareadas e validacao
independente de cada checkpoint. Fontes, binarios e certificados ficam em
`output/experimento_regret2`; o registro principal e preservado.

Os perfis experimentais sao selecionados na compilacao por `-DSA_REGRET_MODE=1`
(greedy) ou `=2` (regret-2). Desde a ativação em 22/11/2026, o padrão é `=1` (remoção mista + guloso); `=0` conserva o SA anterior para comparação. Apos 500 tentativas sem
melhora global, uma tentativa e substituida por remocao de 5% a 15% dos clientes
e reparo, submetido ao mesmo criterio de Metropolis. A remocao escolhe entre
selecao aleatoria, proximidade e contribuicao. O regret compara a melhor
insercao entre todas as rotas de caminhoes com a melhor opcao drone entre todos
os k viaveis; clientes sem opcao drone sao reinseridos primeiro.

O ensaio adapta `reconstruirParcialRegretCV` do PDSTSP-C. As alternativas sao
recursos (caminhoes versus drones), e nao as duas melhores posicoes de uma rota.
A verificacao completa inclui `scripts/verificar_regret.c`, que confere o valor
analitico do regret, prioridade sem drone, remocao pareada, cobertura e
viabilidade nas 180 configuracoes. Para recalcular tabelas de um ensaio completo,
use os mesmos argumentos com `--summarize`.


### Outras remocoes e reinsercoes (experimento LNS)

O experimento `scripts/experimentar_lns.py` testa remocao aleatoria,
por proximidade, contribuicao, recurso critico e segmento de rota; reparo em
ordem aleatoria, menor custo global, regret-2/3 entre rotas e insercao com ruido.
Os controles sao o SA atual e o reparo greedy com remocao mista do ensaio anterior.

```powershell
python scripts/experimentar_lns.py --phase screen --seconds 2 --repetitions 2 --workers 4 --output output/lns_triagem_20261122
```

A triagem usa oito instancias distribuidas pelos tamanhos do catalogo, com S=2,5
(16 configuracoes). A escolha fica em `summary.json`, campo `selected`, pela
maior reducao media contra `mista_greedy`. Para confirmar a variante escolhida
em todas as 120 configuracoes grandes e com sementes novas, substitua VARIANTE:

```powershell
python scripts/experimentar_lns.py --phase confirm --seconds 3 --repetitions 2 --workers 4 --seed-base 1729 --variants base,mista_greedy,VARIANTE --output output/lns_confirmacao_20261122
```

O reparo mantem fracao 5%-15%, gatilho de 500 tentativas sem melhora e aceitacao
Metropolis do experimento anterior. `runs.jsonl` guarda certificados e contagens
de reparos concluidos/melhorias do estado atual. Todo checkpoint e validado em C
e independentemente em Python. O custo do reparo entra no orcamento de tempo.
Os fontes ficam congelados em `fontes/`, com hashes no `manifest.json`.
Use `--resume` com os mesmos argumentos para retomar execucoes completas ja
registradas; `--summarize --output DIRETORIO` revalida certificados e recalcula
as tabelas. Destinos existentes nao sao sobrescritos por padrao.

Os operadores sao adaptacoes de familias LNS; nao ha selecao adaptativa de pesos.
`verificar_lns.c`, incluido em `verificar_projeto.py`, testa as 30 combinacoes
basicas em todas as 180 configuracoes, alem dos casos sinteticos analiticos.
Esses ensaios preservaram o algoritmo e o registro de produção. Após sua análise, a remoção mista + guloso foi ativada no executável padrão.

Resultados deste ensaio: [relatorio de remocao e reinsercao de 22/11/2026](docs/auditorias/experimento_lns_20261122.md).

### Consolidar certificados históricos

`python scripts/consolidar_historico.py` faz uma prévia dos certificados em
`output/`, `docs/` e `results/`, revalidando-os com as entradas oficiais.
`python scripts/consolidar_historico.py --apply` incorpora somente melhorias
estritas, preserva o histórico de execuções e cria um backup do registro anterior.
Custos sem certificado e certificados incompatíveis com os dados oficiais não
são importados. A origem de cada melhoria fica no relatório JSON e no certificado.
A consolidação de 22/11/2026 foi aplicada; o próximo lote já usa esses recordes.
O protocolo de retomada Python/C também revalida os certificados antes da busca.
