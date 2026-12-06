# Manuscrito inicial no modelo SBPO 2026

O arquivo `artigo_inicial.tex` é um esboço anonimizado de artigo completo,
montado com os arquivos do [template oficial em português do SBPO
2026](https://proceedings.science/cfp/sbpo-2026?lang=en):
`sbpo-template.sty`, `sbpo.bst` e `sbpo2026-header-logo.png`. O ZIP original
também está preservado nesta pasta. O PDF verificado está em
`../output/pdf/artigo_inicial_sbpo.pdf`.

O modelo exige A4, uma coluna, até 12 páginas, margens superior 3,3 cm,
inferior 2,5 cm e laterais 2,9 cm, corpo Times 11 e submissão sem autores.
O esboço tem seis páginas, resumo de aproximadamente 136 palavras e abstract
de aproximadamente 123 palavras.
O título e os tópicos são provisórios; não há nomes de autores.

## De onde vieram os resultados

- Ablação fatorial principal no código atual: 60 instâncias, cinco sementes,
  quatro tratamentos e 1.200 certificados em
  `../resultados/experimento_fatorial_atual_20261202/`; análise em
  `../docs/RESULTADOS_FATORIAL_ATUAL.md`.
- Ensaio piloto de B&B periódico, reproduzido no subconjunto de 12 instâncias
  e duas sementes: `../docs/RETORNO_BB_OUTUBRO.md`.
- Instâncias e referências de 2025: `../instances/pdstsp-c/`.

Os ensaios anteriores de regret-2 e B&B final foram feitos em outra versão
do código; seus resultados permanecem em `../docs/RESULTADOS_ARTIGO_SBPO.md`,
mas não são usados para calcular os efeitos do experimento fatorial atual.

## Compilar

Na pasta `artigo_sbpo/`:

```powershell
tectonic artigo_inicial.tex
```

O arquivo `referencias.bib` usa metadados conferidos nos artigos e páginas
primárias citados. O modelo foi compilado com Tectonic e inspecionado página
por página; não houve caixas de texto excedentes nem citações indefinidas.

## Antes de uma submissão

1. Comparar diretamente com os métodos publicados para o PDSTSP-C sob
   condições experimentais equivalentes, ou documentar por que isso não é
   possível.
2. Fixar o título e a classificação temática conforme a edição de destino.
3. Acrescentar a identificação dos autores apenas na versão exigida pelo
   evento, após a avaliação anonimizada.
4. Investigar uma política de ativação do B&B que evite perdas nas instâncias
   em que o refinamento perturba a trajetória do SA.
