# Auditoria de decisões históricas retiradas do perfil ativo

Concluída em 02/12/2026. Foram comparados o código ativo, os snapshots do ZIP
`historico/pesquisas_e_versoes_anteriores.zip` e os relatórios experimentais.
O SHA-256 de nove entradas usadas nesta auditoria foi confirmado contra o
`MANIFESTO.json` do ZIP. O diagnóstico adicional de grupos usa o código ativo
com uma única flag alterada e certificados validados independentemente.

## Achados

| Decisão anterior | Estado atual | Avaliação |
|---|---|---|
| B&B periódico da elite, após cinco níveis estagnados | Restaurado em 02/12 com contador próprio | A retirada anterior eliminou melhoras diretas reais. A ablação atual de 24 pares: 4 vitórias, 18 empates, 2 derrotas; gap médio 4,162% → 3,743%. [Ensaio](RETORNO_BB_OUTUBRO.md). |
| Grupos ativados seletivamente para `67-c-c` | `movimentosGrupo=true` para todas as instâncias em `parametrosSARapido()` | **Guarda seletiva perdida sem evidência favorável à ativação geral.** Há evidência histórica forte de prejuízo na `165-r-c` e um novo sinal desfavorável no código atual. |
| Resfriamento conforme o tempo disponível | Ausente; o perfil atual usa `temperatura *= alpha` e pode terminar antes de 30 s | **Candidato a reavaliar**, sobretudo nas instâncias grandes. A comparação antiga favorável alterou quatro mecanismos juntos; não prova efeito isolado do resfriamento. |
| Reparo dirigido, cadeias, filtros de rota/carga e CP-SAT para `165-r-c` | Fora do código ativo | Retirada justificada como parte do perfil rápido sob critério explícito de tempo. Os registros não comprovam que o pacote melhorava o resultado final sob controle pareado suficiente. |

## Guarda dos movimentos em grupo: regressão mais concreta

O estudo histórico `resultados/experimento_melhorias_67/relatorio.md` incorporou
grupos inicialmente **somente para `67-c-c`**. Na confirmação de 100 sementes,
grupos venceu o controle em 95, empatou em 5 e não perdeu nessa instância.
Depois, `resultados/grupos_quatro_100/relatorio.md` testou 100 pares em cada
uma das quatro instâncias abertas. Na `165-r-c`, grupos venceu 29, empatou 14
e perdeu 57, elevando a média de 186,20 para 189,11 min. Na `167-r-e`, foram
40/8/52; na `181-r-e`, 39/10/51. A `67-c-c` continuou favorável: 95/5/0.

Apesar disso, o perfil ativo define `movimentosGrupo=true` para todos os
casos em `SA.c`. Para conferir a relevância hoje, compilei duas cópias do
perfil atual que diferem **somente** nessa flag, ambas com regret-2 e B&B
periódico. Foram 4 instâncias × 2 sementes × 2 tratamentos, teto de 30 s,
execuções sequenciais com ordem alternada e 16 certificados validados.

| Instância | Sementes | Sem grupos | Com grupos |
|---|---|---|---|
| `67-c-c` | 11, 29 | 76, 76 | 76, 76 |
| `165-r-c` | 11, 29 | 160, 164 | 168, 164 |
| `167-r-e` | 11, 29 | 184, 188 | 188, 192 |
| `181-r-e` | 11, 29 | 230, 224 | 228, 225 |

No agregado: grupos venceu **1**, empatou **3** e perdeu **4** pares. A
amostra nova é pequena; o resultado de 100 pares histórico pertence a outra
configuração. Juntos, os dois conjuntos tornam injustificada a ativação
global sem uma confirmação ampla do perfil atual. A decisão a testar a seguir
é grupos ligados apenas na `67-c-c` versus grupos globais, com mais sementes
e orçamento igual. Os arquivos de medição, hashes e fontes congeladas estão
em `resultados/auditoria_historico_20261202/`.

## Resfriamento por tempo: potencial perdido, efeito ainda não isolado

O arquivo `resultados/alteracoes_1_2_6_7/resfriamento_tempo/relatorio.md`
documenta que a primeira versão de quatro melhorias (troca bidirecional,
reconstrução parcial, calibração mista e elite diversa) piorou `167-r-e` e
`181-r-e` sob teto de 10 s. O ajuste `resfriamentoPorTempo=true` fez a
temperatura chegar à final no prazo restante. Em nova comparação pareada de
10 sementes por instância, o pacote ajustado obteve 10/0/0 vitórias/empates/
derrotas na `165-r-c`, 9/1/0 na `167-r-e` e 9/1/0 na `181-r-e`; `67-c-c`
empatou em todos os 10 pares. **Isso mede o pacote, não o resfriamento isolado.**

Em 06/11, a avaliação de velocidade passou ao resfriamento geométrico e
retirou B&B periódico e reparos dirigidos/CP-SAT do perfil rápido. Sua
confirmação com 12 pares e teto de 30 s mediu a versão antiga melhor em 4,
a rápida melhor em 2 e 6 empates; a rápida consumiu 86,95% menos tempo total.
A mudança atendeu ao critério predefinido de pelo menos 60% de redução de
tempo e no máximo 2% de piora média relativa. Portanto **não foi um descarte
sem justificativa de velocidade**, mas a comparação não identificou qual
recurso respondia pelos quatro pares perdidos. Antes de reativar o
resfriamento, é necessário um teste isolado no código atual.

## Reparo dirigido e CP-SAT: retirada não demonstrada como erro

O reparo especial da `165-r-c` tinha cadeias entre recursos, filtros de
limites inferiores e até duas chamadas de CP-SAT. Na comparação inicial de
três sementes, o perfil novo produziu 164, 164, 164, contra 164, 161, 172
do anterior: média ligeiramente menor, porém melhor resultado pior. Oito
chamadas CP-SAT terminaram por prazo sem solução nova nesse lote. Em 100
execuções posteriores do perfil novo, houve 10 soluções de 160, nenhuma
abaixo, e apenas 4 sucessos do CP-SAT em 200 chamadas; não há controle
pareado de 100 sementes nessa campanha. O pacote foi desativado na busca
rápida para reduzir custo. A evidência não permite chamar essa retirada de
erro nem atribuir os resultados ao CP-SAT isoladamente.

## Recursos que continuaram disponíveis

A calibração mista, a elite diversa e as transferências em grupo permanecem
no código ativo. O B&B final e o B&B do caminhão seguem como opções, embora
desligados no perfil padrão; não foram apagados. Recomendações antigas como
usar a carga mínima `k × tau` como incumbente do B&B eram propostas de
investigação, não uma implementação comprovada que foi retirada.

## Fontes principais no ZIP

- `resultados/experimento_melhorias_67/relatorio.md`
- `resultados/grupos_quatro_100/relatorio.md`
- `resultados/alteracoes_1_2_6_7/resfriamento_tempo/relatorio.md`
- `resultados/alteracoes_1_2_6_7/resfriamento_tempo/comparacao.json`
- `resultados/avaliacao_velocidade_20261106/relatorio.md`
- `resultados/avaliacao_velocidade_20261106/fontes_antes/SA.c` e `SA.h`
- `resultados/implementacao_reparo_165_20261028/relatorio.md`
- `resultados/165_r_c_novo_100x_30s_20261028/relatorio.md`
