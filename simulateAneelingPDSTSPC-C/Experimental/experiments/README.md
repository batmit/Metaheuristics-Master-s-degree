# Infraestrutura experimental do PDSTSP-C (artigo SBPO)

Gera, de forma automatizada, reprodutível e retomável, todos os resultados
computacionais do artigo e os consolida em **um único arquivo**:

```
experiments/results/<perfil>/resultados_artigo_pdstspc.json
```

Para o artigo, use o perfil `full`:
`experiments/results/full/resultados_artigo_pdstspc.json`.

Os algoritmos **não foram reimplementados**: o motor `pdstspc_exp` compila e
chama diretamente `SA.c`, `cv.c` e `lerInstancias.c` da raiz. A validação das
soluções usa código independente (`src/exp_validador.c` e
`scripts/validacao_py.py`), que lê os arquivos oficiais por conta própria.

## 1. Requisitos

- GCC com C11 (Linux/macOS: gcc ou clang; Windows: MinGW-w64, o mesmo usado no projeto).
- Python 3.9+ (somente biblioteca padrão). SciPy é opcional: usado apenas no
  teste que confere o módulo estatístico.
- `make` é opcional (no Windows, use os comandos `python ...` abaixo).

## 2. Compilar

Na raiz do projeto:

```bash
make experiments                              # Linux/macOS/Git Bash
python experiments/scripts/compilar.py        # Windows (PowerShell) ou qualquer sistema
```

Cria `experiments/bin/pdstspc_exp[.exe]`, `bin/build_info.json` (compilador,
flags, hashes) e os lançadores `executar_experimentos` e `exp_*` (versões `.cmd`
para Windows). O executor também compila automaticamente se o motor não existir.

## 3. Executar

```bash
# Linux/macOS (Windows: troque por  experiments\bin\executar_experimentos.cmd ...)
./experiments/bin/executar_experimentos --profile quick
./experiments/bin/executar_experimentos --profile standard
./experiments/bin/executar_experimentos --profile full
./experiments/bin/executar_experimentos --profile full --resume
./experiments/bin/executar_experimentos --profile full --consolidate-only
```

Equivalente sem lançadores: `python experiments/scripts/executar_experimentos.py --profile full --resume`.

**Comando único para os resultados definitivos** (cria a pasta na primeira vez e
retoma nas seguintes):

```bash
python experiments/scripts/executar_experimentos.py --profile full --resume
```

Outras opções: `--only ablacao,vizinhancas` (categorias isoladas), `--listar`
(conta as tarefas sem executar), `--paralelo N` (execuções simultâneas;
o padrão 1 é o recomendado para tempos comparáveis, e o valor usado é
registrado), `--repetir-falhas`, `--nova-execucao` (arquiva a pasta e
recomeça), `--results-dir PASTA`, `--sem-consolidar`.

Cada categoria também tem um lançador: `exp_validacao`, `exp_instancias`,
`exp_construtivos`, `exp_calibracao`, `exp_comparacao`, `exp_branch_bound`,
`exp_ablacao`, `exp_vizinhancas`, `exp_convergencia`, `exp_sensibilidade` e
`exp_estatistica` (só consolida). Exemplo: `./experiments/bin/exp_ablacao --profile full`.

## 4. Perfis e custo

| Perfil | Instâncias | Sementes (estocásticos) | Tarefas | Estimativa (VM de 2 vCPU usada no teste) |
|---|---|---|---:|---:|
| quick | 3 de avaliação + 2 de calibração | até 3 | 297 | 1,5 min (medido) |
| standard | 20 + 8 de calibração | 10 (comparação) | ≈5.700 | ≈2,8 h |
| full | 60 (12 também usadas na calibração) | 30 (comparação), 10 (calibração/ablação) | ≈36.000 | ≈17,9 h (pior caso) |

Para estimar na sua máquina (mede ~4 min e reestima):

```bash
python experiments/scripts/estimar_custo.py --medir --profile full
```

As hipóteses da estimativa ficam em `experiments/results/estimativa_custo_full.json`.
Parcelas do FULL (estimativa): comparação 7,9 h (inclui o regime de tempo
igual com 30 sementes), ablação 6,4 h (inclui 5 variantes com orçamento igual,
10 sementes), calibração 1,8 h, vizinhanças 1,0 h, demais < 1 h. As sementes da
comparação principal não devem ser reduzidas; se precisar encurtar, a alavanca
mais neutra é `"experimentos": {"ablacao": {"orcamento_igual": {"sementes": 5}}}`
em `perfil_full.json` (≈ −1,6 h).

## 5. Configuração (sem recompilar)

- `config/base.json`: todos os valores padrão comentados (sementes, conjuntos de
  instâncias, algoritmos, etapas da calibração, variantes da ablação, cenários
  de sensibilidade, nível de significância etc.).
- `config/perfil_*.json`: apenas o que muda em cada perfil (mesclagem profunda;
  um dicionário com `"__substituir__": true` substitui o da base).
- Parâmetros do SA são passados por `--param nome=valor` ao motor; os nomes são
  os campos de `ParametrosSA` (`SA.h`).

## 6. Decisões metodológicas do perfil definitivo (FULL)

- **Critério de calibração (`selecao.modo = "ranking"`)**: entre as configurações
  elegíveis de cada etapa, escolha lexicográfica por (1) menor rank médio de
  Friedman sobre o RPD‑BKS médio por instância; (2) menor RPD médio; (3) maior
  robustez (menor desvio padrão médio do RPD entre sementes, por instância);
  (4) menor tempo médio como desempate. Empate total mantém a incumbente.
  Friedman e Wilcoxon (vencedora × incumbente) são registrados, mas **não
  exigidos**. Só é elegível a configuração com todas as execuções concluídas,
  viáveis pelos dois validadores e com makespan consistente. O critério
  conservador original continua disponível (`"modo": "conservador_wilcoxon"`).
- **Tempo igual**: o orçamento cobre construção inicial, calibração de T0,
  busca, hibridizações e reinícios. O tempo restante é recalculado após cada
  construção e antes de cada SA; o JSON registra orçamento solicitado, tempo
  consumido, excedente e cada reinício. Operações não interrompíveis
  (construção NN2OPT, avaliação atômica de um movimento, macros LNS, B&B final
  opcional) estão listadas em `conformidade_orcamento`.
- **Instâncias**: as 60 são avaliadas (comparação com a literatura) e há
  tabelas e testes completos para as 48 fora da calibração — que **não** são um
  conjunto externo independente (todas foram usadas no desenvolvimento anterior).
- **B&B**: o JSON distingue quatro escopos de otimalidade — roteamento do
  caminhão para conjunto fixo, quantidades de drones sob ordem fixa,
  escalonamento sem restrição de ordem (enumeração independente) e PDSTSP‑C
  completo (apenas enumeração das instâncias minúsculas ou igualdade com um
  limite inferior válido). O B&B dos drones não é tratado como exato para o
  escalonamento geral; seu limite inferior reportado é o de carga.
- **Frota**: níveis {1..5} ∪ {25, 50, 75 % da frota original}, sem duplicatas;
  a instância original (100 %) é a referência. `tau_kj` só é truncada (k ≤ m').
- **Ablação**: cada variante é classificada como remoção, adição ou
  substituição; os parâmetros efetivos são conferidos contra os anunciados; as
  ativações de cada componente são contadas e as comparações restritas às
  instâncias em que o componente foi de fato usado; 5 variantes também com
  orçamento igual.

## 7. Continuidade e tolerância a falhas

- Cada execução é um processo; o resultado é gravado **imediatamente**
  (`results/<perfil>/brutos/<categoria>.jsonl`, com `fsync`).
- Retomada: pula tarefas concluídas (identificador = hash da definição completa
  da tarefa). Falhas e timeouts são registrados e não interrompem o lote.
- `manifest.json` guarda a versão da infraestrutura e os hashes da configuração
  efetiva, das fontes C (algoritmo + motor), dos scripts Python que definem as
  tarefas e das configurações, dos scripts de análise/estatística e das 60
  instâncias. Na retomada, qualquer diferença na parte de execução é
  **recusada** com mensagem explícita; mudanças só nos scripts de análise são
  permitidas e registradas como aviso. Cada registro bruto leva a
  `versao_infra`, e a consolidação acusa versões misturadas.
- O status de cada categoria compara identificadores **únicos** esperados
  (`results/<perfil>/esperadas/`) com os concluídos.
- `progresso.json` mostra o estado de cada categoria; uma trava impede duas
  execuções na mesma pasta.
- Ctrl+C interrompe com segurança; depois use `--resume`.
- O JSON final é produzido mesmo com experimentos parciais (o status de cada
  categoria fica em `status_experimentos`).

## 8. O que cada categoria faz

| Categoria | Conteúdo |
|---|---|
| validacao | testes unitários do validador (casos inválidos fabricados), Held-Karp × força bruta, escalonamento exato × força bruta, exato do PDSTSP-C × força bruta, módulo estatístico × SciPy, **regressão bit a bit** fontes originais × instrumentadas, e ótimos exatos (enumeração completa) de instâncias truncadas de 5 a 12 clientes comparados aos métodos do projeto |
| instancias | caracterização das 60 instâncias (elegibilidade, pesos, distribuição de k mínimo, espaço, parâmetros físicos, limite inferior próprio, hashes, referências) |
| construtivos | NN2OPT (determinístico), GULOSO e REGRET2 (estocásticos) |
| calibracao | 7 etapas (fatorial α × saMax; depois um fator por vez) em 12 instâncias de calibração, 10 sementes próprias, seleção por ranking (configurável; ver seção 6) |
| comparacao | SA_PURO, SA_HIBRIDO (perfil padrão) e SA_HIBRIDO_CALIBRADO (se diferente) com critérios de parada originais e com **tempo igual** (reinícios até esgotar o orçamento); construtivos entram nas tabelas |
| branch_bound | B&B do caminhão (× Held-Karp), B&B dos drones com limites de nós, **efeito da ordem fixa** (× escalonamento exato em todas as ordens), TSP de todos os clientes, refino conjunto, limites inferiores |
| ablacao | 14 variantes (remoção/adição/substituição) do algoritmo completo, com verificação de parâmetros e contagem de ativações; 5 também com orçamento igual (sem regret-2, reparo guloso, sem B&B, com B&B final, com B&B do caminhão, sem macros, sem retomadas, sem pesos adaptativos, sem grupos, inicial regret-2/guloso, sem hibridização) |
| vizinhancas | estatísticas por estrutura (instrumentadas) e o algoritmo com/sem cada uma das 7 estruturas locais |
| convergencia | trilhas por nível de temperatura e por nova melhor solução; curvas agregadas (média, mediana, quartis) por tempo e por avaliações |
| sensibilidade | frota 1–5 e 25/50/75/100 % da original, número de clientes, % elegíveis, limite de colaboração (k máx.), velocidade do caminhão — instâncias derivadas marcadas como modificadas |

Experimentos não aplicáveis (justificados no JSON): B&B integrado do problema
completo (não existe no código), outras metaheurísticas, construção aleatória,
sensibilidade a peso/energia/capacidade (exigiria recalcular `tau_kj`).

## 9. Estrutura

```
experiments/
  src/           motor C (pdstspc_exp.c), validador e exatos independentes, utilitários
  include/
  config/        base.json e perfis
  scripts/       executor, consolidação, estatística, validação Python, instâncias derivadas, estimativa
  tests/         testes (estatística × SciPy, motor, regressão) e fontes originais preservadas
  bin/           motor compilado e lançadores
  results/<perfil>/
      manifest.json, progresso.json, calibracao_estado.json
      brutos/*.jsonl              resultados individuais (checkpoint)
      instancias_derivadas/       instâncias sintéticas/modificadas + manifesto com hashes
      resultados_artigo_pdstspc.json
```

## 10. Testes

```bash
make experiments-test     # ou, individualmente:
python experiments/tests/teste_estatistica.py
python experiments/tests/teste_regressao_original.py      # compila fontes originais e atuais
python experiments/tests/teste_motor.py
python tests/executar.py  # suíte original do projeto
```

Observação: `tests/test_relatorio.py` (suíte original) só funciona no Windows,
porque `main.c` muda para a pasta do executável apenas no Windows; em Linux o
teste lê e grava o `resultados/relatorio.csv` real do projeto. Não execute essa
suíte em Linux sem um backup desse arquivo.

## 11. Alterações no código original

Todas sem efeito na trajetória com os valores padrão (verificado pela regressão
bit a bit em `tests/teste_regressao_original.py`; as fontes originais estão em
`tests/fontes_originais/` com SHA-256):

1. `SA.c`: `relogioSA` usa `CLOCK_MONOTONIC` em POSIX (no Windows já era QPC).
2. `SA.h/SA.c`: contadores extras em `EstatisticasSA`; observadores opcionais
   (`observarMovimento`, `observarMelhoria`); máscara de operadores
   desativados e teto de avaliações (`maxAvaliacoes`), desligados por padrão.
3. `cv.h/cv.c`: `ResultadoBB` com nós podados, atualizações do incumbente e
   tempo até o melhor; peso zero desativa um operador (antes era inválido).
4. `cv.c`: assinaturas alinhadas a `cv.h` (aviso `-Warray-parameter` do GCC ≥ 11).

## 12. Enviar para análise

Envie apenas `experiments/results/full/resultados_artigo_pdstspc.json`. Ele é
autocontido: metodologia, ambiente, configuração, sementes, instâncias,
referências, resultados individuais (formato colunar), estatísticas, testes,
tabelas, dados para gráficos, soluções representativas (rota e escalonamento
com identificação dos drones), falhas, limitações, status e dicionário de campos.
