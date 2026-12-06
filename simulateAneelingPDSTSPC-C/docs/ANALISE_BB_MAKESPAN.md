# O B&B melhorou o makespan? Auditoria dos mecanismos e experimentos

Sim. A afirmação anterior de que o B&B não melhorou o makespan é válida
**somente para a ablação principal do artigo de 01/12/2026**. Há uma melhora
final direta e 21 melhoras de candidatas em um experimento anterior com uma
variante diferente. A [auditoria do histórico](AUDITORIA_HISTORICO_BB.md)
identificou também **cinco melhoras do melhor global** por refinamento da elite
em outubro. Esta nota separa os mecanismos e os desfechos.

## Qual B&B está sendo medido

1. **B&B final dos drones, perfil padrão:** depois do SA, sobre a melhor
   solução, tenta alterar as quantidades de drones mantendo atribuição e ordem
   das missões. Só entra se `tempoDrones > tempoCaminhao`. Seu contador
   `bb_final_melhorias` registra melhora do makespan final.
2. **B&B imediato dos drones, modo experimental 6:** depois de uma transferência
   caminhão → drones, refina a candidata antes de decidir se o kick será
   aceito. `bb_pos_melhorias_makespan` conta melhoras da **candidata**, que não
   equivalem a melhoras da solução final.
3. **B&B periódico de caminhão/drones, variante BB5:** atua durante a busca.
   Pode reduzir tempos dos recursos correntes, mas altera o orçamento restante
   e a trajetória do SA. Os contadores de melhora de recursos não devem ser
   lidos como vitórias finais contra o controle.
   É diferente do B&B histórico de outubro, acionado após cinco **níveis** e
   aplicado à elite com cache; ver a auditoria acima.
4. **B&B final do caminhão:** experimento isolado que reordena a rota do
   caminhão, deixando as missões dos drones fixas. Não faz parte do perfil
   padrão do artigo.

## Evidência por protocolo

| Protocolo | Melhoras diretas de makespan pelo B&B | Efeito final comparativo |
|---|---:|---|
| Artigo 2026: 36 pares SA/SA+B&B e 36 pares SA+regret-2/com B&B | 0 em quatro chamadas finais | 36 empates em cada comparação com/sem B&B |
| Experimento unidirecional 2026: modo 6 | 21 candidatas após 74 chamadas imediatas; **1 solução final** após uma chamada final | Modo 6 vs modo 5: 8 vitórias, 24 empates, 4 derrotas em 36 pares; a trajetória difere |
| B&B final do caminhão, 84 soluções SA | 0 após 168 refinamentos, com dois limites | 0/84 melhoras de makespan em ambos os limites |
| BB5 periódico | milhares de reduções dos tempos de recursos correntes | Com teto de 1 s: 0 vitórias, 14 empates, 46 derrotas; custo do B&B reduz a exploração |

Os totais de protocolos distintos não devem ser somados como observações
independentes. O B&B do caminhão e o dos drones resolvem subproblemas
diferentes. No BB5, o resultado com 1.000 propostas fixas foi melhor em 24 de
36 pares, porém levou aproximadamente 885 vezes mais tempo na mediana pareada;
com orçamento de parede igual, o desempenho final foi pior.

## Caso causal reproduzido com o código atual

Instância `154-c-c`, semente 29, modo experimental 6, controle histórico sem
macros/retomadas. Foram feitas duas execuções com o **mesmo binário e semente**;
apenas a flag do B&B final mudou. O B&B imediato permaneceu ativo em ambas.

| B&B final | Caminhão | Drones | Makespan | Nós finais |
|---|---:|---:|---:|---:|
| Desligado | 68 | 69 | **69** | 0 |
| Ligado | 68 | 67 | **68** | 4.290 |

A rota do caminhão e a sequência de clientes das missões são idênticas nas
duas execuções. Ambas passaram pela validação independente. O contador
`bb_final_melhorias` é 1 na segunda. Assim, **o B&B final reduziu causalmente
o makespan dessa execução em um minuto**. O mesmo caso aparece no experimento
histórico. O certificado completo das duas execuções está em
`resultados/experimento_artigo_hibrido_20261201/verificacao_bb_154.json`,
com hash do binário em `verificacao_bb_154_proveniencia.json`. O binário é o
mesmo do lote principal de 01/12/2026.

O B&B imediato reduziu o makespan de 21 candidatas nas 74 chamadas do lote
unidirecional, distribuídas por 11 pares instância/semente. Essas 21 reduções
não são 21 melhorias finais: candidatos podem ser rejeitados e o SA continua
depois do kick. A comparação final modo 6 versus modo 5 indica possível
benefício nesse contexto, mas não é uma ablação causal pura de uma única
candidata porque a aplicação imediata modifica a trajetória subsequente.
Nos 11 pares com ao menos uma candidata diretamente melhorada, o resultado
final do modo 6 foi melhor que o modo 5 em três e empatou em oito. As outras
cinco vitórias finais do modo 6 ocorreram em pares sem redução direta registrada
na candidata; elas não podem ser atribuídas isoladamente a uma chamada de B&B.
O teste C `tests/test_perturbacao_recursos.c` também cobre um caso sintético
em que o B&B reduz diretamente o makespan de uma candidata.

## Por que o lote do artigo não mostrou ganho do B&B

O perfil padrão usa o B&B **apenas no fim**, sobre o melhor indivíduo, e só
quando os drones são o gargalo estrito. Na amostra do artigo, houve três
chamadas na base e uma no perfil com regret-2. Nenhuma reduziu o makespan.
O caso em que houve ganho foi produzido por uma trajetória experimental de
transferência caminhão → drones, com macros e retomadas desligados. Portanto,
o caso prova que o B&B pode melhorar o objetivo, mas não demonstra que ele
acrescenta qualidade ao perfil híbrido padrão nessa amostra.

## Redação recomendada para o artigo

"O método inclui refinamento final por B&B das quantidades de drones quando o
cronograma dos drones determina o makespan. Em uma variante experimental,
observou-se uma redução direta de 69 para 68 minutos em uma solução final e
21 reduções de makespan em candidatas. Na ablação do perfil proposto, o B&B
foi acionado quatro vezes e não alterou o makespan; os ganhos médios da amostra
são atribuídos ao componente de remoção e reinserção."

Fontes: `SA.c` (`refinarMelhorSA` e modo 6),
`resultados/experimento_unidirecional_20261119/{execucoes.jsonl,resumo.json}`,
`resultados/experimento_artigo_hibrido_20261201/{execucoes.jsonl,resumo.json}`,
`resultados/experimento_bb_final_20261119/resumo_todos_84.json`,
`resultados/experimento_bb5_20261119/resumo.json`.
