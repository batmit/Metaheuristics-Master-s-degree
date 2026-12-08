/* Motor experimental do PDSTSP-C.
 *
 * Executa UMA tarefa por processo e imprime UM objeto JSON em stdout.
 * Reutiliza os algoritmos originais (cv.c, SA.c, lerInstancias.c) sem
 * reimplementa-los; a validacao usa o modulo independente exp_validador.c.
 *
 * Subcomandos:
 *   caracterizar  caracterizacao da instancia e limite inferior proprio
 *   construir     metodo construtivo (nn2opt | guloso | regret2)
 *   sa            Simulated Annealing (qualquer variante por --param)
 *   bb            avaliacao dos componentes Branch and Bound
 *   exato         solucao exata por enumeracao (instancias minusculas)
 *   testes        testes unitarios do validador e dos exatos de referencia
 *
 * Tempos: relogio monotonico (parede) e tempo de CPU do processo. */
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"
#include "exp_util.h"
#include "exp_validador.h"

#define VERSAO_MOTOR "1.0.0"

static const char *NOMES_TIPOS[] = {
    "TROCAR_CAMINHAO", "TROCAR_DRONES", "PARA_DRONES", "PARA_CAMINHAO",
    "ALTERAR_QUANTIDADE_DRONES", "REINSERIR_CAMINHAO", "DOIS_OPT_CAMINHAO",
    "MACRO_TROCA_RECURSOS", "MACRO_RECONSTRUCAO_PARCIAL", "PERTURBACAO_KICK",
    "BB_ELITE_PERIODICO", "BB_ESTAGNACAO_RECURSO", "PARA_DRONES_GRUPO", "PARA_CAMINHAO_GRUPO"
};
enum { NUM_BALDES = 14 };

/* ------------------------------------------------------------ instancia */
typedef struct Contexto {
    const char *arquivo, *arquivoTau;
    Instancia inst;
    InstanciaVal val;
} Contexto;

static int carregar(Contexto *c, int argc, char **argv)
{
    c->arquivo = argTexto(argc, argv, "--instancia", NULL);
    c->arquivoTau = argTexto(argc, argv, "--tau", NULL);
    if (!c->arquivo || !c->arquivoTau) { fprintf(stderr, "Informe --instancia e --tau.\n"); return 0; }
    memset(&c->inst, 0, sizeof c->inst);
    if (!lerInstancia(c->arquivo, &c->inst)) return 0;
    alocarInstancias(&c->inst);
    if (!c->inst.tempoCaminhao || !c->inst.tempoDrone) return 0;
    construirMatrizCaminhao(&c->inst);
    if (!lerTemposDrone(c->arquivoTau, &c->inst)) return 0;
    if (!lerInstanciaVal(c->arquivo, c->arquivoTau, &c->val)) return 0;
    return 1;
}

static void descarregar(Contexto *c)
{
    liberarInstancia(&c->inst);
    liberarInstanciaVal(&c->val);
}

/* ------------------------------------------------------- serializacao */
static void escreverValidacao(ExpJson *j, const char *chave, const ResultadoValidacao *r)
{
    jsonObjeto(j, chave);
    jsonLogico(j, "viavel", r->viavel);
    jsonObjeto(j, "verificacoes");
    jsonLogico(j, "cobertura_completa", r->coberturaCompleta);
    jsonLogico(j, "sem_duplicados", r->semDuplicados);
    jsonLogico(j, "ids_validos", r->idsValidos);
    jsonLogico(j, "deposito_nas_extremidades", r->depositoNasExtremidades);
    jsonLogico(j, "elegibilidade_drone", r->elegibilidade);
    jsonLogico(j, "quantidade_drones_suficiente", r->quantidadeSuficiente);
    jsonLogico(j, "peso_energia_autonomia_tau", r->restricoesFisicasTau);
    jsonLogico(j, "duracoes_consistentes", r->duracoesConsistentes);
    jsonLogico(j, "horarios_validos", r->iniciosValidos);
    jsonLogico(j, "capacidade_frota_sem_sobreposicao", r->capacidadeFrota);
    jsonLogico(j, "tempo_caminhao_correto", r->tempoCaminhaoCorreto);
    jsonLogico(j, "tempo_drones_correto", r->tempoDronesCorreto);
    jsonLogico(j, "makespan_correto", r->makespanCorreto);
    jsonFimObjeto(j);
    jsonNumero(j, "tempo_caminhao_recalculado", r->tempoCaminhao);
    jsonNumero(j, "tempo_drones_recalculado", r->tempoDrones);
    jsonNumero(j, "makespan_recalculado", r->makespan);
    jsonInteiro(j, "clientes_caminhao", r->clientesCaminhao);
    jsonInteiro(j, "clientes_drones", r->clientesDrones);
    jsonInteiro(j, "missoes_colaborativas", r->missoesColaborativas);
    jsonInteiro(j, "maior_quantidade_drones_missao", r->maiorK);
    jsonInteiro(j, "pico_drones_simultaneos", r->picoDrones);
    jsonNumero(j, "utilizacao_frota", r->utilizacaoFrota);
    jsonLista(j, "erros");
    for (int i = 0; i < r->nErros && i < VAL_MAX_ERROS; i++) jsonTexto(j, NULL, r->erros[i]);
    jsonFimLista(j);
    jsonFimObjeto(j);
}

/* Valida uma Solucao do projeto pelo modulo independente. */
static void validar(const Contexto *c, const Solucao *s, ResultadoValidacao *r)
{
    int *rota = malloc((size_t)(s->numMissoesCaminhao + 1) * sizeof(int));
    MissaoVal *ms = malloc((size_t)(s->numMissoesDrone + 1) * sizeof(MissaoVal));
    if (!rota || !ms) { memset(r, 0, sizeof *r); free(rota); free(ms); return; }
    for (int i = 0; i < s->numMissoesCaminhao; i++) rota[i] = s->missaoCaminhao[i].n;
    for (int i = 0; i < s->numMissoesDrone; i++)
        ms[i] = (MissaoVal){s->missaoDrone[i].cliente, s->missaoDrone[i].qtdDrones,
                            s->missaoDrone[i].tempoInicio, s->missaoDrone[i].tempoFim};
    validarSolucaoVal(&c->val, rota, s->numMissoesCaminhao, ms, s->numMissoesDrone,
                      s->makespan, s->tempoCaminhao, s->tempoDrones, r);
    free(rota); free(ms);
}

static void escreverSolucao(ExpJson *j, const char *chave, const Solucao *s)
{
    jsonObjeto(j, chave);
    jsonNumero(j, "makespan", s->makespan);
    jsonNumero(j, "tempo_caminhao", s->tempoCaminhao);
    jsonNumero(j, "tempo_drones", s->tempoDrones);
    jsonLista(j, "rota");
    for (int i = 0; i < s->numMissoesCaminhao; i++) jsonInteiro(j, NULL, s->missaoCaminhao[i].n);
    jsonFimLista(j);
    jsonLista(j, "missoes");
    for (int i = 0; i < s->numMissoesDrone; i++) {
        const MissaoDrone *m = &s->missaoDrone[i];
        jsonLista(j, NULL);
        jsonInteiro(j, NULL, m->cliente); jsonInteiro(j, NULL, m->qtdDrones);
        jsonNumero(j, NULL, m->tempoInicio); jsonNumero(j, NULL, m->tempoFim);
        jsonFimLista(j);
    }
    jsonFimLista(j);
    jsonFimObjeto(j);
}

static void escreverCabecalho(ExpJson *j, const char *sub, const Contexto *c)
{
    jsonTexto(j, "subcomando", sub);
    jsonTexto(j, "versao_motor", VERSAO_MOTOR);
    jsonTexto(j, "arquivo_instancia", c->arquivo);
    jsonInteiro(j, "n_clientes", c->inst.n - 1);
    jsonInteiro(j, "num_drones", c->inst.numDrones);
#ifdef RAND_MAX
    jsonInteiro(j, "rand_max", RAND_MAX);
#endif
}

/* ---------------------------------------------------------- parametros */
typedef struct CampoParam { const char *nome; char tipo; size_t deslocamento; } CampoParam;
#define CAMPO(nome, tipo) {#nome, tipo, offsetof(ParametrosSA, nome)}
static const CampoParam CAMPOS[] = {
    CAMPO(alpha, 'd'), CAMPO(gamma, 'd'), CAMPO(saMax, 'i'), CAMPO(tempInicial, 'd'),
    CAMPO(tempFinal, 'd'), CAMPO(pesosAdaptativos, 'b'), CAMPO(taxaAdaptacao, 'd'),
    CAMPO(pesoMinimo, 'd'), CAMPO(movimentosGrupo, 'b'), CAMPO(trocasSimultaneas, 'b'),
    CAMPO(reconstrucaoParcial, 'b'), CAMPO(probTroca, 'd'), CAMPO(probReconstrucao, 'd'),
    CAMPO(fracaoMinima, 'd'), CAMPO(fracaoMaxima, 'd'), CAMPO(folgaElite, 'd'),
    CAMPO(niveisSemMelhoraRetomada, 'i'), CAMPO(maxRetomadas, 'i'), CAMPO(reaquecimento, 'd'),
    CAMPO(minimoAvaliacoes, 'i'), CAMPO(niveisParada, 'i'), CAMPO(limiteSegundos, 'd'),
    CAMPO(refinoFinalBB, 'b'), CAMPO(bbPeriodico, 'b'), CAMPO(niveisSemMelhoraBB, 'i'),
    CAMPO(maxNosBB, 'u'), CAMPO(estagnacaoRecursoBB, 'i'), CAMPO(segundosPorBB, 'd'),
    CAMPO(apenasGargaloBBCaminhao, 'b'), CAMPO(perturbacaoCaminhao, 'i'),
    CAMPO(niveisPerturbacao, 'i'), CAMPO(maxPerturbacoes, 'i'), CAMPO(gatilhoFracaoT0, 'd'),
    CAMPO(reaquecimentoFracaoT0, 'd'), CAMPO(segundosTrocaRecursos, 'd'),
    CAMPO(mascaraMovimentosDesativados, 'm'), CAMPO(maxAvaliacoes, 'u'),
};
enum { NUM_CAMPOS = sizeof CAMPOS / sizeof CAMPOS[0] };

static int aplicarParametro(ParametrosSA *p, const char *atribuicao)
{
    char nome[64];
    const char *igual = strchr(atribuicao, '=');
    if (!igual || igual == atribuicao || (size_t)(igual - atribuicao) >= sizeof nome) return 0;
    memcpy(nome, atribuicao, (size_t)(igual - atribuicao));
    nome[igual - atribuicao] = '\0';
    const char *valor = igual + 1;
    char *fim = NULL;
    for (int i = 0; i < NUM_CAMPOS; i++) {
        if (strcmp(CAMPOS[i].nome, nome)) continue;
        char *base = (char *)p + CAMPOS[i].deslocamento;
        switch (CAMPOS[i].tipo) {
        case 'd': { double v = strtod(valor, &fim); if (fim == valor || *fim) return 0; *(double *)base = v; return 1; }
        case 'i': { long v = strtol(valor, &fim, 10); if (fim == valor || *fim) return 0; *(int *)base = (int)v; return 1; }
        case 'u': { unsigned long long v = strtoull(valor, &fim, 10); if (fim == valor || *fim) return 0; *(unsigned long long *)base = v; return 1; }
        case 'm': { unsigned long v = strtoul(valor, &fim, 10); if (fim == valor || *fim) return 0; *(unsigned *)base = (unsigned)v; return 1; }
        case 'b': {
            if (!strcmp(valor, "1") || !strcmp(valor, "true")) *(bool *)base = true;
            else if (!strcmp(valor, "0") || !strcmp(valor, "false")) *(bool *)base = false;
            else return 0;
            return 1;
        }
        }
    }
    return 0;
}

static void escreverParametros(ExpJson *j, const ParametrosSA *p)
{
    jsonObjeto(j, "parametros");
    for (int i = 0; i < NUM_CAMPOS; i++) {
        const char *base = (const char *)p + CAMPOS[i].deslocamento;
        switch (CAMPOS[i].tipo) {
        case 'd': jsonNumero(j, CAMPOS[i].nome, *(const double *)base); break;
        case 'i': jsonInteiro(j, CAMPOS[i].nome, *(const int *)base); break;
        case 'u': jsonNatural(j, CAMPOS[i].nome, *(const unsigned long long *)base); break;
        case 'm': jsonNatural(j, CAMPOS[i].nome, *(const unsigned *)base); break;
        case 'b': jsonLogico(j, CAMPOS[i].nome, *(const bool *)base); break;
        }
    }
    jsonFimObjeto(j);
}

static unsigned mascaraDeNomes(const char *lista)
{
    unsigned mascara = 0;
    if (!lista || !*lista) return 0;
    char copia[512];
    snprintf(copia, sizeof copia, "%s", lista);
    for (char *t = strtok(copia, ","); t; t = strtok(NULL, ",")) {
        int achou = 0;
        for (int i = 0; i < NUM_MOVIMENTOS; i++)
            if (!strcmp(t, NOMES_TIPOS[i])) { mascara |= 1u << i; achou = 1; }
        if (!achou) { fprintf(stderr, "Movimento desconhecido: %s\n", t); exit(2); }
    }
    return mascara;
}

/* --------------------------------------------------------- construcao */
typedef struct InfoConstrucao {
    const char *metodo;
    bool interrompida, ok;
    double segundos;
    unsigned long long avaliacoes;
} InfoConstrucao;

/* nn2opt: construtivo original. guloso/regret2: operador de reparo original
 * aplicado com remocao integral (fracao 1.0) a partir da rota nn2opt; a
 * reinsercao percorre todos os clientes. Na interrupcao pelo prazo, o
 * operador devolve a entrada (nn2opt) e a interrupcao e registrada. */
static int construir(const Contexto *c, const char *metodo, Solucao *s, double prazoSegundos,
                     InfoConstrucao *info)
{
    memset(info, 0, sizeof *info);
    info->metodo = metodo;
    double inicio = expRelogio();
    int ok = construirSolucaoInicial(&c->inst, s);
    if (ok && (!strcmp(metodo, "guloso") || !strcmp(metodo, "regret2"))) {
        Solucao base = {0};
        alocarSolucao((Instancia *)&c->inst, &base);
        ok = base.missaoCaminhao && base.missaoDrone && base.prefixosDrone;
        if (ok) {
            ok = construirSolucaoInicial(&c->inst, &base);
            ResultadoRegretCV rr = {0};
            double prazo = prazoSegundos > 0 ? relogioSA() + prazoSegundos : 0;
            if (ok) ok = reconstruirParcialRegretCV(&c->inst, &base, s, 1.0, 1.0,
                                                    !strcmp(metodo, "regret2"), prazo, &rr);
            info->interrompida = rr.interrompida;
            info->avaliacoes = rr.avaliacoes;
        }
        liberarSolucao(&base);
    } else if (ok && strcmp(metodo, "nn2opt")) {
        fprintf(stderr, "Metodo construtivo desconhecido: %s\n", metodo);
        ok = 0;
    }
    if (ok) ok = calcularMakespan(&c->inst, s);
    info->ok = ok;
    info->segundos = expRelogio() - inicio;
    return ok;
}

/* ---------------------------------------------------------- observadores */
typedef struct PontoNivel { double t, temperatura, atual, melhor; int nivel; unsigned long long aval; } PontoNivel;
typedef struct PontoMelhoria { double t, makespan, caminhao, drones, temperatura; unsigned long long aval, iter; } PontoMelhoria;
typedef struct Balde {
    unsigned long long tentativas, alteraram, aceitos, melhoraAtual, novosMelhores, semEfeito;
    double ganhoAtual, ganhoGlobal, segundos;
} Balde;

typedef struct Observador {
    double t0;
    int intervaloNiveis;
    double intervaloSegundos, ultimoT;
    int maxPontos;
    PontoNivel *niveis; int nNiveis, capNiveis;
    PontoMelhoria *melhorias; int nMelhorias, capMelhorias;
    bool truncado;
    PontoNivel ultimoNivel; bool temUltimo;
    Balde baldes[NUM_BALDES];
    double melhorAnterior;
} Observador;

static void observarNivel(const RegistroNivelSA *r, void *ctx)
{
    Observador *o = ctx;
    double t = expRelogio() - o->t0;
    PontoNivel p = {t, r->temperatura, r->atual, r->melhor, r->nivel, r->avaliacoes};
    o->ultimoNivel = p; o->temUltimo = true;
    bool registrar = o->nNiveis == 0 ||
        (o->intervaloNiveis > 0 && r->nivel % o->intervaloNiveis == 0) ||
        (o->intervaloSegundos > 0 && t - o->ultimoT >= o->intervaloSegundos);
    if (!registrar) return;
    if (o->nNiveis >= o->maxPontos) { o->truncado = true; return; }
    if (o->nNiveis == o->capNiveis) {
        int nova = o->capNiveis ? 2 * o->capNiveis : 256;
        PontoNivel *v = realloc(o->niveis, (size_t)nova * sizeof *v);
        if (!v) return;
        o->niveis = v; o->capNiveis = nova;
    }
    o->niveis[o->nNiveis++] = p;
    o->ultimoT = t;
}

static void observarMelhoria(const RegistroMelhoriaSA *r, void *ctx)
{
    Observador *o = ctx;
    if (o->nMelhorias >= o->maxPontos) { o->truncado = true; return; }
    if (o->nMelhorias == o->capMelhorias) {
        int nova = o->capMelhorias ? 2 * o->capMelhorias : 128;
        PontoMelhoria *v = realloc(o->melhorias, (size_t)nova * sizeof *v);
        if (!v) return;
        o->melhorias = v; o->capMelhorias = nova;
    }
    o->melhorias[o->nMelhorias++] = (PontoMelhoria){expRelogio() - o->t0, r->makespan, r->tempoCaminhao,
                                                   r->tempoDrones, r->temperatura, r->avaliacoes, r->iteracoes};
}

static void observarMovimento(const RegistroMovimentoSA *r, void *ctx)
{
    Observador *o = ctx;
    int b = r->tipo;
    if (b == PARA_DRONES && r->clientesTransferidos > 1) b = 12;
    else if (b == PARA_CAMINHAO && r->clientesTransferidos > 1) b = 13;
    if (b < 0 || b >= NUM_BALDES) return;
    Balde *x = &o->baldes[b];
    x->tentativas++;
    x->alteraram += r->alterou;
    x->semEfeito += !r->alterou;
    x->aceitos += r->aceito;
    x->segundos += r->segundos;
    if (r->melhorouAtual) { x->melhoraAtual++; if (isfinite(r->delta)) x->ganhoAtual += -r->delta; }
    if (r->novoMelhorGlobal) x->novosMelhores++;
    if (r->melhorGlobal < o->melhorAnterior - 1e-9) {
        x->ganhoGlobal += o->melhorAnterior - r->melhorGlobal;
        o->melhorAnterior = r->melhorGlobal;
    }
}

/* ------------------------------------------------------------- caracterizar */
static int cmdCaracterizar(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    double t0 = expRelogio();
    const InstanciaVal *v = &c.val;
    int N = v->n - 1, m = v->m;
    ExpJson j;
    jsonIniciar(&j, stdout);
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "caracterizar", &c);
    jsonObjeto(&j, "parametros_fisicos");
    jsonNumero(&j, "truck_speed", v->velocidade);
    jsonNumero(&j, "battery_weight", v->pesoBateria);
    jsonNumero(&j, "battery_capacity", v->capacidadeBateria);
    jsonNumero(&j, "max_discharge_current", v->correnteMaxima);
    jsonNumero(&j, "voltage", v->tensao);
    jsonFimObjeto(&j);
    /* Elegibilidade e quantidade minima de drones. */
    int elegiveis = 0, *distribuicao = calloc((size_t)m + 2, sizeof(int));
    double pMin = INFINITY, pMax = -INFINITY, pSoma = 0, pSoma2 = 0;
    double pElegMin = INFINITY, pElegMax = -INFINITY, pInelMin = INFINITY, pInelMax = -INFINITY;
    double tauMinSoma = 0, cargaMinSoma = 0, distDepSoma = 0, viagemSoma = 0;
    int kViavelMax = 0, monotonia = 0, coordenadasRepetidas = 0;
    for (int i = 1; i <= N; i++) {
        double w = v->peso[i];
        pMin = fmin(pMin, w); pMax = fmax(pMax, w); pSoma += w; pSoma2 += w * w;
        int kmin = minDronesVal(v, i);
        if (distribuicao) distribuicao[kmin]++;
        double tmin = INFINITY, cmin = INFINITY;
        for (int k = 1; k <= m; k++) {
            double t = tauVal(v, i, k);
            if (!isfinite(t)) continue;
            if (k > kViavelMax) kViavelMax = k;
            tmin = fmin(tmin, t); cmin = fmin(cmin, k * t);
            if (k > 1 && isfinite(tauVal(v, i, k - 1)) && t > tauVal(v, i, k - 1) + 1e-9) monotonia++;
        }
        if (kmin) {
            elegiveis++; tauMinSoma += tmin; cargaMinSoma += cmin;
            pElegMin = fmin(pElegMin, w); pElegMax = fmax(pElegMax, w);
        } else {
            pInelMin = fmin(pInelMin, w); pInelMax = fmax(pInelMax, w);
        }
        distDepSoma += v->dist[i] * v->velocidade / 60.0;
        viagemSoma += 2 * v->dist[i];
        for (int k = 1; k < i; k++) if (v->x[k] == v->x[i] && v->y[k] == v->y[i]) { coordenadasRepetidas++; break; }
    }
    jsonInteiro(&j, "clientes_elegiveis", elegiveis);
    jsonInteiro(&j, "clientes_nao_elegiveis", N - elegiveis);
    jsonNumero(&j, "percentual_elegiveis", N ? 100.0 * elegiveis / N : NAN);
    jsonObjeto(&j, "peso_encomendas");
    jsonNumero(&j, "minimo", pMin); jsonNumero(&j, "maximo", pMax);
    jsonNumero(&j, "media", pSoma / N);
    jsonNumero(&j, "desvio_padrao_amostral", N > 1 ? sqrt(fmax(0, (pSoma2 - pSoma * pSoma / N) / (N - 1))) : NAN);
    jsonNumero(&j, "maximo_elegiveis", pElegMax); jsonNumero(&j, "minimo_elegiveis", pElegMin);
    jsonNumero(&j, "minimo_nao_elegiveis", pInelMin); jsonNumero(&j, "maximo_nao_elegiveis", pInelMax);
    jsonFimObjeto(&j);
    jsonObjeto(&j, "distribuicao_min_drones");
    for (int k = 0; k <= m && distribuicao; k++) {
        char chave[32];
        if (k == 0) snprintf(chave, sizeof chave, "inelegivel");
        else snprintf(chave, sizeof chave, "%d", k);
        jsonInteiro(&j, chave, distribuicao[k]);
    }
    jsonFimObjeto(&j);
    free(distribuicao);
    jsonInteiro(&j, "maior_k_viavel_em_tau", kViavelMax);
    jsonInteiro(&j, "pares_tau_nao_monotonos", monotonia);
    jsonNumero(&j, "media_menor_tau_elegiveis_min", elegiveis ? tauMinSoma / elegiveis : NAN);
    jsonNumero(&j, "carga_minima_total_drones_min", cargaMinSoma);
    jsonNumero(&j, "carga_minima_por_drone_min", m ? cargaMinSoma / m : NAN);
    /* Espaco. */
    double xmin = INFINITY, xmax = -INFINITY, ymin = INFINITY, ymax = -INFINITY, cx = 0, cy = 0, vizSoma = 0;
    for (int i = 1; i <= N; i++) {
        xmin = fmin(xmin, v->x[i]); xmax = fmax(xmax, v->x[i]);
        ymin = fmin(ymin, v->y[i]); ymax = fmax(ymax, v->y[i]);
        cx += v->x[i]; cy += v->y[i];
        double menor = INFINITY;
        for (int k = 1; k <= N; k++)
            if (k != i) menor = fmin(menor, fabs(v->x[i] - v->x[k]) + fabs(v->y[i] - v->y[k]));
        if (isfinite(menor)) vizSoma += menor;
    }
    jsonObjeto(&j, "espaco");
    jsonTexto(&j, "metrica_distancia_caminhao", "Manhattan (L1); tempo = distancia / TRUCK_SPEED * 60 min");
    jsonNumero(&j, "x_min", xmin); jsonNumero(&j, "x_max", xmax);
    jsonNumero(&j, "y_min", ymin); jsonNumero(&j, "y_max", ymax);
    jsonNumero(&j, "deposito_x", v->x[0]); jsonNumero(&j, "deposito_y", v->y[0]);
    jsonNumero(&j, "centroide_x", cx / N); jsonNumero(&j, "centroide_y", cy / N);
    double largura = xmax - xmin, altura = ymax - ymin;
    jsonNumero(&j, "deposito_posicao_relativa_x", largura > 0 ? (v->x[0] - xmin) / largura : NAN);
    jsonNumero(&j, "deposito_posicao_relativa_y", altura > 0 ? (v->y[0] - ymin) / altura : NAN);
    jsonNumero(&j, "distancia_media_deposito_L1", distDepSoma / N);
    jsonNumero(&j, "distancia_media_vizinho_mais_proximo_L1", vizSoma / N);
    jsonInteiro(&j, "clientes_com_coordenada_repetida", coordenadasRepetidas);
    jsonNumero(&j, "soma_ida_volta_caminhao_min", viagemSoma);
    jsonFimObjeto(&j);
    /* Solucoes de referencia simples (deterministicas). */
    Solucao s = {0};
    alocarSolucao(&c.inst, &s);
    InfoConstrucao info;
    if (construir(&c, "nn2opt", &s, 0, &info))
        jsonNumero(&j, "makespan_nn2opt_somente_caminhao", s.makespan);
    else jsonNulo(&j, "makespan_nn2opt_somente_caminhao");
    liberarSolucao(&s);
    LimiteInferiorVal lb;
    limiteInferiorVal(v, &lb);
    jsonObjeto(&j, "limite_inferior_proprio");
    jsonNumero(&j, "lb_individual", lb.lbIndividual);
    jsonNumero(&j, "lb_parametrico", lb.lbParametrico);
    jsonNumero(&j, "lb_tsp_inelegiveis", lb.lbTspInelegiveis);
    jsonNumero(&j, "lb", lb.lb);
    jsonLogico(&j, "arredondado_para_inteiro", lb.arredondadoInteiro);
    jsonTexto(&j, "metodo", "max(max_j min(ida_volta_j, min_k tau_jk), min{C: TSP_LB(F(C)) <= C}); TSP_LB = Held-Karp (|F|<=12) ou 1-arvore lagrangiana (80 passos)");
    jsonFimObjeto(&j);
    jsonNumero(&j, "segundos", expRelogio() - t0);
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    descarregar(&c);
    return 0;
}

/* -------------------------------------------------------------- construir */
static int cmdConstruir(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    const char *metodo = argTexto(argc, argv, "--metodo", "nn2opt");
    unsigned semente = (unsigned)argInteiro(argc, argv, "--semente", 1);
    double prazo = argReal(argc, argv, "--prazo-segundos", 300);
    Solucao s = {0};
    alocarSolucao(&c.inst, &s);
    srand(semente);
    double cpu0 = expCpu();
    InfoConstrucao info;
    int ok = construir(&c, metodo, &s, prazo, &info);
    double cpu = expCpu() - cpu0;
    ResultadoValidacao rv;
    if (ok) validar(&c, &s, &rv);
    ExpJson j;
    jsonIniciar(&j, stdout);
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "construir", &c);
    jsonTexto(&j, "status", ok ? "ok" : "falha");
    jsonTexto(&j, "metodo", metodo);
    jsonInteiro(&j, "semente", semente);
    jsonNumero(&j, "makespan", ok ? s.makespan : NAN);
    jsonNumero(&j, "tempo_total_s", info.segundos);
    jsonNumero(&j, "tempo_cpu_s", cpu0 >= 0 ? cpu : NAN);
    jsonLogico(&j, "interrompido_por_prazo", info.interrompida);
    jsonNatural(&j, "avaliacoes_reparo", info.avaliacoes);
    if (ok) { escreverSolucao(&j, "solucao", &s); escreverValidacao(&j, "validacao", &rv); }
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    liberarSolucao(&s);
    descarregar(&c);
    return ok ? 0 : 6;
}

/* --------------------------------------------------------------------- sa */
typedef struct Acumulado {
    unsigned long long iteracoes, avaliacoes, aceitos, melhorasAtual, pioresAceitos, novosMelhores, niveis;
    double tCalibracao, tBusca, tConstrucao;
    int reinicios;
} Acumulado;

static void escreverEstatisticas(ExpJson *j, const EstatisticasSA *e)
{
    jsonObjeto(j, "estatisticas_sa");
#define EU(campo) jsonNatural(j, #campo, e->campo)
#define ED(campo) jsonNumero(j, #campo, e->campo)
#define EB(campo) jsonLogico(j, #campo, e->campo)
    EU(avaliacoes); EU(iteracoes); EU(aceitos); EU(melhorasAtual); EU(pioresAceitos);
    EU(novosMelhoresGlobais); EU(niveis); EU(avaliacoesAteMelhor); EU(iteracoesAteMelhor);
    ED(segundosAteMelhor); ED(segundosCalibracao); ED(segundosBusca);
    ED(temperaturaInicial); ED(temperaturaFinal); ED(makespanAtualFinal);
    EB(terminouPorTempo); EB(terminouPorEstagnacao); EB(terminouPorAvaliacoes);
    EU(trocas); EU(reconstrucoes); EU(trocasAceitas); EU(reconstrucoesAceitas); EU(melhoriasMacro);
    EU(retomadas); EU(retomadasDeOutraAtribuicao); jsonInteiro(j, "atribuicoesElite", e->atribuicoesElite);
    EU(tentativasPerturbacao); EU(perturbacoesCaminhao); ED(segundosPerturbacao);
    EU(chamadasReparoRegret); EU(avaliacoesReparoRegret); EU(kicksReconstrucao);
    EU(removidosRegretCaminhao); EU(removidosRegretDrones); EU(reparosRegretInterrompidos);
    EU(clientesParaDrones); EU(clientesParaCaminhao);
    EU(gatilhosBBElite); EU(chamadasBBElite); EU(reutilizacoesBBElite); EU(nosBBElite);
    EU(melhoriasBBElite); EU(melhoriasGlobaisBBElite); ED(segundosBBElite); EU(podadosBBElite);
    jsonObjeto(j, "motivosBBElite");
    jsonNatural(j, "erro", e->motivosBBElite[BB_ERRO]);
    jsonNatural(j, "otimo_ordem_fixa", e->motivosBBElite[BB_OTIMO]);
    jsonNatural(j, "meta_atingida", e->motivosBBElite[BB_META_ATINGIDA]);
    jsonNatural(j, "limite_nos", e->motivosBBElite[BB_LIMITE_NOS]);
    jsonNatural(j, "limite_tempo", e->motivosBBElite[BB_LIMITE_TEMPO]);
    jsonFimObjeto(j);
    EU(chamadasBBFinalDrone); EU(nosBBFinalDrone); EU(melhoriasBBFinalDrone); ED(segundosBBFinalDrone);
    EU(chamadasBBCaminhao); EU(chamadasBBDrone); EU(nosBBCaminhao); EU(nosBBDrone);
    EU(melhoriasBBCaminhao); EU(melhoriasBBDrone); ED(segundosBBCaminhao); ED(segundosBBDrone);
#undef EU
#undef ED
#undef EB
    jsonFimObjeto(j);
}

static const char *motivoTermino(const EstatisticasSA *e, const ParametrosSA *p, double tempFinal)
{
    if (e->terminouPorTempo) return "limite_tempo";
    if (e->terminouPorAvaliacoes) return "limite_avaliacoes";
    if (e->terminouPorEstagnacao) return "estagnacao";
    if (tempFinal <= p->tempFinal * (1 + 1e-12)) return "temperatura_final";
    return "sem_movimento_disponivel";
}

/* Ativacoes de componentes (somadas sobre reinicios). */
#define LISTA_ATIVACOES(X) X(tentativasPerturbacao) X(perturbacoesCaminhao) X(chamadasReparoRegret) \
    X(kicksReconstrucao) X(reparosRegretInterrompidos) X(gatilhosBBElite) X(chamadasBBElite) \
    X(melhoriasBBElite) X(melhoriasGlobaisBBElite) X(chamadasBBFinalDrone) X(melhoriasBBFinalDrone) \
    X(chamadasBBCaminhao) X(chamadasBBDrone) X(melhoriasBBCaminhao) X(melhoriasBBDrone) \
    X(trocas) X(reconstrucoes) X(trocasAceitas) X(reconstrucoesAceitas) X(melhoriasMacro) X(retomadas) X(niveis)
#define LISTA_ATIVACOES_S(X) X(segundosPerturbacao) X(segundosBBElite) X(segundosBBFinalDrone) \
    X(segundosBBCaminhao) X(segundosBBDrone)
#define CONTA(x) +1
enum { ATIV_N = 0 LISTA_ATIVACOES(CONTA), ATIV_S = 0 LISTA_ATIVACOES_S(CONTA) };
static void somarAtivacoes(const EstatisticasSA *e, unsigned long long *at, double *atS)
{
    int i = 0, k = 0;
#define SOMA(x) at[i++] += (unsigned long long)e->x;
#define SOMAS(x) atS[k++] += e->x;
    LISTA_ATIVACOES(SOMA) LISTA_ATIVACOES_S(SOMAS)
#undef SOMA
#undef SOMAS
    (void)i; (void)k;
}
static void escreverAtivacoes(ExpJson *j, const unsigned long long *at, const double *atS)
{
    int i = 0, k = 0;
    jsonObjeto(j, "ativacoes_componentes");
#define ESC(x) jsonNatural(j, #x, at[i++]);
#define ESCS(x) jsonNumero(j, #x, atS[k++]);
    LISTA_ATIVACOES(ESC) LISTA_ATIVACOES_S(ESCS)
#undef ESC
#undef ESCS
    jsonFimObjeto(j);
}

static int cmdSA(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    unsigned semente = (unsigned)argInteiro(argc, argv, "--semente", 1);
    const char *inicial = argTexto(argc, argv, "--inicial", "nn2opt");
    double orcamento = argReal(argc, argv, "--orcamento-segundos", 0);
    double prazoConstrucao = argReal(argc, argv, "--prazo-construcao-segundos", 300);
    bool comConvergencia = argInteiro(argc, argv, "--convergencia", 0) != 0;
    bool comVizinhancas = argInteiro(argc, argv, "--vizinhancas", 0) != 0;
    bool comSolucao = argInteiro(argc, argv, "--solucao", 1) != 0;

    ParametrosSA p = parametrosSARapido();
    for (int i = 1; i + 1 < argc; i++)
        if (!strcmp(argv[i], "--param") && !aplicarParametro(&p, argv[i + 1])) {
            fprintf(stderr, "Parametro invalido: %s\n", argv[i + 1]);
            return 2;
        }
    p.mascaraMovimentosDesativados |= mascaraDeNomes(argTexto(argc, argv, "--desativar", ""));
    if (!validarParametrosSA(&p)) { fprintf(stderr, "Parametros fora das faixas aceitas.\n"); return 2; }

    Observador o;
    memset(&o, 0, sizeof o);
    o.intervaloNiveis = (int)argInteiro(argc, argv, "--conv-niveis", 10);
    o.intervaloSegundos = argReal(argc, argv, "--conv-segundos", 0.25);
    o.maxPontos = (int)argInteiro(argc, argv, "--conv-max-pontos", 4000);
    EstatisticasSA e, eMelhor;
    memset(&e, 0, sizeof e); memset(&eMelhor, 0, sizeof eMelhor);
    p.estatisticas = &e;
    if (comConvergencia) {
        p.observarNivel = observarNivel; p.contextoObservador = &o;
        p.observarMelhoria = observarMelhoria; p.contextoMelhoria = &o;
    }
    if (comVizinhancas) { p.observarMovimento = observarMovimento; p.contextoMovimento = &o; }

    Solucao s = {0}, melhor = {0};
    alocarSolucao(&c.inst, &s);
    alocarSolucao(&c.inst, &melhor);
    melhor.makespan = INFINITY;
    double t0 = expRelogio(), cpu0 = expCpu();
    o.t0 = t0;
    Acumulado a;
    memset(&a, 0, sizeof a);
    double makespanInicial = NAN, tempoAteMelhor = NAN, temperatura0 = NAN;
    unsigned long long avaliacoesAteMelhor = 0;
    int ok = 1, falhaConstrucao = 0, interrompidaConstrucao = 0;
    const double limiteOriginal = p.limiteSegundos;
    char erro[160] = "";
    /* Registro por reinicio (regime de tempo igual) e ativacoes somadas. */
    enum { MAX_REG = 400 };
    typedef struct RegReinicio { unsigned sem; double ini, tCons, limite, tCal, tBusca, mk; int buscou, consInterrompida; } RegReinicio;
    RegReinicio *reg = calloc(MAX_REG, sizeof *reg);
    int nReg = 0, encerradoNaConstrucao = 0;
    double restanteUltimoInicio = NAN;
    unsigned long long at[ATIV_N] = {0};
    double atS[ATIV_S] = {0};
    for (;;) {
        double agora = expRelogio() - t0;
        if (orcamento > 0) {
            /* O orcamento cobre construcao, calibracao de T0, busca, hibridizacoes e reinicios. */
            double restante = orcamento - agora;
            if (restante <= 0 && a.reinicios > 0) break;
            restanteUltimoInicio = restante;
        }
        unsigned sem = a.reinicios == 0 ? semente : (unsigned)((semente * 1000003ULL + (unsigned)a.reinicios) & 0x7fffffffULL);
        srand(sem);
        double inicioReinicio = expRelogio() - t0;
        double prazoC = prazoConstrucao;
        if (orcamento > 0) prazoC = fmin(prazoC, fmax(1e-3, orcamento - inicioReinicio));
        InfoConstrucao info;
        if (!construir(&c, inicial, &s, prazoC, &info)) { ok = 0; falhaConstrucao = 1; snprintf(erro, sizeof erro, "falha na construcao %s", inicial); break; }
        interrompidaConstrucao |= info.interrompida;
        a.tConstrucao += info.segundos;
        if (a.reinicios == 0) {
            makespanInicial = s.makespan;
            o.melhorAnterior = s.makespan;
        }
        RegReinicio *rr = nReg < MAX_REG ? &reg[nReg++] : NULL;
        if (rr) *rr = (RegReinicio){sem, inicioReinicio, info.segundos, NAN, 0, 0, NAN, 0, info.interrompida};
        memset(&e, 0, sizeof e);
        int buscou = 0;
        if (orcamento > 0) {
            /* Tempo restante recalculado apos a construcao e antes do SA. */
            double restante = orcamento - (expRelogio() - t0);
            if (restante <= 0) {
                encerradoNaConstrucao = 1;  /* a solucao construida ainda e candidata */
            } else {
                p.limiteSegundos = limiteOriginal > 0 ? fmin(limiteOriginal, restante) : restante;
                buscou = 1;
            }
        } else buscou = 1;
        double temperatura = NAN;
        if (buscou) {
            if (rr) rr->limite = p.limiteSegundos;
            if (!resolverComCalibracaoSA(&c.inst, &s, &p, &temperatura)) { ok = 0; snprintf(erro, sizeof erro, "falha no SA (reinicio %d)", a.reinicios); break; }
            if (a.reinicios == 0) temperatura0 = temperatura;
            a.iteracoes += e.iteracoes; a.avaliacoes += e.avaliacoes; a.aceitos += e.aceitos;
            a.melhorasAtual += e.melhorasAtual; a.pioresAceitos += e.pioresAceitos;
            a.novosMelhores += e.novosMelhoresGlobais; a.niveis += e.niveis;
            a.tCalibracao += e.segundosCalibracao; a.tBusca += e.segundosBusca;
            somarAtivacoes(&e, at, atS);
        }
        if (!calcularMakespan(&c.inst, &s)) { ok = 0; snprintf(erro, sizeof erro, "solucao final invalida para calcularMakespan"); break; }
        if (rr) { rr->tCal = e.segundosCalibracao; rr->tBusca = e.segundosBusca; rr->mk = s.makespan; rr->buscou = buscou; }
        if (s.makespan < melhor.makespan - 1e-9 || a.reinicios == 0) {
            bool melhorou = s.makespan < melhor.makespan - 1e-9;
            melhor.numMissoesCaminhao = s.numMissoesCaminhao; melhor.numMissoesDrone = s.numMissoesDrone;
            memcpy(melhor.missaoCaminhao, s.missaoCaminhao, (size_t)s.numMissoesCaminhao * sizeof(Missao));
            memcpy(melhor.missaoDrone, s.missaoDrone, (size_t)s.numMissoesDrone * sizeof(MissaoDrone));
            melhor.makespan = s.makespan; melhor.tempoCaminhao = s.tempoCaminhao; melhor.tempoDrones = s.tempoDrones;
            /* Momento da melhor: inicio do reinicio + construcao + calibracao + busca ate a melhor. */
            if (buscou && e.novosMelhoresGlobais > 0)
                tempoAteMelhor = inicioReinicio + info.segundos + e.segundosCalibracao + e.segundosAteMelhor;
            else if (melhorou || a.reinicios == 0)
                tempoAteMelhor = inicioReinicio + info.segundos;
            avaliacoesAteMelhor = (a.avaliacoes - (buscou ? e.avaliacoes : 0)) + (buscou ? e.avaliacoesAteMelhor : 0);
            if (buscou) eMelhor = e;
        }
        a.reinicios++;
        if (orcamento <= 0 || encerradoNaConstrucao) break;
    }
    double tempoTotal = expRelogio() - t0, cpu = expCpu() - cpu0;
    /* Garante o ultimo nivel observado na trilha (mesmo alem do limite de pontos). */
    if (comConvergencia && o.temUltimo &&
        (o.nNiveis == 0 || o.niveis[o.nNiveis - 1].nivel != o.ultimoNivel.nivel)) {
        PontoNivel *vv = realloc(o.niveis, (size_t)(o.nNiveis + 1) * sizeof *vv);
        if (vv) { o.niveis = vv; o.niveis[o.nNiveis++] = o.ultimoNivel; o.capNiveis = o.nNiveis; }
    }
    ResultadoValidacao rv;
    bool temSolucao = ok && isfinite(melhor.makespan);
    if (temSolucao) validar(&c, &melhor, &rv);

    ExpJson j;
    jsonIniciar(&j, stdout);
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "sa", &c);
    jsonTexto(&j, "status", ok ? "ok" : "falha");
    jsonTexto(&j, "erro", ok ? NULL : erro);
    jsonInteiro(&j, "semente", semente);
    jsonTexto(&j, "inicial", inicial);
    p.limiteSegundos = limiteOriginal;
    p.estatisticas = NULL;
    escreverParametros(&j, &p);
    jsonTexto(&j, "regime", orcamento > 0 ? "orcamento_tempo_com_reinicios" : "criterio_original");
    jsonNumero(&j, "orcamento_segundos", orcamento > 0 ? orcamento : NAN);
    jsonInteiro(&j, "reinicios", a.reinicios);
    {
        /* Conformidade com o orcamento. No criterio original o teto cobre calibracao+busca
         * (a construcao inicial fica fora, como em main.c). */
        double consumido = orcamento > 0 ? tempoTotal : a.tCalibracao + a.tBusca;
        double solicitado = orcamento > 0 ? orcamento : limiteOriginal;
        jsonObjeto(&j, "orcamento");
        jsonTexto(&j, "regime", orcamento > 0 ? "tempo_igual: construcao+calibracao+busca+hibridizacoes+reinicios" :
                                                "criterio_original: teto limiteSegundos sobre calibracao+busca de uma execucao");
        jsonNumero(&j, "solicitado_s", solicitado > 0 ? solicitado : NAN);
        jsonNumero(&j, "consumido_s", consumido);
        jsonNumero(&j, "excedente_s", solicitado > 0 ? fmax(0.0, consumido - solicitado) : NAN);
        jsonNumero(&j, "excedente_percent", solicitado > 0 ? 100.0 * fmax(0.0, consumido - solicitado) / solicitado : NAN);
        jsonNumero(&j, "restante_no_inicio_do_ultimo_reinicio_s", restanteUltimoInicio);
        jsonLogico(&j, "encerrado_durante_construcao", encerradoNaConstrucao);
        jsonLista(&j, "colunas_reinicios");
        const char *cols[] = {"semente", "inicio_s", "construcao_s", "limite_concedido_ao_sa_s", "calibracao_s", "busca_s", "makespan", "executou_sa", "construcao_interrompida"};
        for (int i = 0; i < 9; i++) jsonTexto(&j, NULL, cols[i]);
        jsonFimLista(&j);
        jsonLista(&j, "reinicios");
        for (int i = 0; i < nReg && orcamento > 0; i++) {
            jsonLista(&j, NULL);
            jsonNatural(&j, NULL, reg[i].sem); jsonNumero(&j, NULL, reg[i].ini); jsonNumero(&j, NULL, reg[i].tCons);
            jsonNumero(&j, NULL, reg[i].limite); jsonNumero(&j, NULL, reg[i].tCal); jsonNumero(&j, NULL, reg[i].tBusca);
            jsonNumero(&j, NULL, reg[i].mk); jsonLogico(&j, NULL, reg[i].buscou); jsonLogico(&j, NULL, reg[i].consInterrompida);
            jsonFimLista(&j);
        }
        jsonFimLista(&j);
        jsonLogico(&j, "registro_reinicios_truncado", a.reinicios > MAX_REG);
        jsonFimObjeto(&j);
    }
    escreverAtivacoes(&j, at, atS);
    jsonNumero(&j, "makespan_inicial", makespanInicial);
    jsonNumero(&j, "makespan_final", temSolucao ? melhor.makespan : NAN);
    jsonNumero(&j, "melhor_makespan", temSolucao ? melhor.makespan : NAN);
    jsonNumero(&j, "makespan_corrente_final", a.reinicios == 1 ? e.makespanAtualFinal : NAN);
    jsonNumero(&j, "temperatura_inicial_calibrada", temperatura0);
    jsonNumero(&j, "tempo_construcao_s", a.tConstrucao);
    jsonNumero(&j, "tempo_calibracao_s", a.tCalibracao);
    jsonNumero(&j, "tempo_busca_s", a.tBusca);
    jsonNumero(&j, "tempo_total_s", tempoTotal);
    jsonNumero(&j, "tempo_cpu_s", cpu0 >= 0 ? cpu : NAN);
    jsonNumero(&j, "tempo_ate_melhor_s", tempoAteMelhor);
    jsonNatural(&j, "avaliacoes_ate_melhor", avaliacoesAteMelhor);
    jsonNatural(&j, "iteracoes", a.iteracoes);
    jsonNatural(&j, "avaliacoes", a.avaliacoes);
    jsonNatural(&j, "movimentos_aceitos", a.aceitos);
    jsonNatural(&j, "movimentos_melhora_corrente", a.melhorasAtual);
    jsonNatural(&j, "movimentos_piora_aceitos", a.pioresAceitos);
    jsonNatural(&j, "novos_melhores_globais", a.novosMelhores);
    jsonNatural(&j, "niveis_temperatura", a.niveis);
    jsonLogico(&j, "construcao_interrompida_por_prazo", interrompidaConstrucao);
    jsonTexto(&j, "motivo_encerramento", !ok ? (falhaConstrucao ? "falha_construcao" : "falha") :
              orcamento > 0 ? "orcamento_tempo_esgotado" : motivoTermino(&e, &p, e.temperaturaFinal));
    escreverEstatisticas(&j, a.reinicios > 1 ? &eMelhor : &e);
    if (temSolucao) {
        if (comSolucao) escreverSolucao(&j, "solucao", &melhor);
        escreverValidacao(&j, "validacao", &rv);
    }
    if (comConvergencia) {
        jsonObjeto(&j, "convergencia");
        jsonLogico(&j, "truncada", o.truncado);
        jsonTexto(&j, "colunas_niveis", "t_s,nivel,temperatura,makespan_corrente,melhor_makespan,avaliacoes");
        jsonLista(&j, "niveis");
        for (int i = 0; i < o.nNiveis; i++) {
            PontoNivel *q = &o.niveis[i];
            jsonLista(&j, NULL);
            jsonNumero(&j, NULL, q->t); jsonInteiro(&j, NULL, q->nivel); jsonNumero(&j, NULL, q->temperatura);
            jsonNumero(&j, NULL, q->atual); jsonNumero(&j, NULL, q->melhor); jsonNatural(&j, NULL, q->aval);
            jsonFimLista(&j);
        }
        jsonFimLista(&j);
        jsonTexto(&j, "colunas_melhorias", "t_s,avaliacoes,iteracoes,temperatura,makespan,tempo_caminhao,tempo_drones");
        jsonLista(&j, "melhorias");
        for (int i = 0; i < o.nMelhorias; i++) {
            PontoMelhoria *q = &o.melhorias[i];
            jsonLista(&j, NULL);
            jsonNumero(&j, NULL, q->t); jsonNatural(&j, NULL, q->aval); jsonNatural(&j, NULL, q->iter);
            jsonNumero(&j, NULL, q->temperatura); jsonNumero(&j, NULL, q->makespan);
            jsonNumero(&j, NULL, q->caminhao); jsonNumero(&j, NULL, q->drones);
            jsonFimLista(&j);
        }
        jsonFimLista(&j);
        jsonFimObjeto(&j);
    }
    if (comVizinhancas) {
        jsonLista(&j, "vizinhancas");
        for (int b = 0; b < NUM_BALDES; b++) {
            Balde *x = &o.baldes[b];
            jsonObjeto(&j, NULL);
            jsonTexto(&j, "estrutura", NOMES_TIPOS[b]);
            jsonNatural(&j, "tentativas", x->tentativas);
            jsonNatural(&j, "movimentos_validos", x->tentativas);
            jsonNatural(&j, "movimentos_inviaveis", 0);
            jsonNatural(&j, "propostas_que_alteraram_solucao", x->alteraram);
            jsonNatural(&j, "propostas_sem_efeito", x->semEfeito);
            jsonNatural(&j, "aceitos", x->aceitos);
            jsonNatural(&j, "melhoram_corrente", x->melhoraAtual);
            jsonNatural(&j, "novos_melhores_globais", x->novosMelhores);
            jsonNumero(&j, "melhoria_acumulada_corrente", x->ganhoAtual);
            jsonNumero(&j, "melhoria_media_corrente", x->melhoraAtual ? x->ganhoAtual / x->melhoraAtual : NAN);
            jsonNumero(&j, "melhoria_acumulada_global", x->ganhoGlobal);
            jsonNumero(&j, "segundos", x->segundos);
            jsonNumero(&j, "melhoria_global_por_segundo", x->segundos > 0 ? x->ganhoGlobal / x->segundos : NAN);
            jsonFimObjeto(&j);
        }
        jsonFimLista(&j);
    }
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    free(o.niveis); free(o.melhorias); free(reg);
    liberarSolucao(&s); liberarSolucao(&melhor);
    descarregar(&c);
    return ok ? 0 : 6;
}

/* --------------------------------------------------------------------- bb */
/* Gerador proprio (nao usa rand(), preservando a sequencia dos algoritmos). */
static unsigned long long lcg = 88172645463325252ULL;
static unsigned aleatorio(unsigned n) { lcg = lcg * 6364136223846793005ULL + 1442695040888963407ULL; return (unsigned)((lcg >> 33) % n); }

static void copiarSol(const Solucao *a, Solucao *b)
{
    b->numMissoesCaminhao = a->numMissoesCaminhao; b->numMissoesDrone = a->numMissoesDrone;
    memcpy(b->missaoCaminhao, a->missaoCaminhao, (size_t)a->numMissoesCaminhao * sizeof(Missao));
    memcpy(b->missaoDrone, a->missaoDrone, (size_t)a->numMissoesDrone * sizeof(MissaoDrone));
    b->makespan = a->makespan; b->tempoCaminhao = a->tempoCaminhao; b->tempoDrones = a->tempoDrones;
    if (a->prefixosDrone && b->prefixosDrone)
        memcpy(b->prefixosDrone, a->prefixosDrone, ((size_t)a->numMissoesDrone + 1) * sizeof(double));
    b->cronogramaValido = a->cronogramaValido; b->avaliacaoValida = a->avaliacaoValida;
}

static const char *nomeMotivo(MotivoTerminoBB m)
{
    switch (m) {
    case BB_ERRO: return "erro";
    case BB_OTIMO: return "busca_completa";
    case BB_META_ATINGIDA: return "meta_atingida";
    case BB_LIMITE_NOS: return "limite_nos";
    case BB_LIMITE_TEMPO: return "limite_tempo";
    }
    return "desconhecido";
}

/* Escopos de otimalidade, sempre explicitos no JSON:
 *  roteamento_caminhao_conjunto_fixo | quantidades_drones_ordem_fixa |
 *  escalonamento_drones_sem_restricao_de_ordem | pdstspc_completo */
static void escreverOtimalidade(ExpJson *j, const char *escopo, bool comprovada, const char *nota)
{
    jsonObjeto(j, "otimalidade");
    jsonTexto(j, "escopo", escopo);
    jsonLogico(j, "comprovada_neste_escopo", comprovada);
    jsonLogico(j, "implica_otimalidade_pdstspc_completo", !strcmp(escopo, "pdstspc_completo") && comprovada);
    jsonTexto(j, "nota", nota);
    jsonFimObjeto(j);
}

static void escreverBBComum(ExpJson *j, const ResultadoBB *r, double ubIni, double ubFim, double lb,
                            double segundos, double limite)
{
    jsonNumero(j, "ub_inicial", ubIni);
    jsonNumero(j, "melhor_solucao_viavel", ubFim);
    jsonNumero(j, "limite_superior", ubFim);
    jsonNumero(j, "limite_inferior_valido", lb);
    jsonNumero(j, "gap_otimalidade_percent", (isfinite(lb) && ubFim > 0) ? 100.0 * (ubFim - lb) / ubFim : NAN);
    jsonNatural(j, "nos_explorados", r->nos);
    jsonNatural(j, "nos_podados", r->podados);
    jsonNumero(j, "percentual_poda", r->nos ? 100.0 * (double)r->podados / (double)r->nos : NAN);
    jsonNatural(j, "atualizacoes_incumbente", r->atualizacoesIncumbente);
    jsonNumero(j, "tempo_ate_melhor_s", r->segundosAteMelhor);
    jsonNumero(j, "tempo_total_s", segundos);
    jsonNumero(j, "limite_tempo_s", limite);
    jsonLogico(j, "limite_tempo_atingido", r->motivo == BB_LIMITE_TEMPO);
    jsonTexto(j, "motivo_termino", nomeMotivo(r->motivo));
}

static int cmdBB(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    unsigned semente = (unsigned)argInteiro(argc, argv, "--semente", 1);
    double limite = argReal(argc, argv, "--bb-segundos", 10);
    const char *listaNos = argTexto(argc, argv, "--nos", "1000,10000,100000,0");
    int tspMax = (int)argInteiro(argc, argv, "--tsp-total-max", 30);
    int exatoDronesMax = (int)argInteiro(argc, argv, "--exato-drones-max", 8);
    int heldKarpMax = (int)argInteiro(argc, argv, "--held-karp-max", 14);
    const char *origem = argTexto(argc, argv, "--origem", "sa");
    double limiteSA = argReal(argc, argv, "--sa-limite-segundos", 30);

    Solucao s = {0}, t = {0};
    alocarSolucao(&c.inst, &s);
    alocarSolucao(&c.inst, &t);
    srand(semente);
    double t0 = expRelogio();
    InfoConstrucao info;
    int ok = construir(&c, !strcmp(origem, "sa") ? "nn2opt" : origem, &s, 300, &info);
    if (ok && !strcmp(origem, "sa")) {
        ParametrosSA p = parametrosSARapido();
        p.limiteSegundos = limiteSA;
        double temp;
        ok = resolverComCalibracaoSA(&c.inst, &s, &p, &temp) && calcularMakespan(&c.inst, &s);
    }
    double tempoOrigem = expRelogio() - t0;
    ExpJson j;
    jsonIniciar(&j, stdout);
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "bb", &c);
    jsonTexto(&j, "status", ok ? "ok" : "falha");
    jsonInteiro(&j, "semente", semente);
    jsonTexto(&j, "origem_subproblemas", origem);
    jsonNumero(&j, "tempo_origem_s", tempoOrigem);
    if (!ok) { jsonFimObjeto(&j); jsonFinalizar(&j); descarregar(&c); return 6; }
    ResultadoValidacao rv;
    validar(&c, &s, &rv);
    escreverSolucao(&j, "solucao_origem", &s);
    escreverValidacao(&j, "validacao_origem", &rv);

    /* 1) B&B do caminhao sobre o conjunto fixo da solucao de origem. */
    copiarSol(&s, &t);
    ResultadoBB rb = {0};
    double ini = expRelogio(), ubIni = t.tempoCaminhao;
    int okc = otimizarCaminhaoBB(&c.inst, &t, 0, relogioSA() + limite, &rb);
    double seg = expRelogio() - ini;
    jsonObjeto(&j, "bb_caminhao");
    jsonTexto(&j, "subproblema", "TSP do conjunto de clientes atribuido ao caminhao (atribuicao fixa)");
    jsonInteiro(&j, "clientes", s.numMissoesCaminhao);
    jsonLogico(&j, "executado", okc);
    double lbc = rb.motivo == BB_OTIMO ? t.tempoCaminhao : rb.limiteInferior;
    escreverBBComum(&j, &rb, ubIni, t.tempoCaminhao, okc ? lbc : NAN, seg, limite);
    jsonLogico(&j, "prova_otimalidade_roteamento_conjunto_fixo", okc && rb.motivo == BB_OTIMO);
    jsonTexto(&j, "limite_inferior_tipo", rb.motivo == BB_OTIMO ? "otimo_comprovado_do_TSP_do_conjunto_fixo" : "lagrangiano_1arvore_raiz (TSP do conjunto fixo)");
    escreverOtimalidade(&j, "roteamento_caminhao_conjunto_fixo", okc && rb.motivo == BB_OTIMO,
        "otimo do TSP apenas para o conjunto de clientes atribuido ao caminhao; nao prova otimalidade do PDSTSP-C");
    double rotaCaminhaoBB = t.tempoCaminhao;
    Missao *rotaBB = malloc((size_t)(t.numMissoesCaminhao + 1) * sizeof(Missao));
    if (rotaBB) memcpy(rotaBB, t.missaoCaminhao, (size_t)t.numMissoesCaminhao * sizeof(Missao));
    if (s.numMissoesCaminhao <= heldKarpMax) {
        int *cl = malloc((size_t)(s.numMissoesCaminhao + 1) * sizeof(int));
        for (int i = 0; i < s.numMissoesCaminhao && cl; i++) cl[i] = s.missaoCaminhao[i].n;
        double ini2 = expRelogio();
        double hk = cl ? tspHeldKarpVal(&c.val, cl, s.numMissoesCaminhao, NULL) : NAN;
        jsonNumero(&j, "referencia_held_karp", hk);
        jsonNumero(&j, "tempo_held_karp_s", expRelogio() - ini2);
        jsonLogico(&j, "concorda_com_held_karp", rb.motivo == BB_OTIMO ? fabs(hk - t.tempoCaminhao) <= 1e-6 * fmax(1, hk) : (t.tempoCaminhao >= hk - 1e-6 && lbc <= hk + 1e-6));
        free(cl);
    } else {
        jsonNulo(&j, "referencia_held_karp");
        jsonTexto(&j, "motivo_sem_referencia", "clientes no caminhao acima de --held-karp-max");
    }
    jsonFimObjeto(&j);

    /* 2) B&B das quantidades de drones (ordem fixa) com limites de nos. */
    jsonLista(&j, "bb_drones");
    char copia[256];
    snprintf(copia, sizeof copia, "%s", listaNos);
    MissaoDrone *melhorDrones = malloc((size_t)(s.numMissoesDrone + 1) * sizeof(MissaoDrone));
    double melhorTD = s.tempoDrones;
    if (melhorDrones) memcpy(melhorDrones, s.missaoDrone, (size_t)s.numMissoesDrone * sizeof(MissaoDrone));
    double otimoTodas = NAN;
    bool otimoCalculado = false, otimoCompleto = false;
    unsigned long long nosExato = 0;
    double tExato = NAN;
    if (s.numMissoesDrone > 0 && s.numMissoesDrone <= exatoDronesMax) {
        int *cl = malloc((size_t)s.numMissoesDrone * sizeof(int));
        MissaoVal *mv = malloc((size_t)s.numMissoesDrone * sizeof(MissaoVal));
        for (int i = 0; i < s.numMissoesDrone && cl; i++) cl[i] = s.missaoDrone[i].cliente;
        double ini3 = expRelogio();
        if (cl && mv) otimoTodas = dronesExatoVal(&c.val, cl, s.numMissoesDrone, mv, 200000000ULL, &nosExato, &otimoCompleto);
        tExato = expRelogio() - ini3;
        otimoCalculado = true;
        free(cl); free(mv);
    }
    for (char *tok = strtok(copia, ","); tok; tok = strtok(NULL, ",")) {
        unsigned long long maxNos = strtoull(tok, NULL, 10);
        for (int meta = 0; meta < 2; meta++) {
            if (meta == 1 && maxNos != 0) continue;  /* meta do caminhao so com nos ilimitados */
            copiarSol(&s, &t);
            ResultadoBB rd = {0};
            double ini4 = expRelogio();
            double v = escalonarMissoesDroneBBPrazo(&c.inst, t.missaoDrone, t.numMissoesDrone, maxNos,
                                                     meta ? s.tempoCaminhao : -1.0, relogioSA() + limite, &rd);
            double seg4 = expRelogio() - ini4;
            jsonObjeto(&j, NULL);
            jsonTexto(&j, "subproblema", "quantidades de drones com ordem de processamento fixa");
            jsonInteiro(&j, "missoes", s.numMissoesDrone);
            jsonNatural(&j, "max_nos", maxNos);
            jsonTexto(&j, "meta", meta ? "tempo_caminhao" : "nenhuma");
            /* O otimo sob ordem fixa NAO e limite inferior do escalonamento geral:
             * o limite inferior valido reportado e o de carga (drone-tempo / frota). */
            escreverBBComum(&j, &rd, s.tempoDrones, v, rd.limiteInferior, seg4, limite);
            jsonTexto(&j, "limite_inferior_tipo", "carga_drone_tempo_sobre_frota (valido para o escalonamento sem restricao de ordem)");
            jsonNumero(&j, "limite_inferior_carga", rd.limiteInferior);
            jsonNumero(&j, "valor_otimo_ordem_fixa", rd.motivo == BB_OTIMO ? v : NAN);
            jsonLogico(&j, "prova_otimalidade_quantidades_ordem_fixa", rd.motivo == BB_OTIMO);
            jsonLogico(&j, "prova_otimalidade_escalonamento_sem_restricao_de_ordem",
                       rd.motivo == BB_OTIMO && fabs(v - rd.limiteInferior) <= 1e-9);
            escreverOtimalidade(&j, "quantidades_drones_ordem_fixa", rd.motivo == BB_OTIMO,
                "otimo apenas das quantidades de drones para a ORDEM DE PROCESSAMENTO FIXA; nao e metodo exato para o escalonamento geral (so coincide quando atinge o limite de carga)");
            jsonNumero(&j, "otimo_todas_ordens_referencia", otimoCalculado && otimoCompleto ? otimoTodas : NAN);
            jsonNumero(&j, "perda_ordem_fixa_percent", (otimoCalculado && otimoCompleto && isfinite(v) && otimoTodas > 0) ? 100.0 * (v - otimoTodas) / otimoTodas : NAN);
            jsonFimObjeto(&j);
            if (isfinite(v) && v < melhorTD - 1e-9 && melhorDrones) {
                melhorTD = v;
                memcpy(melhorDrones, t.missaoDrone, (size_t)t.numMissoesDrone * sizeof(MissaoDrone));
            }
        }
    }
    jsonFimLista(&j);
    jsonObjeto(&j, "escalonamento_exato_drones_referencia");
    jsonLogico(&j, "calculado", otimoCalculado);
    jsonLogico(&j, "completo", otimoCompleto);
    jsonNumero(&j, "otimo_todas_ordens", otimoCalculado && otimoCompleto ? otimoTodas : NAN);
    escreverOtimalidade(&j, "escalonamento_drones_sem_restricao_de_ordem", otimoCalculado && otimoCompleto,
        "enumeracao independente de todos os escalonamentos semi-ativos do conjunto fixo de missoes; nao prova otimalidade do PDSTSP-C");
    jsonNatural(&j, "nos", nosExato);
    jsonNumero(&j, "segundos", tExato);
    jsonTexto(&j, "metodo", "enumeracao de escalonamentos semi-ativos (todas as ordens e quantidades) com poda; independente do codigo do projeto");
    if (!otimoCalculado) jsonTexto(&j, "motivo_nao_calculado", s.numMissoesDrone == 0 ? "sem missoes de drones" : "missoes acima de --exato-drones-max");
    jsonFimObjeto(&j);

    /* 2b) Efeito da ordem fixa: blocos amostrados de missoes (ordem preservada),
     * B&B do projeto (ordem fixa) versus escalonamento exato em todas as ordens. */
    int amostras = (int)argInteiro(argc, argv, "--amostras-ordem", 10);
    jsonLista(&j, "amostras_ordem_fixa_drones");
    if (s.numMissoesDrone >= 3) {
        lcg = 0x9E3779B97F4A7C15ULL ^ (unsigned long long)semente;
        int tam = s.numMissoesDrone < exatoDronesMax ? s.numMissoesDrone : exatoDronesMax;
        int *idx = malloc((size_t)s.numMissoesDrone * sizeof(int));
        MissaoDrone *bloco = malloc((size_t)tam * sizeof(MissaoDrone));
        int *cl = malloc((size_t)tam * sizeof(int));
        MissaoVal *mv = malloc((size_t)tam * sizeof(MissaoVal));
        for (int a = 0; a < amostras && idx && bloco && cl && mv; a++) {
            for (int i = 0; i < s.numMissoesDrone; i++) idx[i] = i;
            for (int i = 0; i < tam; i++) {  /* amostra sem reposicao, depois ordena */
                int r = i + (int)aleatorio((unsigned)(s.numMissoesDrone - i));
                int x = idx[i]; idx[i] = idx[r]; idx[r] = x;
            }
            for (int i = 1; i < tam; i++) { int v = idx[i], k = i; while (k > 0 && idx[k - 1] > v) { idx[k] = idx[k - 1]; k--; } idx[k] = v; }
            for (int i = 0; i < tam; i++) { bloco[i] = (MissaoDrone){s.missaoDrone[idx[i]].cliente, 0, 0, 0}; cl[i] = bloco[i].cliente; }
            ResultadoBB rd = {0};
            double ini6 = expRelogio();
            double vbb = escalonarMissoesDroneBBPrazo(&c.inst, bloco, tam, 0, -1.0, relogioSA() + limite, &rd);
            double tbb = expRelogio() - ini6;
            unsigned long long nosEx = 0;
            bool completo = false;
            ini6 = expRelogio();
            double vex = dronesExatoVal(&c.val, cl, tam, mv, 200000000ULL, &nosEx, &completo);
            double tex = expRelogio() - ini6;
            jsonObjeto(&j, NULL);
            jsonInteiro(&j, "missoes", tam);
            jsonNumero(&j, "bb_ordem_fixa", vbb);
            jsonTexto(&j, "bb_motivo", nomeMotivo(rd.motivo));
            jsonNatural(&j, "bb_nos", rd.nos);
            jsonNumero(&j, "bb_segundos", tbb);
            jsonNumero(&j, "exato_todas_ordens", completo ? vex : NAN);
            jsonTexto(&j, "escopo_bb", "quantidades_drones_ordem_fixa");
            jsonTexto(&j, "escopo_exato", "escalonamento_drones_sem_restricao_de_ordem");
            jsonLogico(&j, "exato_completo", completo);
            jsonNatural(&j, "exato_nos", nosEx);
            jsonNumero(&j, "exato_segundos", tex);
            jsonNumero(&j, "lb_carga", rd.limiteInferior);
            jsonNumero(&j, "perda_ordem_fixa_percent", completo && vex > 0 && isfinite(vbb) ? 100.0 * (vbb - vex) / vex : NAN);
            jsonLogico(&j, "inconsistente_bb_abaixo_do_exato", completo && isfinite(vbb) && vbb < vex - 1e-6);
            jsonFimObjeto(&j);
        }
        free(idx); free(bloco); free(cl); free(mv);
    }
    jsonFimLista(&j);

    /* 3) Refino integrado: rota do B&B do caminhao + melhor cronograma dos drones. */
    copiarSol(&s, &t);
    if (rotaBB) memcpy(t.missaoCaminhao, rotaBB, (size_t)t.numMissoesCaminhao * sizeof(Missao));
    if (melhorDrones) memcpy(t.missaoDrone, melhorDrones, (size_t)t.numMissoesDrone * sizeof(MissaoDrone));
    t.cronogramaValido = t.avaliacaoValida = false;
    int okr = escalonarMissoesDrone(&c.inst, &t) && calcularMakespan(&c.inst, &t);
    jsonObjeto(&j, "refino_integrado_atribuicao_fixa");
    jsonTexto(&j, "descricao", "rota do B&B do caminhao + melhor cronograma do B&B dos drones; atribuicao clientes->recursos fixa; nao e prova de otimalidade do PDSTSP-C");
    escreverOtimalidade(&j, "pdstspc_completo", false, "atribuicao fixa: nenhuma prova para o problema completo");
    jsonNumero(&j, "makespan_origem", s.makespan);
    jsonNumero(&j, "makespan_refinado", okr ? t.makespan : NAN);
    jsonNumero(&j, "tempo_caminhao_bb", rotaCaminhaoBB);
    jsonNumero(&j, "tempo_drones_bb", melhorTD);
    if (okr) { validar(&c, &t, &rv); escreverValidacao(&j, "validacao", &rv); }
    jsonFimObjeto(&j);
    free(rotaBB); free(melhorDrones);

    /* 4) TSP com todos os clientes no caminhao (ub do PDSTSP-C sem drones). */
    jsonObjeto(&j, "bb_tsp_todos_clientes");
    if (c.inst.n - 1 <= tspMax) {
        InfoConstrucao i2;
        construir(&c, "nn2opt", &t, 0, &i2);
        ResultadoBB rt = {0};
        double ub0 = t.tempoCaminhao, ini5 = expRelogio();
        int okt = otimizarCaminhaoBB(&c.inst, &t, 0, relogioSA() + limite, &rt);
        double seg5 = expRelogio() - ini5;
        jsonLogico(&j, "executado", okt);
        jsonInteiro(&j, "clientes", c.inst.n - 1);
        double lbt = rt.motivo == BB_OTIMO ? t.tempoCaminhao : rt.limiteInferior;
        escreverBBComum(&j, &rt, ub0, t.tempoCaminhao, lbt, seg5, limite);
        jsonLogico(&j, "prova_otimalidade_tsp", rt.motivo == BB_OTIMO);
        escreverOtimalidade(&j, "roteamento_caminhao_conjunto_fixo", rt.motivo == BB_OTIMO,
            "TSP com todos os clientes no caminhao: limite superior do PDSTSP-C (solucao sem drones), nao limite inferior");
    } else {
        jsonLogico(&j, "executado", false);
        jsonTexto(&j, "motivo", "numero de clientes acima de --tsp-total-max");
    }
    jsonFimObjeto(&j);

    LimiteInferiorVal lb;
    limiteInferiorVal(&c.val, &lb);
    jsonObjeto(&j, "limite_inferior_proprio_pdstspc");
    jsonNumero(&j, "lb", lb.lb);
    jsonNumero(&j, "gap_otimalidade_origem_percent", lb.lb > 0 ? 100.0 * (s.makespan - lb.lb) / s.makespan : NAN);
    jsonFimObjeto(&j);
    jsonNumero(&j, "tempo_total_s", expRelogio() - t0);
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    liberarSolucao(&s); liberarSolucao(&t);
    descarregar(&c);
    return 0;
}

/* ------------------------------------------------------------------ exato */
static int cmdExato(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    unsigned long long maxNos = (unsigned long long)argInteiro(argc, argv, "--max-nos", 50000000);
    const char *listaSementes = argTexto(argc, argv, "--sementes", "1,2,3");
    ResultadoExatoVal ex;
    int ok = pdstspcExatoVal(&c.val, maxNos, &ex);
    ExpJson j;
    jsonIniciar(&j, stdout);
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "exato", &c);
    jsonTexto(&j, "status", ok ? "ok" : "falha");
    jsonTexto(&j, "metodo", "enumeracao de todas as particoes caminhao/drones; Held-Karp para a rota; escalonamento semi-ativo exato para os drones");
    if (!ok) { jsonFimObjeto(&j); jsonFinalizar(&j); descarregar(&c); return 6; }
    jsonNumero(&j, "otimo", ex.otimo);
    jsonLogico(&j, "prova_otimalidade", ex.completo);
    escreverOtimalidade(&j, "pdstspc_completo", ex.completo,
        "enumeracao de todas as particoes caminhao/drones com Held-Karp e escalonamento exato sem restricao de ordem");
    jsonNatural(&j, "particoes", ex.particoes);
    jsonNatural(&j, "nos_drones", ex.nosDrones);
    jsonNumero(&j, "segundos", ex.segundos);
    ResultadoValidacao rv;
    validarSolucaoVal(&c.val, ex.rota, ex.nRota, ex.missoes, ex.nMissoes, ex.otimo, NAN, NAN, &rv);
    escreverValidacao(&j, "validacao_otimo", &rv);
    jsonObjeto(&j, "solucao_otima");
    jsonLista(&j, "rota");
    for (int i = 0; i < ex.nRota; i++) jsonInteiro(&j, NULL, ex.rota[i]);
    jsonFimLista(&j);
    jsonLista(&j, "missoes");
    for (int i = 0; i < ex.nMissoes; i++) {
        jsonLista(&j, NULL);
        jsonInteiro(&j, NULL, ex.missoes[i].cliente); jsonInteiro(&j, NULL, ex.missoes[i].k);
        jsonNumero(&j, NULL, ex.missoes[i].inicio); jsonNumero(&j, NULL, ex.missoes[i].fim);
        jsonFimLista(&j);
    }
    jsonFimLista(&j);
    jsonFimObjeto(&j);
    LimiteInferiorVal lb;
    limiteInferiorVal(&c.val, &lb);
    jsonNumero(&j, "limite_inferior_proprio", lb.lb);
    jsonLogico(&j, "limite_inferior_valido", lb.lb <= ex.otimo + 1e-6);
    /* B&B das quantidades (ordem fixa) sobre o conjunto otimo dos drones. */
    if (ex.nMissoes > 0) {
        MissaoDrone *md = malloc((size_t)ex.nMissoes * sizeof *md);
        for (int i = 0; i < ex.nMissoes && md; i++) md[i] = (MissaoDrone){ex.missoes[i].cliente, 0, 0, 0};
        double exatoDrones = 0;
        for (int i = 0; i < ex.nMissoes; i++) exatoDrones = fmax(exatoDrones, ex.missoes[i].fim);
        ResultadoBB rd;
        double v = md ? escalonarMissoesDroneBBPrazo(&c.inst, md, ex.nMissoes, 0, -1, 0, &rd) : NAN;
        jsonObjeto(&j, "bb_drones_ordem_indice_no_conjunto_otimo");
        jsonTexto(&j, "escopo_bb", "quantidades_drones_ordem_fixa");
        jsonTexto(&j, "escopo_exato", "escalonamento_drones_sem_restricao_de_ordem");
        jsonNumero(&j, "valor_bb_ordem_fixa", v);
        jsonNumero(&j, "valor_exato_todas_ordens", exatoDrones);
        jsonLogico(&j, "bb_nao_inferior_ao_exato", isfinite(v) && v >= exatoDrones - 1e-6);
        jsonFimObjeto(&j);
        free(md);
    }
    /* Metodos do projeto comparados ao otimo. */
    jsonLista(&j, "metodos");
    char copia[256];
    snprintf(copia, sizeof copia, "%s", listaSementes);
    const char *construtivos[] = {"nn2opt", "guloso", "regret2"};
    Solucao s = {0};
    alocarSolucao(&c.inst, &s);
    for (char *tok = strtok(copia, ","); tok; tok = strtok(NULL, ",")) {
        unsigned sem = (unsigned)strtoul(tok, NULL, 10);
        for (int metodo = 0; metodo < 4; metodo++) {
            srand(sem);
            InfoConstrucao info;
            int okm = construir(&c, metodo < 3 ? construtivos[metodo] : "nn2opt", &s, 60, &info);
            if (okm && metodo == 3) {
                ParametrosSA p = parametrosSARapido();
                double temp;
                okm = resolverComCalibracaoSA(&c.inst, &s, &p, &temp) && calcularMakespan(&c.inst, &s);
            }
            ResultadoValidacao r2;
            if (okm) validar(&c, &s, &r2);
            jsonObjeto(&j, NULL);
            jsonTexto(&j, "metodo", metodo < 3 ? construtivos[metodo] : "sa_padrao");
            jsonInteiro(&j, "semente", sem);
            jsonLogico(&j, "ok", okm);
            jsonNumero(&j, "makespan", okm ? s.makespan : NAN);
            jsonLogico(&j, "viavel", okm && r2.viavel);
            jsonLogico(&j, "atingiu_otimo", okm && fabs(s.makespan - ex.otimo) <= 1e-6);
            jsonLogico(&j, "abaixo_do_otimo_inconsistente", okm && s.makespan < ex.otimo - 1e-6 && ex.completo);
            jsonNumero(&j, "desvio_percent_otimo", okm && ex.otimo > 0 ? 100.0 * (s.makespan - ex.otimo) / ex.otimo : NAN);
            jsonFimObjeto(&j);
        }
    }
    liberarSolucao(&s);
    jsonFimLista(&j);
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    descarregar(&c);
    return 0;
}

/* ----------------------------------------------------------------- testes */

static int nTestes, nAprovados;
static ExpJson *saidaTestes;
static void registrarTeste(const char *nome, bool aprovado, const char *detalhe)
{
    nTestes++;
    nAprovados += aprovado;
    jsonObjeto(saidaTestes, NULL);
    jsonTexto(saidaTestes, "teste", nome);
    jsonLogico(saidaTestes, "aprovado", aprovado);
    jsonTexto(saidaTestes, "detalhe", detalhe);
    jsonFimObjeto(saidaTestes);
}

static int proximaPermutacao(int *a, int n)
{
    int i = n - 2;
    while (i >= 0 && a[i] >= a[i + 1]) i--;
    if (i < 0) return 0;
    int k = n - 1;
    while (a[k] <= a[i]) k--;
    int t = a[i]; a[i] = a[k]; a[k] = t;
    for (int x = i + 1, y = n - 1; x < y; x++, y--) { t = a[x]; a[x] = a[y]; a[y] = t; }
    return 1;
}

/* Forca bruta indexada no tempo (independente do DFS) para poucos jobs. */
static double forcaBrutaDrones(const InstanciaVal *in, const int *cl, int q)
{
    int H = 0;  /* com duracoes inteiras ha otimo com inicios inteiros <= soma das duracoes */
    for (int i = 0; i < q; i++) {
        double mx = 0;
        for (int k = 1; k <= in->m; k++) if (isfinite(tauVal(in, cl[i], k))) mx = fmax(mx, tauVal(in, cl[i], k));
        H += (int)mx;
    }
    double melhor = INFINITY;
    int ks[8], ss[8];
    int combos = 1;
    for (int i = 0; i < q; i++) combos *= in->m;
    for (int cmb = 0; cmb < combos; cmb++) {
        int x = cmb;
        bool ok = true;
        for (int i = 0; i < q; i++) { ks[i] = 1 + x % in->m; x /= in->m; if (!isfinite(tauVal(in, cl[i], ks[i]))) ok = false; }
        if (!ok) continue;
        int starts = 1;
        for (int i = 0; i < q; i++) starts *= (H + 1);
        for (int st = 0; st < starts; st++) {
            int y = st;
            double mx = 0;
            for (int i = 0; i < q; i++) { ss[i] = y % (H + 1); y /= (H + 1); mx = fmax(mx, ss[i] + tauVal(in, cl[i], ks[i])); }
            if (mx >= melhor) continue;
            bool cabe = true;
            for (int tt = 0; tt <= 2 * H + 1 && cabe; tt++) {
                int uso = 0;
                for (int i = 0; i < q; i++) if (ss[i] <= tt && tt < ss[i] + tauVal(in, cl[i], ks[i])) uso += ks[i];
                if (uso > in->m) cabe = false;
            }
            if (cabe) melhor = mx;
        }
    }
    return melhor;
}

static void instanciaSintetica(InstanciaVal *v, int n, int m, int maxTau)
{
    memset(v, 0, sizeof *v);
    v->n = n; v->m = m; v->velocidade = 30;
    v->x = calloc(n, sizeof(double)); v->y = calloc(n, sizeof(double)); v->peso = calloc(n, sizeof(double));
    v->tau = malloc((size_t)n * (m + 1) * sizeof(double));
    v->dist = malloc((size_t)n * n * sizeof(double));
    for (int i = 0; i < n; i++) { v->x[i] = aleatorio(20); v->y[i] = aleatorio(20); }
    for (int i = 0; i < n * (m + 1); i++) v->tau[i] = -1;
    for (int i = 1; i < n; i++) {
        int t = 1 + aleatorio(maxTau);
        int kmin = 1 + aleatorio(m);
        if (aleatorio(5) == 0) continue;  /* inelegivel */
        for (int k = kmin; k <= m; k++) { v->tau[i * (m + 1) + k] = t; if (t > 1 && aleatorio(2)) t--; }
    }
    for (int i = 0; i < n; i++)
        for (int k = 0; k < n; k++)
            v->dist[i * n + k] = (fabs(v->x[i] - v->x[k]) + fabs(v->y[i] - v->y[k])) * 2;
}

static int cmdTestes(int argc, char **argv)
{
    Contexto c;
    if (!carregar(&c, argc, argv)) { fprintf(stderr, "Falha ao carregar instancia.\n"); return 3; }
    ExpJson j;
    jsonIniciar(&j, stdout);
    saidaTestes = &j;
    jsonObjeto(&j, NULL);
    escreverCabecalho(&j, "testes", &c);
    jsonLista(&j, "testes");
    char d[256];
    /* Solucao valida de referencia: nn2opt + algumas missoes escalonadas. */
    Solucao s = {0};
    alocarSolucao(&c.inst, &s);
    srand(7);
    InfoConstrucao info;
    construir(&c, "regret2", &s, 60, &info);
    ResultadoValidacao r;
    validar(&c, &s, &r);
    snprintf(d, sizeof d, "makespan=%.3f, drones=%d", s.makespan, s.numMissoesDrone);
    registrarTeste("solucao_valida_regret2_aprovada", r.viavel, d);
    snprintf(d, sizeof d, "validador=%.9f, calcularMakespan=%.9f", r.makespan, s.makespan);
    registrarTeste("validador_concorda_com_calcularMakespan", fabs(r.makespan - s.makespan) <= 1e-6, d);
    int nr = s.numMissoesCaminhao, nm = s.numMissoesDrone;
    int *rota = malloc((size_t)(c.inst.n + 2) * sizeof(int));
    MissaoVal *ms = malloc((size_t)(c.inst.n + 2) * sizeof(MissaoVal));
    #define RESET() do { for (int i = 0; i < nr; i++) rota[i] = s.missaoCaminhao[i].n; \
        for (int i = 0; i < nm; i++) ms[i] = (MissaoVal){s.missaoDrone[i].cliente, s.missaoDrone[i].qtdDrones, s.missaoDrone[i].tempoInicio, s.missaoDrone[i].tempoFim}; } while (0)
    RESET();
    validarSolucaoVal(&c.val, rota, nr, ms, nm, s.makespan, s.tempoCaminhao, s.tempoDrones, &r);
    registrarTeste("copia_valida_aprovada", r.viavel, NULL);
    if (nr >= 2) {
        RESET(); rota[1] = rota[0];
        validarSolucaoVal(&c.val, rota, nr, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("cliente_duplicado_detectado", !r.viavel && !r.semDuplicados && !r.coberturaCompleta, NULL);
        RESET();
        validarSolucaoVal(&c.val, rota, nr - 1, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("cliente_ausente_detectado", !r.viavel && !r.coberturaCompleta, NULL);
        RESET(); rota[0] = 0;
        validarSolucaoVal(&c.val, rota, nr, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("deposito_no_meio_da_rota_detectado", !r.viavel && !r.depositoNasExtremidades, NULL);
        RESET(); rota[0] = c.val.n + 5;
        validarSolucaoVal(&c.val, rota, nr, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("id_invalido_detectado", !r.viavel && !r.idsValidos, NULL);
        RESET();
        validarSolucaoVal(&c.val, rota, nr, ms, nm, s.makespan, s.tempoCaminhao + 1, s.tempoDrones, &r);
        registrarTeste("tempo_caminhao_incorreto_detectado", !r.viavel && !r.tempoCaminhaoCorreto, NULL);
    }
    RESET();
    validarSolucaoVal(&c.val, rota, nr, ms, nm, s.makespan + 0.5, NAN, NAN, &r);
    registrarTeste("makespan_incorreto_detectado", !r.viavel && !r.makespanCorreto, NULL);
    /* Cliente inelegivel em missao. */
    int inel = 0, kInsuf = 0, clienteK = 0;
    for (int i = 1; i < c.val.n; i++) {
        if (!minDronesVal(&c.val, i)) inel = i;
        if (minDronesVal(&c.val, i) > 1) { clienteK = i; kInsuf = minDronesVal(&c.val, i) - 1; }
    }
    if (inel) {
        int nr2 = 0;
        for (int i = 0; i < nr; i++) if (s.missaoCaminhao[i].n != inel) rota[nr2++] = s.missaoCaminhao[i].n;
        RESET();
        int nr3 = 0;
        for (int i = 0; i < nr; i++) if (s.missaoCaminhao[i].n != inel) rota[nr3++] = s.missaoCaminhao[i].n;
        ms[nm] = (MissaoVal){inel, 1, 0, 10};
        validarSolucaoVal(&c.val, rota, nr3, ms, nm + 1, NAN, NAN, NAN, &r);
        registrarTeste("cliente_inelegivel_em_drone_detectado", !r.viavel && !r.elegibilidade, NULL);
    } else registrarTeste("cliente_inelegivel_em_drone_detectado", true, "instancia sem inelegiveis: nao aplicavel");
    if (clienteK) {
        RESET();
        int nr3 = 0;
        for (int i = 0; i < nr; i++) if (s.missaoCaminhao[i].n != clienteK) rota[nr3++] = s.missaoCaminhao[i].n;
        int nm3 = 0;
        for (int i = 0; i < nm; i++) if (ms[i].cliente != clienteK) ms[nm3++] = ms[i];
        ms[nm3++] = (MissaoVal){clienteK, kInsuf, 0, 10};
        validarSolucaoVal(&c.val, rota, nr3, ms, nm3, NAN, NAN, NAN, &r);
        registrarTeste("quantidade_insuficiente_detectada", !r.viavel && !r.quantidadeSuficiente, NULL);
    } else registrarTeste("quantidade_insuficiente_detectada", true, "instancia sem clientes com k_min>1: nao aplicavel");
    if (nm >= 1) {
        RESET(); ms[0].fim += 1.0;
        validarSolucaoVal(&c.val, rota, nr, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("duracao_inconsistente_detectada", !r.viavel && !r.duracoesConsistentes, NULL);
        RESET(); double dur = ms[0].fim - ms[0].inicio; ms[0].inicio = -5; ms[0].fim = -5 + dur;
        validarSolucaoVal(&c.val, rota, nr, ms, nm, NAN, NAN, NAN, &r);
        registrarTeste("inicio_negativo_detectado", !r.viavel && !r.iniciosValidos, NULL);
    }
    /* Excesso de frota: todas as missoes no instante zero com k=m. */
    {
        RESET();
        int nm2 = 0;
        for (int i = 0; i < nm && nm2 < 2; i++) {
            double t = tauVal(&c.val, ms[i].cliente, c.val.m);
            if (isfinite(t)) ms[nm2++] = (MissaoVal){ms[i].cliente, c.val.m, 0, t};
        }
        if (nm2 == 2) {
            int nr2 = 0;
            for (int i = 0; i < c.val.n - 1; i++) {
                int cli = i + 1;
                if (cli != ms[0].cliente && cli != ms[1].cliente) rota[nr2++] = cli;
            }
            validarSolucaoVal(&c.val, rota, nr2, ms, 2, NAN, NAN, NAN, &r);
            registrarTeste("excesso_de_frota_detectado", !r.viavel && !r.capacidadeFrota, NULL);
            /* Mesmas missoes em sequencia: [0,t1) e [t1, t1+t2) sao compativeis. */
            ms[1].inicio = ms[0].fim; ms[1].fim = ms[1].inicio + tauVal(&c.val, ms[1].cliente, c.val.m);
            validarSolucaoVal(&c.val, rota, nr2, ms, 2, NAN, NAN, NAN, &r);
            registrarTeste("missoes_encadeadas_no_mesmo_instante_aceitas", r.viavel, NULL);
        } else registrarTeste("excesso_de_frota_detectado", true, "nao aplicavel");
    }
    free(rota); free(ms);
    liberarSolucao(&s);
    /* Held-Karp versus permutacoes; DFS dos drones versus forca bruta. */
    int falhasHK = 0, falhasDX = 0, casosDX = 0, falhasLB = 0;
    for (int caso = 0; caso < 40; caso++) {
        InstanciaVal v;
        instanciaSintetica(&v, 7, 3, 6);
        int cl[6] = {1, 2, 3, 4, 5, 6}, perm[6] = {0, 1, 2, 3, 4, 5};
        double hk = tspHeldKarpVal(&v, cl, 6, NULL), bf = INFINITY;
        do {  /* todas as permutacoes em ordem lexicografica */
            double custo = v.dist[cl[perm[0]]];
            for (int a = 0; a + 1 < 6; a++) custo += v.dist[cl[perm[a]] * v.n + cl[perm[a + 1]]];
            custo += v.dist[cl[perm[5]] * v.n];
            bf = fmin(bf, custo);
        } while (proximaPermutacao(perm, 6));
        if (fabs(hk - bf) > 1e-9) falhasHK++;
        if (tspUmaArvoreVal(&v, cl, 6, 60) > bf + 1e-6) falhasLB++;
        int dc[3], q = 0;
        for (int i = 1; i < v.n && q < 3; i++) if (minDronesVal(&v, i)) dc[q++] = i;
        if (q >= 2) {
            casosDX++;
            MissaoVal mv[8];
            bool completo;
            double dx = dronesExatoVal(&v, dc, q, mv, 0, NULL, &completo);
            double bfd = forcaBrutaDrones(&v, dc, q);
            if (!completo || fabs(dx - bfd) > 1e-9) falhasDX++;
        }
        liberarInstanciaVal(&v);
    }
    snprintf(d, sizeof d, "40 casos, %d divergencias", falhasHK);
    registrarTeste("held_karp_igual_forca_bruta", falhasHK == 0, d);
    snprintf(d, sizeof d, "40 casos, %d violacoes", falhasLB);
    registrarTeste("um_arvore_nao_excede_otimo_tsp", falhasLB == 0, d);
    snprintf(d, sizeof d, "%d casos, %d divergencias", casosDX, falhasDX);
    registrarTeste("escalonamento_exato_drones_igual_forca_bruta", falhasDX == 0 && casosDX > 0, d);
    /* Exato PDSTSP-C completo versus forca bruta de particoes (instancias 5 clientes). */
    int falhasEx = 0, falhasLBex = 0;
    for (int caso = 0; caso < 15; caso++) {
        InstanciaVal v;
        instanciaSintetica(&v, 5, 2, 4);
        ResultadoExatoVal ex;
        pdstspcExatoVal(&v, 0, &ex);
        double bf = INFINITY;
        for (int mask = 0; mask < 16; mask++) {
            int tc[4], dcl[4], nt = 0, nd = 0;
            bool ok = true;
            for (int i = 0; i < 4; i++) {
                if (mask >> i & 1) { if (!minDronesVal(&v, i + 1)) ok = false; dcl[nd++] = i + 1; }
                else tc[nt++] = i + 1;
            }
            if (!ok) continue;
            double a = tspHeldKarpVal(&v, tc, nt, NULL);
            double b = nd ? forcaBrutaDrones(&v, dcl, nd) : 0;
            bf = fmin(bf, fmax(a, b));
        }
        if (fabs(bf - ex.otimo) > 1e-9) falhasEx++;
        ResultadoValidacao rv;
        validarSolucaoVal(&v, ex.rota, ex.nRota, ex.missoes, ex.nMissoes, ex.otimo, NAN, NAN, &rv);
        if (!rv.viavel) falhasEx++;
        LimiteInferiorVal lb;
        limiteInferiorVal(&v, &lb);
        if (lb.lb > ex.otimo + 1e-9) falhasLBex++;
        liberarInstanciaVal(&v);
    }
    snprintf(d, sizeof d, "15 casos (4 clientes), %d divergencias", falhasEx);
    registrarTeste("exato_pdstspc_igual_forca_bruta_e_viavel", falhasEx == 0, d);
    snprintf(d, sizeof d, "15 casos, %d violacoes", falhasLBex);
    registrarTeste("limite_inferior_proprio_nao_excede_otimo", falhasLBex == 0, d);
    jsonFimLista(&j);
    jsonInteiro(&j, "total", nTestes);
    jsonInteiro(&j, "aprovados", nAprovados);
    jsonFimObjeto(&j);
    jsonFinalizar(&j);
    descarregar(&c);
    return nTestes == nAprovados ? 0 : 1;
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "Uso: %s caracterizar|construir|sa|bb|exato|testes [opcoes]\n", argv[0]);
        return 2;
    }
    const char *sub = argv[1];
    if (!strcmp(sub, "caracterizar")) return cmdCaracterizar(argc, argv);
    if (!strcmp(sub, "construir")) return cmdConstruir(argc, argv);
    if (!strcmp(sub, "sa")) return cmdSA(argc, argv);
    if (!strcmp(sub, "bb")) return cmdBB(argc, argv);
    if (!strcmp(sub, "exato")) return cmdExato(argc, argv);
    if (!strcmp(sub, "testes")) return cmdTestes(argc, argv);
    if (!strcmp(sub, "padroes")) {
        ParametrosSA p = parametrosSARapido();
        ExpJson j;
        jsonIniciar(&j, stdout);
        jsonObjeto(&j, NULL);
        jsonTexto(&j, "subcomando", "padroes");
        jsonTexto(&j, "versao_motor", VERSAO_MOTOR);
        escreverParametros(&j, &p);
        jsonLista(&j, "movimentos");
        for (int i = 0; i < NUM_BALDES; i++) jsonTexto(&j, NULL, NOMES_TIPOS[i]);
        jsonFimLista(&j);
        jsonInteiro(&j, "rand_max", RAND_MAX);
        jsonFimObjeto(&j);
        jsonFinalizar(&j);
        return 0;
    }
    if (!strcmp(sub, "versao")) { printf("{\"versao_motor\":\"%s\"}\n", VERSAO_MOTOR); return 0; }
    fprintf(stderr, "Subcomando desconhecido: %s\n", sub);
    return 2;
}
