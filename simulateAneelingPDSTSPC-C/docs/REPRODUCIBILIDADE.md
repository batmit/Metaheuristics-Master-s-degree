# Compilação, testes e reprodução

## Ambiente

O projeto requer GCC com C11. Python 3.9+ é usado nos scripts de teste e análise;
eles usam a biblioteca padrão. Os comandos abaixo partem da pasta que contém
`main.c`. Os tempos dependem da máquina; os arquivos de proveniência registram
o compilador e o ambiente dos lotes originais.

## Perfil atual e testes

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic main.c cv.c lerInstancias.c SA.c -lm -o benchmark.exe
python tests/executar.py
```

O perfil padrão habilita regret-2 e B&B periódico da elite após cinco níveis
sem melhora. O B&B final está desligado. A suíte executa 18 testes C e a integração
de persistência do CSV em pastas temporárias. O programa principal usa uma
semente baseada no relógio; seus lotes não são um protocolo de sementes fixas.

## Uma execução com semente e variante explícitas

```powershell
New-Item -ItemType Directory -Force tmp
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_portfolio.exe
.\tmp\benchmark_portfolio.exe small 24-rc-c 47 8
```

Argumentos: grupo, instância, semente e modo. Use 0 para a base anterior,
8 para regret-2 e 9 para bloco dos drones. A saída JSON contém rota,
missões, tempos, estatísticas e trilha. O runner não altera o relatório de
recordes. Não force um quinto argumento opcional, pois ele desativa macros
e retomadas antigas e muda o controle experimental.

Com o sétimo argumento (controle do B&B final), o runner desliga o B&B
periódico para preservar a ablação do artigo de 01/12/2026. O oitavo
argumento controla explicitamente o B&B periódico; o ensaio do retorno usa
`8 0 0 0/1` após instância e semente.

Sementes iguais são reproduzíveis no mesmo ambiente quando o limite de
parede não interfere. `rand()` depende da implementação C; compiladores e
plataformas diferentes não garantem a mesma trajetória.

## Reproduzir os lotes publicados

Cada relatório inclui seus comandos e parâmetros. Os scripts
`tests/comparar_*.py` gravam resultados nos diretórios declarados em `OUT`.
Para manter as evidências originais, execute uma reprodução em uma cópia
separada do projeto ou altere o destino antes de iniciar um novo lote.

Para reproduzir uma versão histórica, use a cópia das fontes em
`resultados/experimento_*/fontes/` sobre uma cópia separada do projeto,
mantendo as instâncias canônicas. Confira os hashes e parâmetros da
proveniência antes de compilar. O código ativo pode ter evoluído desde o
lote; não substitua os snapshots pelos arquivos atuais.

Exemplo do lote mais recente, em uma cópia separada:

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_perturbacao.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_bloco_drone.exe
python tests/comparar_bloco_drone.py
python tests/repetir_inicio_bloco.py
```

O primeiro comando requer `tmp/` existente. O script de remedição preserva
a primeira passagem e repete seis triplas; não reutilize esse diretório para
uma segunda reprodução. Consulte o relatório para interpretar as 108 buscas
analisadas e as 18 medições adicionais.

## Como conferir uma solução

`validar()` em `tests/comparar_bb5.py` lê diretamente as coordenadas e matrizes
oficiais e verifica:

1. Cada cliente aparece exatamente uma vez entre caminhão e drones.
2. A rota usa distância Manhattan e a velocidade da entrada, em minutos.
3. Cada duração de missão coincide com `tau_kj` para o cliente e k escolhidos.
4. A capacidade simultânea respeita o tamanho da frota.
5. O makespan é o máximo dos tempos dos dois recursos.

As trilhas são verificadas por `checar_trilha()` em
`tests/comparar_perturbacao.py`. Não confunda viabilidade de um certificado
com prova de otimalidade.

## Interpretação dos resultados

O gap é `100*(makespan/referencia_2025 - 1)`. A referência é o valor
arquivado em `instances/pdstsp-c/referencias.csv`, não uma consulta contínua
aos melhores resultados atuais da literatura. O CSV de produção acumula
recordes, enquanto os experimentos preservam cada execução e semente.

Para comparar operadores, use pares de instância/semente com controles e
orçamento equivalentes. Separe tempo total do SA, custo direto do operador,
melhoria imediata de uma proposta e melhoria da solução final.
