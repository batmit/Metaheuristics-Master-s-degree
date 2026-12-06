# Ativacao: remocao mista + guloso e retomada historica

Data: 22/11/2026.

Ativado SA_REGRET_MODE=1 como padrao e recompilado pdsvrp_sa.exe com GCC C11, -O2, Wall, Wextra, Wpedantic e Werror. O reparo usa remocao mista de 5%-15% apos 500 tentativas sem melhora global, com reinsercao em ordem aleatoria e aceitacao por Metropolis.

Cada worker recebe o melhor certificado salvo do mesmo par instancia/S e o compara com a construcao nova. Usa a melhor das duas opcoes. Horarios validos de drones sao preservados na calibracao e na entrada do SA. O BB refina uma copia e nao pode piorar o incumbente historico. Cada repeticao recebe o melhor acumulado ate seu inicio. O registro continua aceitando apenas melhoras estritas.

Varredura de output/, docs/ e results/: 2913 arquivos JSON/JSONL e 9226 ocorrencias de certificados. Apenas certificados completos validados com os dados oficiais foram considerados. Valores de objetivos sem certificado nao foram usados; dados fisicos ou metricas diferentes que nao passam na validacao oficial foram rejeitados. Certificados avulsos so foram aproveitados ao validar integralmente contra uma entrada oficial compativel.

Foram recuperadas melhorias em 22 configuracoes. As 180 configuracoes possuem certificado. Foi mantido um backup integral antes da consolidacao, incluindo os historicos de execucoes. Nenhum recorde anterior foi piorado.

Backup: `results\best.before-history-1795367412323993300.json`. Auditoria detalhada: `output/consolidacao_historico_20261122.json`.

| Instancia | S | Antes | Melhor historico recuperado |
| --- | ---: | ---: | ---: |
| 101-r-c | 2 | 103 | 96 |
| 101-r-c | 3 | 88 | 87 |
| 103-rc-c | 2 | 96 | 92 |
| 114-rc-c | 2 | 89 | 88 |
| 121-rc-e | 2 | 116 | 112 |
| 126-r-c | 2 | 132 | 129 |
| 126-r-c | 4 | 92 | 88 |
| 144-rc-c | 2 | 116 | 115 |
| 173-r-c | 2 | 160 | 156 |
| 20-r-c | 2 | 52 | 48 |
| 26-r-c | 2 | 73 | 72 |
| 26-r-c | 3 | 60 | 56 |
| 30-c-c | 2 | 68 | 64 |
| 50-r-e | 3 | 108 | 104 |
| 53-r-e | 2 | 112 | 108 |
| 68-rc-c | 2 | 64 | 60 |
| 68-rc-c | 4 | 52 | 48 |
| 68-rc-c | 5 | 48 | 47 |
| 82-rc-c | 4 | 64 | 60 |
| 82-rc-c | 5 | 60 | 56 |
| 91-r-c | 5 | 76 | 72 |
| 99-rc-c | 5 | 64 | 60 |

## Verificacao

Passaram 32 testes Python, 90.000 vizinhos nas 180 configuracoes e 5.400 reparos oficiais. O teste do perfil padrao verificou zero reparos em 499 tentativas, um em 500 e dois em 1.000, sem melhora. O teste integrado validou retomada Python/C, rejeicao de entradas invalidas, conservacao das rotas/horarios, lancador Windows com caminhos contendo espacos e duas repeticoes sem regressao, usando registro isolado. Resumo: `output/verificacao.json`.

O compilador agora gera o novo binario em diretorio temporario e so substitui o executavel publico apos sucesso, com retentativas para bloqueios Windows/OneDrive.

SHA-256 do executavel: `0f0b9a22ebaef73aad98603963a4b03ce8c5f51a77a0afea9643255a3859f613`.

Execucao: `.\pdsvrp_sa.exe`. Consulta: `.\pdsvrp_sa.exe --list`. Para repetir a consolidacao no futuro: `python scripts/consolidar_historico.py --apply` (gera backup se houver melhorias).
