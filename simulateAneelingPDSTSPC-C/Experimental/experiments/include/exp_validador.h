#ifndef EXP_VALIDADOR_H
#define EXP_VALIDADOR_H
/* Validacao independente e metodos exatos de referencia.
 *
 * Este modulo NAO usa lerInstancias.c, cv.c nem SA.c: possui leitor proprio
 * dos arquivos oficiais e recalcula a funcao objetivo do zero. Modelo:
 *  - caminhao: deposito 0 -> rota -> deposito 0, distancia Manhattan,
 *    tempo = distancia / TRUCK_SPEED * 60 (minutos);
 *  - drones: tau_kj (minutos, missao completa deposito-cliente-deposito) para
 *    k drones cooperando; -1 indica combinacao inviavel (peso/energia/autonomia
 *    ja incorporados na matriz oficial); intervalos [inicio, fim);
 *  - frota identica: em todo instante, soma de k das missoes ativas <= m;
 *  - makespan = max(tempo do caminhao, termino da ultima missao). */
#include <stdbool.h>

#define VAL_MAX_ERROS 24

typedef struct InstanciaVal {
    int n;          /* nos, incluindo o deposito 0 */
    int m;          /* drones */
    double velocidade, pesoBateria, capacidadeBateria, correnteMaxima, tensao;
    double *x, *y, *peso;
    double *tau;    /* tau[i*(m+1)+k]; <0 = inviavel; i=0 nao usado */
    double *dist;   /* tempo do caminhao i->j (minutos), n*n */
} InstanciaVal;

typedef struct MissaoVal { int cliente, k; double inicio, fim; } MissaoVal;

typedef struct ResultadoValidacao {
    bool viavel;
    /* Verificacoes individuais (true = aprovada). */
    bool coberturaCompleta, semDuplicados, idsValidos, depositoNasExtremidades;
    bool elegibilidade, quantidadeSuficiente, restricoesFisicasTau, duracoesConsistentes;
    bool iniciosValidos, capacidadeFrota, tempoCaminhaoCorreto, tempoDronesCorreto, makespanCorreto;
    double tempoCaminhao, tempoDrones, makespan;
    int clientesCaminhao, clientesDrones, missoesColaborativas, maiorK, picoDrones;
    double utilizacaoFrota;  /* soma(k*duracao) / (m * tempoDrones); null se sem drones */
    int nErros;
    char erros[VAL_MAX_ERROS][192];
} ResultadoValidacao;

int lerInstanciaVal(const char *arquivo, const char *arquivoTau, InstanciaVal *in);
void liberarInstanciaVal(InstanciaVal *in);
double tauVal(const InstanciaVal *in, int cliente, int k); /* INFINITY se inviavel */
int minDronesVal(const InstanciaVal *in, int cliente);      /* 0 se inelegivel */

/* Valida rota/missoes e compara com os valores informados (NAN = nao comparar). */
void validarSolucaoVal(const InstanciaVal *in, const int *rota, int nRota,
                       const MissaoVal *missoes, int nMissoes,
                       double makespanInformado, double caminhaoInformado,
                       double dronesInformado, ResultadoValidacao *r);

/* ---- Exatos de referencia (independentes do codigo do projeto) ---- */

/* TSP exato por Held-Karp sobre clientes[] (<= 20) com deposito 0. */
double tspHeldKarpVal(const InstanciaVal *in, const int *clientes, int q, int *rotaOtima);
/* Limite inferior de 1-arvore com subgradiente (valido a cada passo). */
double tspUmaArvoreVal(const InstanciaVal *in, const int *clientes, int q, int passos);

/* Escalonamento exato dos drones (todas as ordens e quantidades), por
 * enumeracao de escalonamentos semi-ativos com poda; q <= 10.
 * Retorna o menor termino; escreve missoes otimas em saida (se nao NULL).
 * maxNos=0 sem limite; *completo=false se o limite interrompeu (valor = UB). */
double dronesExatoVal(const InstanciaVal *in, const int *clientes, int q,
                      MissaoVal *saida, unsigned long long maxNos,
                      unsigned long long *nos, bool *completo);

/* PDSTSP-C exato por enumeracao das particoes (n-1 <= 12). */
typedef struct ResultadoExatoVal {
    double otimo;
    int nRota, nMissoes;
    int rota[16];
    MissaoVal missoes[16];
    unsigned long long particoes, nosDrones;
    bool completo;
    double segundos;
} ResultadoExatoVal;
int pdstspcExatoVal(const InstanciaVal *in, unsigned long long maxNosPorParticao,
                    ResultadoExatoVal *r);

/* Limite inferior proprio e valido para o PDSTSP-C completo:
 * max( max_j min(ida_volta_j, min_k tau_jk),
 *      min { C : TSP_LB(F(C)) <= C } ), F(C) = inelegiveis U {j: min_k tau_jk > C}. */
typedef struct LimiteInferiorVal {
    double lbIndividual, lbParametrico, lbTspInelegiveis, lb;
    bool arredondadoInteiro;
} LimiteInferiorVal;
void limiteInferiorVal(const InstanciaVal *in, LimiteInferiorVal *r);

#endif
