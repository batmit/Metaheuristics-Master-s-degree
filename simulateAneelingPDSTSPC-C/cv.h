#ifndef CV_H
#define CV_H

#include "main.h"

typedef enum TipoMovimento {
    TROCAR_CAMINHAO, TROCAR_DRONES, PARA_DRONES, PARA_CAMINHAO,
    ALTERAR_QUANTIDADE_DRONES, REINSERIR_CAMINHAO, DOIS_OPT_CAMINHAO, NUM_MOVIMENTOS
} TipoMovimento;
/* Quando grupos=true, 1/4 das transferencias tenta mover clientes da mesma
 * coordenada ou 2 a 4 clientes proximos. Os movimentos individuais continuam
 * disponiveis; quantidades sao sorteadas entre as viaveis. A atual nao muda.
 * O grupo usa avaliacao da rota alterada e reconstroi o cronograma dos drones. */
int gerarVizinhoAvaliadoConfigurado(const Instancia *inst, const Solucao *atual,
                                   Solucao *vizinho, const double *pesos,
                                   TipoMovimento *tipo, bool grupos);
void construirMatrizCaminhao(Instancia *inst);

void alocarInstancias(Instancia *inst);

void alocarSolucao(Instancia *inst, Solucao *solucao);

void liberarSolucao(Solucao *solucao);

/* Macromovimentos avaliados somente apos reconstruir a cobertura completa.
 * Entrada avaliada; saida com buffers independentes. Nao alteram a entrada.
 * Troca transfere clientes nos dois sentidos quando ambos estao disponiveis;
 * sem essa possibilidade, devolve copia avaliada (nao inventa uma transferencia).
 * Reconstrucao remove uma fracao sorteada e reinsere em ambos os recursos,
 * testando todas as quantidades viaveis e tres prioridades de insercao.
 * Retornam 0 em dados invalidos ou falha de memoria/avaliacao. */
int trocarRecursosCV(const Instancia *inst, const Solucao *atual, Solucao *vizinho);
int reconstruirParcialCV(const Instancia *inst, const Solucao *atual, Solucao *vizinho,
                        double fracaoMinima, double fracaoMaxima);

typedef struct ResultadoRegretCV {
    int removidos, removidosCaminhao, removidosDrones, inseridos;
    int paraDrones, paraCaminhao, primeiroCliente, primeirasOpcoes;
    double primeiroRegret;
    unsigned long long avaliacoes, hashRemocao;
    bool mudou, interrompida;
} ResultadoRegretCV;
/* Remove 2..5 missoes tardias/com espera, preserva atribuicao e rota.
 * Reinsere em todos os slots e k viaveis; deadline atomico, sem B&B extra. */
int perturbarBlocoDroneCV(const Instancia *, const Solucao *, Solucao *,
                         double prazo, ResultadoRegretCV *);
/* Mesma distribuicao de remocao parcial da base. Reparo por ordem aleatoria
 * (regret=false) ou regret-2 entre recursos (regret=true). Alternativas iguais:
 * melhor insercao no caminhao; drones em inicio/fim/slot aleatorio, todos k.
 * Prioriza cliente com unica opcao, depois maior diferenca de makespan.
 * Deadline absoluto cooperativo; devolve copia da origem se reparo incompleto. */
int reconstruirParcialRegretCV(const Instancia *, const Solucao *, Solucao *,
                              double minimo, double maximo, bool regret,
                              double prazo, ResultadoRegretCV *);
/* Variante experimental: remove no maximo cinco clientes e testa todos os
 * slots de insercao dos drones; preserva o operador padrao existente. */
int reconstruirParcialRegretExpandidoCV(const Instancia *, const Solucao *, Solucao *,
                                        double minimo, double maximo,
                                        double prazo, ResultadoRegretCV *);

/* Requer solucao previamente alocada por alocarSolucao para esta instancia.
 * Constroi rota por vizinho mais proximo e melhora por 2-opt, sem missoes
 * de drones. Preserva a rota por indice caso ela seja melhor; avalia ao final.
 * Retorna 1 no sucesso; 0 na falha, com makespan INFINITY. */
int construirSolucaoInicial(const Instancia *inst, Solucao *solucao);

/* Double-bridge A|B|C|D|E -> A|D|C|B|E, seguido de ate dois passes 2-opt.
 * Requer oito clientes no caminhao e buffers independentes previamente alocados.
 * Preserva atribuicao e cronograma dos drones; recalcula e valida a solucao.
 * A entrada nao e alterada. Retorna 0 se inviavel/entrada invalida. */
int perturbarDoubleBridgeCV(const Instancia *inst, const Solucao *atual, Solucao *saida);

typedef struct ResultadoPerturbacaoRecursos {
    int selecionados, paraDrones, paraCaminhao;
    unsigned long long avaliacoesInsercao;
    bool mudou, interrompida;
} ResultadoPerturbacaoRecursos;
/* Remove 2..4 clientes elegiveis (grupos completos de coordenadas podem exceder
 * quatro). Insere nos drones testando todos os slots e k viaveis, por makespan.
 * Compara tambem retorno de um cliente original dos drones ao caminhao.
 * Prazo absoluto cooperativo em relogioSA(), zero desativa. Publica apenas
 * candidatos completos; sem candidato, devolve copia da entrada. Reparo 2-opt.
 * Retorna 0 em erro; entrada e buffers da saida devem ser independentes. */
int perturbarRecursosCV(const Instancia *, const Solucao *, Solucao *, double prazo,
                       ResultadoPerturbacaoRecursos *);
/* Mesmo reparo, sem cenario compensatorio: nunca devolve cliente dos drones
 * ao caminhao. Os clientes originais dos drones permanecem atribuidos a eles. */
int perturbarCaminhaoParaDronesCV(const Instancia *, const Solucao *, Solucao *,
                                 double prazo, ResultadoPerturbacaoRecursos *);

/* Requer atual escalonada e avaliada, e ambas alocadas para esta instancia.
 * Instancia e solucao atual nao podem ter sido editadas desde a avaliacao.
 * Atualiza apenas as arestas afetadas e reescala o sufixo de drones alterado.
 * Retorna vizinho com makespan pronto; nao exige avaliacao completa adicional.
 * Falha de avaliacao deixa o vizinho invalidado. A atual permanece intacta.
 * Cronogramas devem ter cache de prefixos valido; mudancas na rota
 * preservam os horarios dos drones. */
int gerarVizinhoAvaliado(const Instancia *inst, const Solucao *atual, Solucao *vizinho);

/* Sorteia apenas entre tipos disponiveis, proporcionalmente aos pesos positivos
 * e finitos. NULL preserva sorteio uniforme. Informa o tipo no sucesso.
 * Peso exatamente zero desativa o tipo (uso experimental; antes era entrada
 * invalida). Pesos negativos ou nao finitos continuam invalidos.
 * Pesos nao mudam o sorteio das posicoes/clientes dentro do movimento. */
int gerarVizinhoAvaliadoPonderado(const Instancia *inst, const Solucao *atual,
                                Solucao *vizinho, const double pesos[NUM_MOVIMENTOS],
                                TipoMovimento *tipo);

/* Processa missaoDrone na ordem do vetor, respeitando qtdDrones por missao.
 * Quantidade zero usa minDrones por cliente; quantidades invalidas falham.
 * Usa a mesma insercao do BB: primeiro intervalo livre com capacidade,
 * preservando a ordem de processamento (nao exige partidas nessa ordem).
 * Reconstroi os horarios desde o instante zero e os maximos por prefixo;
 * nao calcula o makespan.
 * Retorna 1 no sucesso. Na falha, preserva as missoes anteriores.
 * Em ambos os casos invalida o makespan (INFINITY); reavaliar apos sucesso.
 * Pressupoe drones identicos com saida e retorno ao deposito. */
int escalonarMissoesDrone(const Instancia *inst, Solucao *solucao);

/* Branch and Bound sobre quantidades de drones entre minDrones e numDrones
 * com tempo viavel, mantendo os clientes na ordem do vetor recebido.
 * Cada combinacao e escalonada por insercao no primeiro intervalo viavel.
 * Ordem de processamento fixa nao impoe ordem cronologica de partida.
 * As quantidades recebidas nao restringem a busca; se viaveis, fornecem um
 * incumbente inicial reconstruido. Horarios sao recalculados e sao saida.
 * Recebe apenas o vetor de missoes (nao a Solucao), sua quantidade e a
 * instancia que informa frota, elegibilidade e tempos por cliente/quantidade.
 * Retorna o menor makespan entre essas combinacoes e publica quantidades e
 * horarios no vetor, sem alterar a ordem. Nao busca o otimo de outras ordens.
 * Retorna INFINITY em dados invalidos ou falha de memoria, sem alterar o vetor;
 * conjunto vazio retorna zero. Sem limite de busca: custo exponencial.
 * Poda pela carga de drone-tempo / frota (desigualdade 16 do artigo),
 * usando consumo real nas escolhas fixadas e minimo viavel nas restantes.
 * Combina esse limite com makespan parcial e primeiro termino por missao.
 * Nao altera o conjunto de clientes atribuidos aos drones ou ao caminhao.
 * Se o vetor pertencer a Solucao, invalidar cronogramaValido/avaliacaoValida:
 * seus caches de prefixos nao sao reconstruidos por esta funcao.
 * escalonarMissoesDrone reproduz os horarios para a mesma ordem/quantidades
 * e reconstroi esses caches usando a mesma regra compartilhada. */
double escalonarMissoesDroneBB(const Instancia *inst, MissaoDrone *missoes,
                               int quantidade);

typedef enum MotivoTerminoBB {
    BB_ERRO, BB_OTIMO, BB_META_ATINGIDA, BB_LIMITE_NOS, BB_LIMITE_TEMPO
} MotivoTerminoBB;

typedef struct ResultadoBB {
    MotivoTerminoBB motivo;
    unsigned long long nos;
    double limiteInferior;
    /* Instrumentacao experimental (somente leitura; nao altera a busca):
     * nos podados por limite, atualizacoes do incumbente (inclusive os
     * incumbentes iniciais dos drones) e segundos ate o ultimo incumbente. */
    unsigned long long podados, atualizacoesIncumbente;
    double segundosAteMelhor;
} ResultadoBB;

/* Meta >= 0 permite parar quando Cmax_drones <= tempo do caminhao.
 * Meta=-1 desativa parada por alvo. Otimalidade aqui e das quantidades sob
 * ordem/regra fixas. Atingir meta nao afirma otimo isolado dos drones.
 * Reconstroi tambem o cronograma recebido como incumbente inicial, se viavel. */
double escalonarMissoesDroneBBMeta(const Instancia *inst, MissaoDrone *missoes,
                                 int quantidade, unsigned long long maxNos,
                                 double meta, ResultadoBB *resultado);

/* Prazo absoluto em relogioSA(); zero desativa. Mesma busca de quantidades. */
double escalonarMissoesDroneBBPrazo(const Instancia *inst, MissaoDrone *missoes,
    int quantidade, unsigned long long maxNos, double meta, double prazo, ResultadoBB *resultado);
/* TSP do conjunto fixo do caminhao; preserva incumbente sob limites.
 * Bound lagrangiano de MST com conexoes (1-tree na raiz), oito passos.
 * Otimalidade numerica com tolerancia relativa 1e-10; nao do PDSTSP-C inteiro. */
int otimizarCaminhaoBB(const Instancia *inst, Solucao *s,
    unsigned long long maxNos, double prazo, ResultadoBB *resultado);

/* Caminhao: clientes sem os depositos inicial/final, implicitos no indice 0.
 * Drones: horarios em minutos e tempoDrone incluindo a missao completa.
 * Retorna 1 para solucao viavel; 0 e makespan INFINITY em caso de erro.
 * Nao escolhe horarios nem quantidades de drones. */
int calcularMakespan(const Instancia *inst, Solucao *solucao);

#endif
