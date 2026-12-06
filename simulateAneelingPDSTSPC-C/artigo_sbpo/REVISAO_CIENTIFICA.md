# Revisão do manuscrito SBPO (02/12/2026)

## Parecer

O manuscrito é um **esboço tecnicamente coerente e formatado no modelo do SBPO 2026**, atualizado após a ablação fatorial de 60 instâncias, cinco sementes e 1.200 buscas validadas. O ganho final do B&B periódico com regret-2 permanece pequeno e heterogêneo; seu intervalo de sensibilidade por instância inclui zero. A contribuição científica ainda precisa ser distinguida com mais precisão da heurística de remoção e reinserção de Nguyen e Hà (2023), e não há comparação direta com métodos publicados.

## Formato e estrutura

- PDF de seis páginas A4, abaixo do limite de 12 páginas do artigo completo. O texto está em português, em uma coluna e sem nomes de autores; usa os arquivos do modelo LaTeX oficial do SBPO 2026. Há título, resumo e abstract, palavras-chave, introdução, problema, método, protocolo, resultados, conclusão e referências.
- O pacote oficial usa `times`, uma substituição Times, e sua configuração própria de margens e cabeçalho. Por isso, a conformidade tipográfica milimétrica com a instrução textual “Times New Roman 11” e as margens não foi demonstrada por medição independente; a reprodução literal do modelo oficial é a evidência prática mais forte de conformidade.
- As regras verificadas são da edição **2026**, cuja submissão já se encerrou. Conferir o edital da próxima edição antes de submeter.

Fonte: <https://proceedings.science/cfp/sbpo-2026>.

## Conferência dos resultados

- A ablação principal corresponde a `resultados/experimento_fatorial_atual_20261202/resumo.json` e `docs/RESULTADOS_FATORIAL_ATUAL.md`. Os quatro gaps médios são 2,2154%, 2,2989%, 2,0567% e 1,8931%, na ordem regret-2/B&B: 00, 01, 10, 11. Com regret-2, o B&B venceu 44 pares, empatou 219 e perdeu 37; a diferença de gap é −0,1637 ponto percentual, com intervalo por instância [−0,5143; +0,1805].
- O subconjunto anterior de 12 instâncias e duas sementes foi reproduzido exatamente dentro do novo lote: quatro vitórias, 18 empates e duas derrotas. Ele é tratado como piloto, não como evidência principal.
- A referência `UB_2025` é um limite superior de comparação, não o ótimo comprovado em todos os casos; o “gap” descrito é relativo a essa referência, não uma lacuna de otimalidade.

## Pendências científicas, por prioridade

1. **Comparação com a literatura.** Nguyen e Hà (2023) já usam remoção e reinserção específicas ao PDSTSP-C. Explicar, com referências aos operadores, o que muda no regret-2 entre classes caminhão/drones e no refinamento restrito por B&B. Comparar na mesma coleção de instâncias e sob orçamento computacional definido, quando houver código ou resultados comparáveis, ou explicar explicitamente por que isso não é possível. Sem essa análise, a novidade está descrita como combinação de componentes conhecidos.
2. **Reprodutibilidade externa.** O conjunto completo, as sementes, a compilação e os hashes estão registrados no repositório. Acrescentar no artigo CPU, RAM, identificador público da revisão do código e endereço permanente dos dados quando disponíveis. Verificar a política de dados da edição de destino.
3. **Descrição algorítmica.** Acrescentar pseudocódigo do ciclo SA–elite–B&B, o critério de ordenação das missões e os limites inferiores/poda do B&B. O texto atual descreve o papel do B&B, porém não permite reconstruir suficientemente o subproblema nem distinguir todos os casos em que a busca termina com prova de ótimo.
4. **Análise do B&B.** Investigar uma política de ativação que evite perdas nas instâncias pequenas e em casos como `173-r-c`, `103-rc-c` e `126-r-c`. Separar melhora direta dentro do B&B de benefício final do SA, como já faz o manuscrito.

## Leitura quanto a sinais de IA

Não há indício textual que permita atribuir com segurança a autoria a IA. Detectores automáticos e impressões de estilo não são provas confiáveis de autoria. O texto ainda tem a formulação genérica “A contribuição é uma implementação em C com três componentes integrados” e a conclusão mantém sequência semelhante à do resumo. O problema para um revisor é a falta de especificidade sobre a novidade, não uma marca inequívoca de IA.

Para melhorar a voz científica, descrever a diferença concreta frente ao operador de Nguyen e Hà e a heterogeneidade medida nas 60 instâncias. A revisão deve buscar precisão e autoria intelectual, não contornar detectores.

## Veredito

**Formato: adequado como esboço SBPO 2026. Evidência experimental: substancialmente fortalecida, mas sem demonstração de superioridade geral do B&B. Prontidão para submissão: depende sobretudo da comparação com a literatura, da descrição mais reproduzível do algoritmo e da edição de destino.**
