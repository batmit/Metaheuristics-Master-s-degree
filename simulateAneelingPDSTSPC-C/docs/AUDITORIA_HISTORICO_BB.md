# Auditoria do ganho histórico com B&B

Concluída em 01/12/2026. Fonte primária: `historico/pesquisas_e_versoes_anteriores.zip`.
Atualização de 02/12/2026: o ensaio pareado de B&B periódico no código atual
foi realizado; ver [o resultado](RETORNO_BB_OUTUBRO.md). A conclusão abaixo
descreve o estado da evidência na data original desta auditoria.
As entradas consultadas abaixo tiveram SHA-256 confirmado contra `MANIFESTO.json`
do próprio arquivo. Os resultados deste documento não são um novo ensaio.

## Resultado principal: havia ganhos globais

Em 26/10/2026, `resultados/diagnostico_abertas/resumo_diagnostico.json`
registrou **cinco eventos de melhora do melhor makespan global atribuídos ao
refinamento da elite por B&B**, em sete trajetórias instrumentadas:

| Instância | Gatilhos | Refinamentos aplicados | Buscas B&B efetivas | Melhoras globais via B&B | Nós |
|---|---:|---:|---:|---:|---:|
| `20-c-c` | 210 | 10 | 7 | **2** | 7.140 |
| `67-c-c` | 215 | 6 | 5 | **1** | 0 |
| `105-rc-e` | 201 | 12 | 8 | 0 | 40.000 |
| `154-c-c` | 214 | 1 | 1 | 0 | 0 |
| `165-r-c` | 196 | 6 | 6 | **2** | 21.430 |
| `167-r-e` | 204 | 8 | 8 | 0 | 80.000 |
| `181-r-e` | 202 | 1 | 1 | 0 | 10.000 |
| **Total** | **1.442** | **44** | **36** | **5** | **158.570** |

O contador foi auditado em `resultados/diagnostico_abertas/SA_instrumentado.c`:
logo após `refinarEliteComHistoricoSA`, compara o melhor makespan da elite com
o valor anterior e incrementa `bb_global_gains` somente se houve redução.
Portanto, não se trata de redução do tempo de um recurso sem efeito no objetivo.
São cinco **eventos**, em três instâncias, não cinco vitórias em um experimento
pareado com B&B desligado. A instrumentação reportou 34 certificados de
ensaios complementares validados independentemente e não alterou o algoritmo
de produção; o conjunto de sete trajetórias foi escolhido para diagnóstico.

Há um detalhe de atribuição: na `67-c-c` o contador registra uma melhora
global com **zero nós explorados**. A implementação de B&B constrói incumbentes
antes de abrir a árvore e reutiliza resultados em histórico. Assim, essa
melhora pertence ao mecanismo de refinamento associado ao B&B, mas os dados
não sustentam atribuí-la à exploração de ramos. Os dois ganhos da `20-c-c` e
os dois da `165-r-c` ocorreram em trajetórias com nós explorados; o agregado
não informa quais chamadas individuais produziram cada ganho.

## O que mudou entre outubro e novembro

**Outubro:** `parametrosSAPadrao()` tinha `bbPeriodico=true`,
`niveisSemMelhoraBB=5` e `maxNosBB=10000`. A chamada vinha após cinco
**níveis de temperatura** sem melhora do melhor global. Cada nível tinha até
500 propostas. O B&B escolhia uma solução elegível da elite, exigia drones
como gargalo e consultava um histórico para evitar ou reutilizar buscas.
Se refinava o melhor global, o SA voltava a partir da solução melhorada.

**06/11:** o perfil rápido passou a usar `bbPeriodico=false` e
`refinoFinalBB=true`: uma oportunidade final, apenas sobre a melhor solução.
O relatório da avaliação de velocidade mediu 12 pares de quatro instâncias
abertas com teto de 30 s: versão anterior melhor em 4, rápida melhor em 2 e
empate em 6, com redução de 86,95% no tempo total da rápida. Essa comparação
mudou também parada, macros e outros mecanismos; **não isola o efeito do B&B**.

**19/11:** o experimento denominado BB5 implementou outra política:
`estagnacaoRecursoBB=5` após cinco **propostas individuais** sem melhora do
tempo de cada recurso corrente, para caminhão e drones, sem cache. Houve
milhares de chamadas e uso de cerca de 97–99% do tempo nos B&B. Sob teto de
1 s, foi pior em 46 de 60 pares; sob 2 s, pior em 35 de 36. Esse resultado
desfavorável não refuta o ganho da política de outubro: a frequência, o
gatilho, o recurso refinado e o uso de histórico são diferentes.

## Relação com os experimentos recentes

O experimento unidirecional de 19/11 registrou 21 reduções diretas de
makespan em candidatas pelo B&B imediato e uma melhora de solução final de
69 para 68 pelo B&B final. A última foi reproduzida com o código atual e
alternância apenas da flag final; ver `docs/ANALISE_BB_MAKESPAN.md`.

A ablação do artigo de 01/12 manteve somente o B&B final. Nas 36 execuções da
base e 36 com regret-2, foram quatro chamadas finais no total e nenhuma
melhora de makespan. Ela testa o **perfil atual**, não o B&B de elite após
cinco níveis de outubro. Logo, a frase “o B&B não gerou melhora” era falsa
para o histórico e só cabe quando vinculada à ablação específica.

## Conclusão para o artigo

Há evidência operacional de que o B&B ajudou a busca em configurações
anteriores: cinco reduções do melhor global no diagnóstico de outubro, mais a
redução final reproduzida e as melhoras de candidatas no experimento
unidirecional. Ainda falta um ensaio **pareado com orçamento igual** que isole
o B&B de elite histórico no perfil atual com regret-2. Até esse ensaio, não
usar as cinco melhoras como estimativa de ganho médio do híbrido proposto.
O próximo protocolo deve comparar SA+regret-2 com e sem B&B de elite acionado
por níveis, usando o mesmo teto de 30 s, sementes, instâncias e validação.

## Entradas auditadas no ZIP

- `resultados/diagnostico_abertas/resumo_diagnostico.json`
- `resultados/diagnostico_abertas/SA_instrumentado.c`
- `resultados/diagnostico_abertas/execucoes_instrumentadas.txt`
- `resultados/diagnostico_abertas/analise_causas.md`
- `resultados/avaliacao_velocidade_20261106/relatorio.md`
- `resultados/avaliacao_velocidade_20261106/fontes_antes/SA.c`
- `resultados/avaliacao_velocidade_20261106/fontes_depois/SA.c`

Fora do ZIP: `docs/experimento_bb5_20261119.md`,
`resultados/experimento_bb5_20261119/resumo.json` e
`docs/experimento_unidirecional_20261119.md`.
