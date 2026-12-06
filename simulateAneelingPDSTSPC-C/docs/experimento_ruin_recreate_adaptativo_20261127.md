# Ruin-and-recreate adaptativo

## Variante

O modo experimental 10 mantém os mecanismos do perfil atual e amplia a busca
por remoção e reconstrução. Após dez níveis sem melhora, desde que a temperatura
esteja abaixo de 30% da inicial, tenta uma reconstrução. Pode fazer até seis
ativações, cada uma com orçamento de 0,5 s, sempre limitado pelo prazo total de
30 s da busca.

Em cada ativação escolhe entre reparo greedy e regret-2 por roleta adaptativa.
Os pesos começam iguais. Um reparo aceito recebe recompensa 1; se também melhora
a elite, recebe recompensa 5; uma tentativa sem reparo aceito recebe 0. O peso
é atualizado por média móvel com fator 0,2 e piso 0,1. A seleção da remoção
continua usando as três estratégias existentes (aleatória, espacial e por
contribuição); o modo experimental não as adapta separadamente.

Isso é uma experiência de ruin-and-recreate adaptativo inspirada no princípio
de seleção por desempenho do ALNS. Não reproduz integralmente o ALNS de
Ropke e Pisinger nem o algoritmo de Nguyen e Hà para PDSTSP com drones
coletivos.

## Protocolo

Comparação pareada do modo 8 atual com modo 10 em oito instâncias e sementes
11, 29 e 47: 48 buscas, teto comum de 30 s e mesma máquina. A ordem dos dois
tratamentos alterna entre pares. Todas as 48 soluções finais foram verificadas
independentemente quanto a cobertura, rota, durações, capacidade dos drones e
makespan. Fontes, binário e condições estão registrados em
`resultados/experimento_ruin_recreate_adaptativo_20261127/proveniencia.json`.

## Resultados

| Variante | Gap médio | Gap mediano | Tempo médio | Avaliações médias | Gap zero |
|---|---:|---:|---:|---:|---:|
| Perfil atual, modo 8 | 5,496% | 3,571% | 6,98 s | 451.811 | 1/24 |
| Ruin-and-recreate adaptativo, modo 10 | 5,452% | 3,571% | 6,60 s | 433.694 | 0/24 |

Nos 24 pares, o modo adaptativo venceu 7, empatou 11 e perdeu 6. A redução
agregada do gap foi de apenas 0,044 ponto percentual. O efeito variou por caso:
melhorou a média em `99-rc-c`, `105-rc-e`, `144-rc-c` e `200-r-e`; piorou em
`24-rc-c`, `126-r-c` e `187-rc-e`; empatou em `67-c-c`. O melhor de `200-r-e`
caiu de 220 para 216, mas o único gap zero do lote ocorreu no controle, em
`24-rc-c`.

As 24 execuções adaptativas usaram as seis ativações permitidas em média.
Greedy foi escolhido 69 vezes e recebeu 68 recompensas; regret-2 foi escolhido
75 vezes e recebeu 75 recompensas. O equilíbrio dos pesos indica que esta
amostra curta não selecionou um reparo claramente dominante.

O resultado é promissor como experimento, mas insuficiente para adotar o modo
10 como novo padrão: são somente três sementes por instância, com vitórias e
derrotas próximas e sem aumento na quantidade de gaps zero. Manter o modo 8
como padrão até uma avaliação maior.

## Reproduzir

```powershell
python tests/comparar_ruin_recreate_adaptativo.py
python tests/executar.py
```

Referências: [Nguyen e Hà (2023), PDSTSP com drones coletivos](https://doi.org/10.1287/trsc.2022.1192);
[Ropke e Pisinger (2006), ALNS](https://doi.org/10.1287/trsc.1050.0135).
