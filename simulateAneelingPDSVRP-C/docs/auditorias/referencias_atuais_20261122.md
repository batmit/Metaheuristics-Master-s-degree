# Verificacao das referencias de literatura — 22/11/2026

## Conclusao

Nao e correto afirmar que a coluna Melhor literatura represente o melhor valor de todos os tempos. O catalogo em uso agrega COR 2024 (pequenas) e MIC 2024 (grandes), mas deixa de aproveitar limites superiores viaveis com menos caminhoes. A conferencia encontrou 15 referencias fortaleciveis com os artigos ja conhecidos; ao incluir resultados publicos ORLab de 2025, com certificados reconstruidos e validados, o total chega a 17.

Nao foi localizado nesta busca um artigo posterior com novas tabelas diretamente comparaveis para os mesmos 120 casos PDSVRP-c grandes. Isso descreve a busca realizada, nao certifica a inexistencia de outro artigo, material suplementar ou resultado nao indexado. Nao houve acesso a uma exportacao exaustiva de Scopus/Web of Science.

## O que foi conferido

1. Arquivo operacional instances/literature_pdsvrp_c.csv e transcricao em scripts/preparar_literatura.py: 180 configuracoes.
2. Tabelas 2 e 5–8 do preprint primario COR: 150 registros grandes, separando S=1,2,3,4,5. Reextracao da copia references/cor2024.html, com checagem de aliases historicos: 101-rc -> 101-r-c, 144-rc-r -> 144-rc-c e 173-rc-r -> 173-rc-c. Nao se encontrou UB melhor que o catalogo para exatamente o mesmo S entre essas fontes.
3. Auditoria preexistente de 19/11/2026: os 15 casos de aproveitamento de frota menor continuam sem aplicacao no catalogo.
4. Pacote ORLab de 2025 preservado localmente: ZIP externo, PDSOP-c/results.zip, planilha Results of PDSTSP-c and PDSOP-c .xlsx, aba PDSTSP-c, coluna K (CP-interval UB), e os 60 logs results/logs/tsp/<instancia>.log. Os valores da planilha coincidem com os makespans nos logs.
5. Reconstrucao das missoes: cada cliente compartilhado por k sequencias de drones e uma missao conjunta com k drones; as precedencias sao as ordens em cada drone. Um ordenamento topologico fornece os inicios mais cedo, usando as tabelas tau oficiais locais. Cobertura, duracao, capacidade e makespan foram recalculados por Python. Os 60 certificados tambem foram aceitos pelo leitor/validador C do executavel.
6. Cada certificado de S=1 foi estendido com rotas vazias e revalidado nas configuracoes locais correspondentes: 180 validacoes. Isso prova viabilidade como UB local, sem depender apenas da correspondencia de nomes. Nao prova que o valor seja otimo nem que tenha sido publicado em artigo revisado por pares.

## Fontes primarias e triagem de trabalhos

| Trabalho/fonte | Resultado da conferencia |
| --- | --- |
| [Nguyen e Ha, Transportation Science 2023](https://pubsonline.informs.org/doi/10.1287/trsc.2022.1192) | PDSTSP-c, um caminhao; fundador. Valores tambem reproduzidos no COR. |
| [Montemanni, Dell'Amico e Corsini, COR 2024](https://doi.org/10.1016/j.cor.2023.106514) / [preprint primario](https://arxiv.org/html/2307.03523v1) | Mesmo problema com varios caminhoes; referencia das pequenas e base anterior das grandes. |
| [Mesmos autores, MIC 2024](https://link.springer.com/chapter/10.1007/978-3-031-62912-9_13) / [repositorio primario](https://iris.unimo.it/handle/11380/1342368) | Fonte atual das grandes. PDF institucional retornou 403 ao tentar reabertura; os numeros permanecem os da transcricao ja auditada, sem alegar nova verificacao visual integral. |
| [ORLab, Data and results of PDSTSP-c and PDSOP-c](https://orlab.com.vn/download/data-and-results-of-pdstsp-c-and-pdsop-c/) | Pagina oficial datada de 10/11/2025. Arquivo preservado tem resultados de um caminhao, incluindo 19 melhorias nas 30 grandes frente a tabela 2 COR. Artigo correspondente ao CP-interval nao foi identificado nesta consulta; classificar como resultados publicos, separados de BKS publicados em artigo. |
| [Modeling the PDSVRP as a HVRP, ICIT 2024](https://iris.unimo.it/retrieve/41932b80-613e-4b06-9a64-22fb19f444fb/3654522.3654566.pdf) | PDSVRP sem cooperacao coletiva; outros conjuntos de instancias, incluindo CVRPLIB/TSPLIB. Nao importar numeros como BKS deste benchmark. |
| [Multi-Depot Vehicle Routing Problem with Trucks and Collective Drones Collaboration, 2025](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5355869) | Varios depositos; outra variante. |
| [Multi-visit parallel drone scheduling pickup and delivery, 2025](https://www.sciencedirect.com/science/article/abs/pii/S1366554525003928) | Coletas, entregas, multiplas visitas e janelas; outra variante. |
| [Come fly with me, 2026](https://www.sciencedirect.com/science/article/pii/S0191261526001384) | Transporte ponto a ponto com frota heterogenea de drones; nao fornece BKS das mesmas configuracoes PDSVRP-c. Confirmado no resumo do editor. |
| [Multiple drone-vehicle parallel scheduling optimization in humanitarian logistics, 2026](https://www.sciencedirect.com/science/article/pii/S1366554526003182) | Capacidade/autonomia e multiplas areas por voo; outra variante. |

Consultas: PDSVRP-c/PDSVRP-C, titulo completo dos artigos COR/MIC, collective drones + vehicle routing + 2025/2026, PDSTSP-c + 2025/2026, nomes dos autores, artigo HVRP e citacoes relacionadas. Buscas em editoras, arXiv, repositorio institucional e ORLab; indices gerais foram usados para descoberta, sem fundamentar numeros em resumos automaticos de terceiros.

## Por que uma frota menor fornece uma referencia melhor

Com dados e frota de drones iguais, uma solucao usando s caminhoes continua viavel com S>=s: basta deixar os caminhoes adicionais ociosos. Logo UB(S) <= min_{s<=S} UB(s). E uma deducao de viabilidade, nao um novo resultado de algoritmo nem uma comparacao que deva esconder o S de origem. Para COR/MIC permanece a ressalva sobre equivalencia das matrizes usadas pelos autores; para os 60 logs ORLab, a viabilidade com os dados locais foi verificada diretamente.

## Configuracoes com referencia mais forte

Valores em minutos. Publicado transferido: menor entre as referencias COR/MIC para s<=S. Com pacote: inclui os UBs dos certificados publicos ORLab validados.

| Instancia | S | Usado no executavel | Publicado transferido | Com pacote publico validado |
| --- | ---: | ---: | ---: | ---: |
| 67-c-c | 3 | 52 | 48 | 48 |
| 67-c-c | 5 | 52 | 48 | 48 |
| 91-r-c | 2 | 124 | 124 | 120 |
| 101-r-c | 2 | 152 | 120 | 116 |
| 103-rc-c | 2 | 124 | 124 | 120 |
| 105-rc-e | 2 | 128 | 120 | 112 |
| 108-rc-e | 2 | 152 | 136 | 135 |
| 114-rc-c | 2 | 104 | 96 | 96 |
| 121-rc-e | 2 | 132 | 124 | 121 |
| 126-rc-e | 2 | 152 | 144 | 136 |
| 144-rc-c | 5 | 92 | 72 | 72 |
| 165-r-c | 2 | 184 | 164 | 160 |
| 173-r-c | 2 | 176 | 164 | 160 |
| 173-rc-c | 2 | 144 | 133 | 130 |
| 187-rc-e | 4 | 148 | 124 | 124 |
| 187-rc-e | 5 | 128 | 124 | 124 |
| 200-r-e | 2 | 216 | 212 | 200 |

## Comparabilidade ainda nao resolvida

As referencias publicadas 126-rc-e/S=3,4,5 (100,84,76) ficam abaixo do limite inferior local de 112, imposto pelo cliente 46 obrigatoriamente atendido por caminhao. Elas continuam N/C no executavel. Isso impossibilita atribuir identidade integral aos dados locais e experimentos publicados apenas pelo nome da instancia. Os arquivos exatos dos experimentos COR/MIC e os certificados correspondentes continuam necessarios para fechar essa questao.

Uma solucao abaixo de UB heuristico nao prova otimo nem recorde mundial. Da mesma forma, um artigo mais recente sobre outra variante nao fornece automaticamente uma referencia aplicavel a estes dados.

## Consequencia pratica

A coluna deveria ser descrita como melhor referencia conhecida das fontes verificadas, com fonte, ano, S de origem e compatibilidade registrados. Valores publicados diretamente, UBs transferidos e resultados publicos com certificados devem permanecer distinguiveis. O catalogo atual ainda nao cumpre essa agregacao. Esta auditoria nao alterou o catalogo operacional, o executavel nem results/best.json.

Para reproduzir: `python scripts/auditar_referencias_atuais.py --verify-c`. Artefatos em output/auditoria_referencias_20261122/: summary.json, comparison.csv/json, cor_extracted.json e public_certificates.json. A planilha foi lida diretamente do ZIP em memoria, sem modificar seus dados. Os hashes das entradas estao no resumo.
