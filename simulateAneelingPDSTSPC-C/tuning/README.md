# Configuração automática com irace

## Escopo da primeira corrida

O runner executa uma instância por processo, fixa o modo de perturbação 8 e
ajusta oito parâmetros do SA e do gatilho regret-2. O orçamento do algoritmo é
fixo em 30 segundos por chamada, incluindo a calibração feita por
`resolverComCalibracaoSA`. A temperatura inicial é calibrada pelo código e por
isso não faz parte do espaço de busca. `configurations.txt` fornece o perfil
atual como configuração inicial.

O custo devolvido ao irace é `makespan / ub_2025`, que deve ser minimizado. O
runner também devolve o tempo de execução em segundos. A referência de 2025 é
um limite superior publicado; o custo não deve ser descrito como gap de
otimalidade quando a instância não tem ótimo provado.

## Instâncias

`instances-train.txt` tem 48 instâncias, seis pequenas e seis grandes ficam
reservadas em `instances-validation.txt`. A separação é estratificada por
tamanho e determinística. **Essa validação não é um holdout histórico
intocado**: todas as instâncias do projeto já participaram de experimentos e
decisões anteriores. Para alegações de generalização fortes, será necessário
um conjunto externo de instâncias ou tratar o artigo como estudo do benchmark
conhecido, reportando o processo de desenvolvimento por completo.

O irace é estocástico. Por padrão, compara configurações na mesma combinação
instância/semente, o que ajuda a controlar o ruído. O runner usa a semente que
recebe e não lê nem modifica `resultados/relatorio.csv`.

## Dependências e compilação

É necessário instalar R e o pacote `irace` uma vez:

```powershell
Rscript -e "install.packages('irace', repos='https://cloud.r-project.org')"
```

Compile o runner com GCC a partir da raiz:

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tuning/target_runner.c SA.c cv.c lerInstancias.c -lm -o tuning/target_runner.exe
```

Crie a pasta de execução antes de iniciar, como exigido pelo irace:

```powershell
New-Item -ItemType Directory -Force tuning/exec
```

Com `irace` no `PATH`, inicie da raiz do projeto:

```powershell
irace --scenario tuning/scenario.txt
```

Se `Rscript` estiver acessível, mas `irace` não estiver no `PATH`, a mesma
chamada pode ser feita diretamente pelo pacote:

```powershell
Rscript -e "library(irace); irace_cmdline(c('-s','tuning/scenario.txt'))"
```

O orçamento inicial é 1.200 chamadas-alvo, serial, para limitar contenção e
facilitar a repetição. A duração real depende do tempo de cada busca. Antes da
corrida completa, recomenda-se um piloto reduzido para confirmar os arquivos e
a interface com a instalação local do irace.

## Análise e validação

Após a corrida, inspecione `tuning/irace.Rdata` e as configurações elite. Não
altere o perfil padrão com base apenas no melhor valor do treino. Reavalie o
perfil atual e as configurações finalistas em `instances-validation.txt`, com
sementes independentes e orçamento comum de 30 segundos; mantenha esse conjunto
fora de novas rodadas de configuração. Reporte makespan, desvio à referência,
tempo, dispersão por instância e comparações pareadas.

Se posteriormente for necessário configurar também o operador, faça uma
segunda corrida categórica separada ou um desenho explicitamente hierárquico.
Não misture essa escolha com a primeira corrida numérica, para preservar a
interpretação do efeito dos parâmetros do regret-2.
