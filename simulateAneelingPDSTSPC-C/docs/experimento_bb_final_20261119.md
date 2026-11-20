# B&B do caminhao uma unica vez depois do SA

## Desenho do teste

Executa o SA base uma unica vez por par instancia/semente, sem B&B periodico.
A solucao devolvida pelo SA e a melhor preservada pela elite, nao a ultima
solucao corrente. O refinamento final de drones preexistente na base e mantido.

Compara tres resultados sobre exatamente essa mesma solucao final:

1. Base: resultado devolvido pelo algoritmo atual.
2. Uma chamada final do B&B do caminhao, ate 10000 nos e prazo de 20 ms.
3. Uma chamada final do mesmo B&B, ate 100000 nos e prazo de 1 s.

Cada refinamento parte de uma copia da base, independentemente do outro.
Mantem fixos a atribuicao de clientes e todo o cronograma dos drones. Apenas
a ordem da rota do caminhao pode mudar. Nao aplica filtro de gargalo: isso
permite distinguir melhoria isolada da rota de melhoria efetiva do makespan.
O custo de ignorar chamadas quando o caminhao nao e gargalo pode ser analisado
pelos campos `gargalo_caminhao_antes` dos resultados brutos.

O teto do SA e 30 s incluindo calibracao; a busca pode encerrar antes por seus
criterios naturais. O B&B final tem custo adicional a esse teto, medido
separadamente. O tempo total de cada variante e tempo da base mais o seu B&B;
nao se compara uma busca mais longa contra outra SA executada separadamente.
Carregamento, construcao inicial, copias do experimento e verificacao Python
ficam fora das medicoes. Como a aplicacao real pode refinar a solucao final
diretamente, a copia nao e um custo necessario da variante.

O bound do caminhao e a implementacao existente de MST residual com conexoes
e oito passos de penalidades lagrangianas (1-tree na raiz). `BB_OTIMO` certifica
apenas o TSP desse conjunto fixo, na tolerancia da API, nao o PDSTSP-C global.
Os prazos sao cooperativos e podem apresentar pequenos excessos.

## Cobertura e reproducao

- 60 instancias com semente 11.
- Mais duas sementes, 29 e 47, em 12 instancias: `18-r-e`, `24-rc-c`, `30-c-c`,
  `67-c-c`, `99-rc-c`, `105-rc-e`, `126-r-c`, `144-rc-c`, `154-c-c`, `165-r-c`,
  `181-r-e` e `200-r-e`.
- Total: 84 buscas SA, 168 refinamentos e 252 certificados finais.
- Duas coortes nos resumos: todas as 60 com uma semente; e 12 instancias com
  tres sementes. Elas compartilham 12 pares e nao devem ser somadas.
- Verificador Python independente confere cobertura, matriz de drones, rota
  Manhattan e capacidade da frota; confere tambem que os clientes e as missoes
  dos drones sao exatamente iguais antes/depois de cada B&B.
- Fontes e hashes ficam preservados na pasta do experimento; os recordes de
  producao e os resultados anteriores nao sao atualizados.

```powershell
gcc -O2 -std=c11 -Wall -Wextra -pedantic -I. tests/benchmark_bb_final.c SA.c cv.c lerInstancias.c -lm -o tmp/benchmark_bb_final.exe
python tests/comparar_bb_final.py
```

Resultados brutos e resumo: `resultados/experimento_bb_final_20261119/`.
Este e um ensaio exploratorio local. Limites temporais podem interromper a
busca em pontos diferentes mesmo com semente fixa. Nao demonstra superioridade
estatistica nem compara velocidade com hardware da literatura.

## Resultados medidos em 19/11/2026

Todos os 252 certificados foram validados. Nenhum dos 168 refinamentos reduziu
o tempo da rota do caminhao ou o makespan. Tambem nao houve piora. A base foi
exatamente a mesma em cada comparacao, eliminando diferencas de trajetoria do SA.

No agregado dos 84 pares distintos, o tempo medio da base foi 3.093386 s:

| Limite final | B&B medio adicional | Acrescimo agregado | Melhorias de makespan | Rotas com otimo provado |
|---|---:|---:|---:|---:|
| 10000 nos / 20 ms | 11.374 ms | 0.3677% | 0/84 | 27/84 |
| 100000 nos / 1 s | 382.676 ms | 12.3708% | 0/84 | 33/84 |

Esses numeros tambem estao em `resumo_todos_84.json` na pasta dos resultados.

### Todas as 60 instancias, semente 11

Tempo medio da busca base: 2.613753 s. O acrescimo percentual e a razao entre
o tempo total somado dos B&B e o tempo total somado das buscas base, nao a
media das porcentagens individuais.

| Limite final | Melhora / empate / piora do makespan | B&B medio | Mediana | Acrescimo de tempo agregado | Rotas com otimo provado |
|---|---|---:|---:|---:|---:|
| 10000 nos / 20 ms | 0 / 60 / 0 | 10.127 ms | 6.519 ms | 0.3874% | 23/60 |
| 100000 nos / 1 s | 0 / 60 / 0 | 354.567 ms | 46.547 ms | 13.5654% | 29/60 |

No limite curto, 11 buscas atingiram o teto de nos e 26 o prazo. No ampliado,
16 atingiram o teto de nos e 15 o prazo. Essas interrupcoes nao provam que as
rotas recebidas eram otimas. Otimalidade aqui se refere apenas ao conjunto fixo
de clientes do caminhao, sob a tolerancia da implementacao.

### Doze instancias, tres sementes

Tempo medio da base: 4.228497 s. A coorte inclui doze pares da tabela anterior.

| Limite final | Melhora / empate / piora do makespan | B&B medio | Acrescimo de tempo agregado | Rotas com otimo provado |
|---|---|---:|---:|---:|
| 10000 nos / 20 ms | 0 / 36 / 0 | 14.424 ms | 0.3411% | 6/36 |
| 100000 nos / 1 s | 0 / 36 / 0 | 487.247 ms | 11.5229% | 6/36 |

Nos 84 pares distintos, o caminhao era gargalo estrito em 69 casos, havia empate
em oito e os drones dominavam em sete. Portanto, em 15 casos reduzir somente
o caminhao nao poderia melhorar o makespan mantendo o cronograma dos drones.
No conjunto completo, o B&B curto provou 27 rotas otimas e o ampliado 33.

### Exemplos da semente 11

| Instancia | Caminhao antes/depois | Drones fixos | Makespan antes/depois | Situacao no B&B ampliado |
|---|---:|---:|---:|---|
| 24-rc-c | 68 | 72 | 72 | Rota otima provada |
| 105-rc-e | 116 | 114 | 116 | Limite de tempo |
| 144-rc-c | 144 | 137 | 144 | Limite de tempo |
| 200-r-e | 288 | 289 | 289 | Limite de nos |

Em `24-rc-c`, a rota recebida ja era otima para sua atribuicao, e o cronograma
dos drones determina o makespan. Melhorar apenas a ordem do caminhao nao
resolveria o gap dessa configuracao. Em `105-rc-e` e `144-rc-c`, o caminhao e
gargalo, mas as buscas foram interrompidas: nao se pode descartar uma rota
melhor com maior orcamento ou outra estrategia de busca.

## Decisao a partir deste ensaio

Aplicar uma unica vez ao final evitou o custo recorrente observado nos testes
BB5 e preservou toda a exploracao original do SA. O limite curto teve custo
adicional pequeno, mas nenhum ganho de qualidade nesta amostra. O limite
ampliado acrescentou custo e algumas provas de otimalidade da rota, sem reduzir
makespans. Os resultados nao justificam ativar o refinamento ampliado para
buscar melhores solucoes sem novos experimentos. Ele pode servir como
verificacao/certificacao parcial quando termina a busca.

O experimento foi implementado em um runner isolado, chamando
`otimizarCaminhaoBB` depois de `resolverComCalibracaoSA`. O algoritmo de producao
e os seus arquivos de recordes permanecem preservados.
O runner compilou sem avisos, e os 14 testes C e o teste de integracao passaram
ao final do experimento.
