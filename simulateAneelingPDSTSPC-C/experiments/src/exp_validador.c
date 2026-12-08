/* Validacao independente, metodos exatos de referencia e limite inferior.
 * Leitor e avaliacao proprios: nao usa lerInstancias.c, cv.c nem SA.c. */
#include "exp_validador.h"
#include "exp_util.h"
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TOL_ABS 1e-6

static void erro(ResultadoValidacao *r, const char *msg, int a, double b)
{
    if (r->nErros < VAL_MAX_ERROS)
        snprintf(r->erros[r->nErros], sizeof r->erros[0], "%s (id=%d, valor=%.9g)", msg, a, b);
    r->nErros++;
}

/* ----------------------------------------------------------- leitura */
static int lerChave(const char *linha, const char *chave, double *v)
{
    size_t n = strlen(chave);
    if (strncmp(linha, chave, n) != 0) return 0;
    const char *p = linha + n;
    while (*p == ' ' || *p == '\t' || *p == ',') p++;
    char *fim = NULL;
    double x = strtod(p, &fim);
    if (fim == p) return 0;
    *v = x;
    return 1;
}

int lerInstanciaVal(const char *arquivo, const char *arquivoTau, InstanciaVal *in)
{
    memset(in, 0, sizeof *in);
    FILE *f = fopen(arquivo, "r");
    if (!f) return 0;
    char linha[1024];
    double v;
    int ok = 1, capacidade = 64;
    bool cabecalho = false, temM = false, temV = false;
    in->x = malloc(capacidade * sizeof(double));
    in->y = malloc(capacidade * sizeof(double));
    in->peso = malloc(capacidade * sizeof(double));
    if (!in->x || !in->y || !in->peso) { fclose(f); return 0; }
    while (fgets(linha, sizeof linha, f)) {
        char *p = linha;
        if ((unsigned char)p[0] == 0xEF && (unsigned char)p[1] == 0xBB && (unsigned char)p[2] == 0xBF) p += 3;
        while (*p == ' ' || *p == '\t') p++;
        if (*p == '\0' || *p == '\n' || *p == '\r') continue;
        if (!cabecalho) {
            if (lerChave(p, "NUM_DRONES", &v)) { in->m = (int)v; temM = true; }
            else if (lerChave(p, "TRUCK_SPEED", &v)) { in->velocidade = v; temV = true; }
            else if (lerChave(p, "BATTERY_WEIGHT", &v)) in->pesoBateria = v;
            else if (lerChave(p, "BATTERY_CAPACITY", &v)) in->capacidadeBateria = v;
            else if (lerChave(p, "MAX_DISCHARGE_CURRENT", &v)) in->correnteMaxima = v;
            else if (lerChave(p, "VOLTAGE", &v)) in->tensao = v;
            else if (!strncmp(p, "node", 4)) cabecalho = true;
            continue;
        }
        int id;
        double x, y, w;
        if (sscanf(p, "%d %lf %lf %lf", &id, &x, &y, &w) != 4 || id != in->n) { ok = 0; break; }
        if (in->n == capacidade) {
            capacidade *= 2;
            double *a = realloc(in->x, capacidade * sizeof(double));
            double *b = a ? realloc(in->y, capacidade * sizeof(double)) : NULL;
            double *c = b ? realloc(in->peso, capacidade * sizeof(double)) : NULL;
            if (a) in->x = a;
            if (b) in->y = b;
            if (c) in->peso = c;
            if (!a || !b || !c) { ok = 0; break; }
        }
        in->x[in->n] = x; in->y[in->n] = y; in->peso[in->n] = w;
        in->n++;
    }
    fclose(f);
    if (!ok || !temM || !temV || in->n < 1 || in->m < 0 || !(in->velocidade > 0)) {
        liberarInstanciaVal(in);
        return 0;
    }
    in->tau = malloc((size_t)in->n * (in->m + 1) * sizeof(double));
    in->dist = malloc((size_t)in->n * in->n * sizeof(double));
    if (!in->tau || !in->dist) { liberarInstanciaVal(in); return 0; }
    for (int i = 0; i < in->n * (in->m + 1); i++) in->tau[i] = -1.0;
    for (int i = 0; i < in->n; i++)
        for (int j = 0; j < in->n; j++)
            in->dist[i * in->n + j] = (fabs(in->x[i] - in->x[j]) + fabs(in->y[i] - in->y[j])) /
                                      in->velocidade * 60.0;
    f = fopen(arquivoTau, "r");
    if (!f) { liberarInstanciaVal(in); return 0; }
    if (!fgets(linha, sizeof linha, f)) { fclose(f); liberarInstanciaVal(in); return 0; }
    for (int i = 1; i < in->n && ok; i++) {
        int id;
        if (fscanf(f, "%d", &id) != 1 || id != i) { ok = 0; break; }
        for (int k = 1; k <= in->m; k++) {
            double t;
            if (fscanf(f, "%lf", &t) != 1) { ok = 0; break; }
            in->tau[i * (in->m + 1) + k] = t;
        }
    }
    fclose(f);
    if (!ok) { liberarInstanciaVal(in); return 0; }
    return 1;
}

void liberarInstanciaVal(InstanciaVal *in)
{
    free(in->x); free(in->y); free(in->peso); free(in->tau); free(in->dist);
    memset(in, 0, sizeof *in);
}

double tauVal(const InstanciaVal *in, int cliente, int k)
{
    if (cliente <= 0 || cliente >= in->n || k < 1 || k > in->m) return INFINITY;
    double t = in->tau[cliente * (in->m + 1) + k];
    return (t >= 0.0 && isfinite(t)) ? t : INFINITY;
}

int minDronesVal(const InstanciaVal *in, int cliente)
{
    for (int k = 1; k <= in->m; k++)
        if (isfinite(tauVal(in, cliente, k))) return k;
    return 0;
}

static double D(const InstanciaVal *in, int a, int b) { return in->dist[a * in->n + b]; }

static bool proximo(double a, double b)
{
    return fabs(a - b) <= TOL_ABS * fmax(1.0, fmax(fabs(a), fabs(b)));
}

/* --------------------------------------------------------- validacao */
typedef struct Evento { double t; int delta; } Evento;

static int compararEventos(const void *a, const void *b)
{
    const Evento *x = a, *y = b;
    if (x->t < y->t) return -1;
    if (x->t > y->t) return 1;
    return x->delta - y->delta;  /* retornos (negativos) antes das partidas */
}

void validarSolucaoVal(const InstanciaVal *in, const int *rota, int nRota,
                       const MissaoVal *missoes, int nMissoes,
                       double makespanInformado, double caminhaoInformado,
                       double dronesInformado, ResultadoValidacao *r)
{
    memset(r, 0, sizeof *r);
    r->coberturaCompleta = r->semDuplicados = r->idsValidos = r->depositoNasExtremidades = true;
    r->elegibilidade = r->quantidadeSuficiente = r->restricoesFisicasTau = true;
    r->duracoesConsistentes = r->iniciosValidos = r->capacidadeFrota = true;
    r->tempoCaminhaoCorreto = r->tempoDronesCorreto = r->makespanCorreto = true;
    int *contagem = calloc((size_t)(in->n > 0 ? in->n : 1), sizeof(int));
    if (!contagem) { r->viavel = false; erro(r, "sem memoria", 0, 0); return; }
    /* Rota: deposito implicito no inicio e no fim; 0 nao pode aparecer. */
    double tc = 0.0;
    int anterior = 0;
    for (int i = 0; i < nRota; i++) {
        int c = rota[i];
        if (c == 0) { r->depositoNasExtremidades = false; erro(r, "deposito no meio da rota", i, 0); continue; }
        if (c < 0 || c >= in->n) { r->idsValidos = false; erro(r, "cliente inexistente na rota", c, 0); continue; }
        contagem[c]++;
        tc += D(in, anterior, c);
        anterior = c;
    }
    if (nRota > 0) tc += D(in, anterior, 0);
    r->tempoCaminhao = tc;
    r->clientesCaminhao = nRota;
    /* Missoes. */
    double td = 0.0, area = 0.0;
    Evento *ev = malloc((size_t)(2 * nMissoes + 1) * sizeof(Evento));
    int nev = 0;
    for (int i = 0; i < nMissoes; i++) {
        const MissaoVal *ms = &missoes[i];
        int c = ms->cliente, k = ms->k;
        if (c <= 0 || c >= in->n) { r->idsValidos = false; erro(r, "cliente inexistente em missao", c, 0); continue; }
        contagem[c]++;
        if (!isfinite(ms->inicio) || !isfinite(ms->fim) || ms->inicio < -TOL_ABS || ms->fim < ms->inicio) {
            r->iniciosValidos = false; erro(r, "horario invalido", c, ms->inicio);
        }
        int kmin = minDronesVal(in, c);
        if (kmin == 0) { r->elegibilidade = false; erro(r, "cliente inelegivel atendido por drones", c, k); }
        else if (k < kmin || k > in->m) { r->quantidadeSuficiente = false; erro(r, "quantidade de drones insuficiente ou acima da frota", c, k); }
        else if (!isfinite(tauVal(in, c, k))) { r->restricoesFisicasTau = false; erro(r, "combinacao (cliente,k) inviavel em tau_kj", c, k); }
        double tau = tauVal(in, c, k);
        if (isfinite(tau)) {
            if (!proximo(ms->fim - ms->inicio, tau)) { r->duracoesConsistentes = false; erro(r, "duracao diferente de tau_kj", c, ms->fim - ms->inicio); }
            area += k * tau;
        }
        if (k >= 2) r->missoesColaborativas++;
        if (k > r->maiorK) r->maiorK = k;
        if (isfinite(ms->fim)) td = fmax(td, ms->fim);
        if (ev && isfinite(ms->inicio) && isfinite(ms->fim) && ms->fim > ms->inicio) {
            ev[nev++] = (Evento){ms->inicio, k};
            ev[nev++] = (Evento){ms->fim, -k};
        }
    }
    r->clientesDrones = nMissoes;
    r->tempoDrones = td;
    /* Capacidade simultanea: varredura de eventos. */
    if (ev) {
        qsort(ev, (size_t)nev, sizeof *ev, compararEventos);
        int uso = 0;
        for (int i = 0; i < nev; i++) {
            uso += ev[i].delta;
            if (uso > r->picoDrones) r->picoDrones = uso;
            if (uso > in->m) { r->capacidadeFrota = false; erro(r, "frota excedida", uso, ev[i].t); }
        }
        free(ev);
    }
    /* Cobertura. */
    for (int c = 1; c < in->n; c++) {
        if (contagem[c] == 0) { r->coberturaCompleta = false; erro(r, "cliente nao atendido", c, 0); }
        if (contagem[c] > 1) { r->semDuplicados = false; erro(r, "cliente atendido mais de uma vez", c, contagem[c]); }
    }
    free(contagem);
    r->makespan = fmax(tc, td);
    r->utilizacaoFrota = (nMissoes > 0 && td > 0 && in->m > 0) ? area / (in->m * td) : NAN;
    if (!isnan(caminhaoInformado) && !proximo(caminhaoInformado, tc)) { r->tempoCaminhaoCorreto = false; erro(r, "tempo do caminhao informado difere", 0, caminhaoInformado); }
    if (!isnan(dronesInformado) && !proximo(dronesInformado, td)) { r->tempoDronesCorreto = false; erro(r, "tempo dos drones informado difere", 0, dronesInformado); }
    if (!isnan(makespanInformado) && !proximo(makespanInformado, r->makespan)) { r->makespanCorreto = false; erro(r, "makespan informado difere", 0, makespanInformado); }
    r->viavel = r->coberturaCompleta && r->semDuplicados && r->idsValidos && r->depositoNasExtremidades &&
                r->elegibilidade && r->quantidadeSuficiente && r->restricoesFisicasTau &&
                r->duracoesConsistentes && r->iniciosValidos && r->capacidadeFrota &&
                r->tempoCaminhaoCorreto && r->tempoDronesCorreto && r->makespanCorreto;
}

/* ---------------------------------------------------- TSP exato e LB */
double tspHeldKarpVal(const InstanciaVal *in, const int *cl, int q, int *rotaOtima)
{
    if (q <= 0) return 0.0;
    if (q == 1) { if (rotaOtima) rotaOtima[0] = cl[0]; return D(in, 0, cl[0]) + D(in, cl[0], 0); }
    if (q > 16) return NAN;
    size_t total = (size_t)1 << q;
    double *dp = malloc(total * q * sizeof(double));
    signed char *pai = malloc(total * q);
    if (!dp || !pai) { free(dp); free(pai); return NAN; }
    for (size_t i = 0; i < total * q; i++) dp[i] = INFINITY;
    for (int j = 0; j < q; j++) { dp[((size_t)1 << j) * q + j] = D(in, 0, cl[j]); pai[((size_t)1 << j) * q + j] = -1; }
    for (size_t S = 1; S < total; S++)
        for (int j = 0; j < q; j++) {
            if (!(S >> j & 1)) continue;
            double base = dp[S * q + j];
            if (!isfinite(base)) continue;
            for (int k = 0; k < q; k++) {
                if (S >> k & 1) continue;
                size_t T = S | ((size_t)1 << k);
                double v = base + D(in, cl[j], cl[k]);
                if (v < dp[T * q + k]) { dp[T * q + k] = v; pai[T * q + k] = (signed char)j; }
            }
        }
    double melhor = INFINITY;
    int fim = -1;
    for (int j = 0; j < q; j++) {
        double v = dp[(total - 1) * q + j] + D(in, cl[j], 0);
        if (v < melhor) { melhor = v; fim = j; }
    }
    if (rotaOtima && fim >= 0) {
        size_t S = total - 1;
        int j = fim;
        for (int p = q - 1; p >= 0; p--) {
            rotaOtima[p] = cl[j];
            int a = pai[S * q + j];
            S &= ~((size_t)1 << j);
            j = a;
        }
    }
    free(dp); free(pai);
    return melhor;
}

double tspUmaArvoreVal(const InstanciaVal *in, const int *cl, int q, int passos)
{
    if (q <= 0) return 0.0;
    if (q == 1) return D(in, 0, cl[0]) + D(in, cl[0], 0);
    double *pi = calloc(q, sizeof(double)), *chave = malloc(q * sizeof(double));
    int *grau = malloc(q * sizeof(int)), *paiArv = malloc(q * sizeof(int));
    bool *dentro = malloc(q * sizeof(bool));
    if (!pi || !chave || !grau || !paiArv || !dentro) { free(pi); free(chave); free(grau); free(paiArv); free(dentro); return 0.0; }
    /* Limite superior para o passo: vizinho mais proximo. */
    double ub = 0.0;
    {
        bool *usado = calloc(q, sizeof(bool));
        int atual = 0;
        for (int p = 0; p < q && usado; p++) {
            int melhor = -1;
            for (int j = 0; j < q; j++)
                if (!usado[j] && (melhor < 0 || D(in, atual, cl[j]) < D(in, atual, cl[melhor]))) melhor = j;
            usado[melhor] = true;
            ub += D(in, atual, cl[melhor]);
            atual = cl[melhor];
        }
        ub += D(in, atual, 0);
        free(usado);
    }
    double melhorLb = 0.0, lambda = 2.0;
    for (int it = 0; it < passos; it++) {
        for (int i = 0; i < q; i++) { chave[i] = INFINITY; dentro[i] = false; grau[i] = 0; paiArv[i] = -1; }
        chave[0] = 0.0;
        double valor = 0.0;
        for (int t = 0; t < q; t++) {
            int a = -1;
            for (int i = 0; i < q; i++) if (!dentro[i] && (a < 0 || chave[i] < chave[a])) a = i;
            dentro[a] = true;
            valor += chave[a];
            if (paiArv[a] >= 0) { grau[a]++; grau[paiArv[a]]++; }
            for (int j = 0; j < q; j++)
                if (!dentro[j]) {
                    double c = D(in, cl[a], cl[j]) + pi[a] + pi[j];
                    if (c < chave[j]) { chave[j] = c; paiArv[j] = a; }
                }
        }
        int p1 = -1, p2 = -1;
        for (int i = 0; i < q; i++) {
            double c = D(in, 0, cl[i]) + pi[i];
            if (p1 < 0 || c < D(in, 0, cl[p1]) + pi[p1]) { p2 = p1; p1 = i; }
            else if (p2 < 0 || c < D(in, 0, cl[p2]) + pi[p2]) p2 = i;
        }
        valor += D(in, 0, cl[p1]) + pi[p1] + D(in, 0, cl[p2]) + pi[p2];
        grau[p1]++; grau[p2]++;
        for (int i = 0; i < q; i++) valor -= 2.0 * pi[i];
        if (valor > melhorLb) melhorLb = valor;
        double norma = 0.0;
        for (int i = 0; i < q; i++) norma += (double)(grau[i] - 2) * (grau[i] - 2);
        if (norma == 0.0) break;
        double passo = lambda * fmax(ub - valor, 1e-9) / norma;
        for (int i = 0; i < q; i++) pi[i] += passo * (grau[i] - 2);
        lambda *= 0.95;
    }
    free(pi); free(chave); free(grau); free(paiArv); free(dentro);
    return melhorLb;
}

/* ------------------------------------------- escalonamento exato drones */
#define DX_MAX 12
typedef struct OpcaoDx { int k; double p; } OpcaoDx;
typedef struct BuscaDx {
    const InstanciaVal *in;
    int q, m, cl[DX_MAX], nop[DX_MAX];
    OpcaoDx op[DX_MAX][24];
    double minCarga[DX_MAX], minDur[DX_MAX];
    bool inteiro;
    int k[DX_MAX];
    double s[DX_MAX], e[DX_MAX];
    bool colocado[DX_MAX];
    double melhor;
    MissaoVal melhorMissoes[DX_MAX];
    unsigned long long nos, maxNos;
    bool interrompido;
} BuscaDx;

static void dfsDx(BuscaDx *b, int colocados, double ultimo, int ultimoJob, double maxFim, double carga)
{
    if (b->interrompido) return;
    if (b->maxNos && b->nos >= b->maxNos) { b->interrompido = true; return; }
    b->nos++;
    if (colocados == b->q) {
        if (maxFim < b->melhor - 1e-9) {
            b->melhor = maxFim;
            for (int j = 0; j < b->q; j++) b->melhorMissoes[j] = (MissaoVal){b->cl[j], b->k[j], b->s[j], b->e[j]};
        }
        return;
    }
    double resto = 0.0, lb = maxFim;
    for (int j = 0; j < b->q; j++)
        if (!b->colocado[j]) { resto += b->minCarga[j]; lb = fmax(lb, ultimo + b->minDur[j]); }
    double carregado = (carga + resto) / b->m;
    if (b->inteiro) carregado = ceil(carregado - 1e-9);
    lb = fmax(lb, carregado);
    if (lb >= b->melhor - 1e-9) return;
    double tempos[2 * DX_MAX + 1];
    int nt = 0;
    tempos[nt++] = ultimo;
    for (int j = 0; j < b->q; j++)
        if (b->colocado[j] && b->e[j] > ultimo + 1e-12) {
            bool repetido = false;
            for (int t = 0; t < nt; t++) if (fabs(tempos[t] - b->e[j]) <= 1e-12) repetido = true;
            if (!repetido) tempos[nt++] = b->e[j];
        }
    for (int a = 1; a < nt; a++) {  /* ordena tempos candidatos */
        double v = tempos[a];
        int c = a;
        while (c > 0 && tempos[c - 1] > v) { tempos[c] = tempos[c - 1]; c--; }
        tempos[c] = v;
    }
    for (int it = 0; it < nt; it++) {
        double t = tempos[it];
        int uso = 0;  /* jobs colocados tem inicio <= t: basta checar o instante t */
        for (int i = 0; i < b->q; i++)
            if (b->colocado[i] && b->s[i] <= t + 1e-12 && t < b->e[i] - 1e-12) uso += b->k[i];
        for (int j = 0; j < b->q; j++) {
            if (b->colocado[j]) continue;
            if (colocados > 0 && fabs(t - ultimo) <= 1e-12 && j < ultimoJob) continue;  /* ordem canonica */
            for (int o = 0; o < b->nop[j]; o++) {
                int k = b->op[j][o].k;
                double p = b->op[j][o].p;
                if (uso + k > b->m) continue;
                if (t + p >= b->melhor - 1e-9) continue;
                b->colocado[j] = true; b->k[j] = k; b->s[j] = t; b->e[j] = t + p;
                dfsDx(b, colocados + 1, t, j, fmax(maxFim, t + p), carga + k * p);
                b->colocado[j] = false;
                if (b->interrompido) return;
            }
        }
    }
}

static double dronesExatoUb(const InstanciaVal *in, const int *cl, int q, double ub, MissaoVal *saida,
                            unsigned long long maxNos, unsigned long long *nos, bool *completo)
{
    if (completo) *completo = true;
    if (q == 0) return 0.0;
    if (q > DX_MAX || in->m < 1) { if (completo) *completo = false; return NAN; }
    BuscaDx b;
    memset(&b, 0, sizeof b);
    b.in = in; b.q = q; b.m = in->m; b.melhor = ub; b.maxNos = maxNos; b.inteiro = true;
    for (int j = 0; j < q; j++) {
        b.cl[j] = cl[j];
        b.minCarga[j] = b.minDur[j] = INFINITY;
        for (int k = 1; k <= in->m && k < 24; k++) {
            double t = tauVal(in, cl[j], k);
            if (!isfinite(t)) continue;
            bool dominada = false;  /* menos drones com duracao <= domina */
            for (int o = 0; o < b.nop[j]; o++) if (b.op[j][o].p <= t) dominada = true;
            if (dominada) continue;
            b.op[j][b.nop[j]++] = (OpcaoDx){k, t};
            b.minCarga[j] = fmin(b.minCarga[j], k * t);
            b.minDur[j] = fmin(b.minDur[j], t);
            if (floor(t) != t) b.inteiro = false;
        }
        if (b.nop[j] == 0) { if (completo) *completo = false; return NAN; }
    }
    /* Incumbente guloso proprio: cada job, na ordem, com menor termino. */
    if (!isfinite(b.melhor)) {
        double s[DX_MAX], e[DX_MAX];
        int kk[DX_MAX];
        double mx = 0.0;
        for (int j = 0; j < q; j++) {
            double melhorFim = INFINITY, melhorIni = 0;
            int melhorK = 0;
            for (int o = 0; o < b.nop[j]; o++) {
                int k = b.op[j][o].k;
                double p = b.op[j][o].p;
                /* inicios candidatos: 0 e terminos anteriores */
                double cand[DX_MAX + 1];
                int nc = 0;
                cand[nc++] = 0.0;
                for (int i = 0; i < j; i++) cand[nc++] = e[i];
                for (int c = 0; c < nc; c++) {
                    double t = cand[c];
                    bool cabe = true;
                    /* verifica capacidade em t e em cada inicio dentro de [t,t+p) */
                    double pontos[DX_MAX + 1];
                    int np = 0;
                    pontos[np++] = t;
                    for (int i = 0; i < j; i++) if (s[i] > t && s[i] < t + p) pontos[np++] = s[i];
                    for (int a = 0; a < np && cabe; a++) {
                        int uso = k;
                        for (int i = 0; i < j; i++) if (s[i] <= pontos[a] && pontos[a] < e[i]) uso += kk[i];
                        if (uso > in->m) cabe = false;
                    }
                    if (cabe && t + p < melhorFim) { melhorFim = t + p; melhorIni = t; melhorK = k; }
                }
            }
            s[j] = melhorIni; e[j] = melhorFim; kk[j] = melhorK;
            mx = fmax(mx, melhorFim);
        }
        b.melhor = mx + 1e-7;  /* permite que a busca reencontre o mesmo valor */
        for (int j = 0; j < q; j++) b.melhorMissoes[j] = (MissaoVal){cl[j], kk[j], s[j], e[j]};
    }
    double inicial = b.melhor;
    dfsDx(&b, 0, 0.0, -1, 0.0, 0.0);
    if (nos) *nos += b.nos;
    if (completo) *completo = !b.interrompido;
    if (b.melhor >= inicial && isfinite(ub) && inicial == ub) return INFINITY;  /* nada melhor que ub */
    if (saida) memcpy(saida, b.melhorMissoes, (size_t)q * sizeof *saida);
    return b.melhor;
}

double dronesExatoVal(const InstanciaVal *in, const int *clientes, int q, MissaoVal *saida,
                      unsigned long long maxNos, unsigned long long *nos, bool *completo)
{
    unsigned long long local = 0;
    double v = dronesExatoUb(in, clientes, q, INFINITY, saida, maxNos, nos ? nos : &local, completo);
    /* O incumbente inicial recebeu folga de 1e-7; remove-a se a busca nao melhorou. */
    if (isfinite(v) && saida) {
        double mx = 0.0;
        for (int j = 0; j < q; j++) mx = fmax(mx, saida[j].fim);
        return mx;
    }
    return v;
}

int pdstspcExatoVal(const InstanciaVal *in, unsigned long long maxNos, ResultadoExatoVal *r)
{
    memset(r, 0, sizeof *r);
    double inicio = expRelogio();
    int N = in->n - 1;
    if (N < 1 || N > 12) return 0;
    int cl[16];
    for (int i = 0; i < N; i++) cl[i] = i + 1;
    size_t total = (size_t)1 << N;
    /* Held-Karp completo: custo da melhor rota para cada subconjunto. */
    double *dp = malloc(total * N * sizeof(double)), *tour = malloc(total * sizeof(double));
    if (!dp || !tour) { free(dp); free(tour); return 0; }
    for (size_t i = 0; i < total * N; i++) dp[i] = INFINITY;
    for (int j = 0; j < N; j++) dp[((size_t)1 << j) * N + j] = D(in, 0, cl[j]);
    for (size_t S = 1; S < total; S++)
        for (int j = 0; j < N; j++) {
            if (!(S >> j & 1) || !isfinite(dp[S * N + j])) continue;
            for (int k = 0; k < N; k++) {
                if (S >> k & 1) continue;
                size_t T = S | ((size_t)1 << k);
                double v = dp[S * N + j] + D(in, cl[j], cl[k]);
                if (v < dp[T * N + k]) dp[T * N + k] = v;
            }
        }
    tour[0] = 0.0;
    for (size_t S = 1; S < total; S++) {
        tour[S] = INFINITY;
        for (int j = 0; j < N; j++)
            if (S >> j & 1) tour[S] = fmin(tour[S], dp[S * N + j] + D(in, cl[j], 0));
    }
    size_t elegiveis = 0;
    for (int j = 0; j < N; j++) if (minDronesVal(in, cl[j])) elegiveis |= (size_t)1 << j;
    double melhor = tour[total - 1];
    size_t melhorD = 0;
    MissaoVal melhorM[16], tmp[16];
    r->completo = true;
    /* Percorre todos os subconjuntos D de elegiveis (sub-mascaras). */
    for (size_t Dm = elegiveis;; Dm = (Dm - 1) & elegiveis) {
        r->particoes++;
        double tc = tour[(total - 1) ^ Dm];
        if (tc < melhor - 1e-9 || Dm == 0) {
            int dc[16], q = 0;
            for (int j = 0; j < N; j++) if (Dm >> j & 1) dc[q++] = cl[j];
            bool completo = true;
            double td = q ? dronesExatoUb(in, dc, q, melhor, tmp, maxNos, &r->nosDrones, &completo) : 0.0;
            if (!completo) r->completo = false;
            if (isfinite(td)) {
                double v = fmax(tc, td);
                if (v < melhor - 1e-9) {
                    melhor = v; melhorD = Dm;
                    memcpy(melhorM, tmp, (size_t)q * sizeof *tmp);
                    r->nMissoes = q;
                }
            }
        }
        if (Dm == 0) break;
    }
    if (melhorD == 0) r->nMissoes = 0;
    int tcSet[16], q = 0;
    for (int j = 0; j < N; j++) if (!(melhorD >> j & 1)) tcSet[q++] = cl[j];
    r->nRota = q;
    tspHeldKarpVal(in, tcSet, q, r->rota);
    memcpy(r->missoes, melhorM, (size_t)r->nMissoes * sizeof *melhorM);
    r->otimo = melhor;
    r->segundos = expRelogio() - inicio;
    free(dp); free(tour);
    return 1;
}

/* ----------------------------------------------------- limite inferior */
static double tspLb(const InstanciaVal *in, const int *cl, int q)
{
    if (q <= 12) return tspHeldKarpVal(in, cl, q, NULL);
    return tspUmaArvoreVal(in, cl, q, 80);
}

static int compararReais(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

void limiteInferiorVal(const InstanciaVal *in, LimiteInferiorVal *r)
{
    memset(r, 0, sizeof *r);
    int N = in->n - 1;
    if (N < 1) return;
    bool inteiro = true;
    for (int i = 0; i < in->n * in->n; i++) if (fabs(in->dist[i] - nearbyint(in->dist[i])) > 1e-9) inteiro = false;
    double *dmin = malloc((size_t)in->n * sizeof(double)), *b = malloc((size_t)in->n * sizeof(double));
    int *F = malloc((size_t)in->n * sizeof(int));
    if (!dmin || !b || !F) { free(dmin); free(b); free(F); return; }
    int nb = 0, nf = 0;
    for (int j = 1; j < in->n; j++) {
        dmin[j] = INFINITY;
        for (int k = 1; k <= in->m; k++) {
            double t = tauVal(in, j, k);
            if (isfinite(t)) {
                dmin[j] = fmin(dmin[j], t);
                if (fabs(t - nearbyint(t)) > 1e-9) inteiro = false;
            }
        }
        double idaVolta = D(in, 0, j) + D(in, j, 0);
        r->lbIndividual = fmax(r->lbIndividual, fmin(idaVolta, dmin[j]));
        if (isfinite(dmin[j])) b[nb++] = dmin[j];
        else F[nf++] = j;
    }
    r->lbTspInelegiveis = tspLb(in, F, nf);
    qsort(b, (size_t)nb, sizeof(double), compararReais);
    int u = 0;
    for (int i = 0; i < nb; i++) if (u == 0 || b[i] > b[u - 1]) b[u++] = b[i];
    nb = u;
    r->lbParametrico = NAN;
    /* Intervalo antes do primeiro ponto de quebra: nenhum drone atende. */
    for (int i = -1; i < nb; i++) {
        double baixo = i < 0 ? 0.0 : b[i];
        double alto = i + 1 < nb ? b[i + 1] : INFINITY;
        nf = 0;
        for (int j = 1; j < in->n; j++) if (!isfinite(dmin[j]) || dmin[j] > baixo || (i < 0)) F[nf++] = j;
        double lb = tspLb(in, F, nf);
        double c = fmax(baixo, lb);
        if (c < alto) { r->lbParametrico = c; break; }
    }
    if (isnan(r->lbParametrico)) r->lbParametrico = r->lbTspInelegiveis;
    r->lb = fmax(r->lbIndividual, fmax(r->lbParametrico, r->lbTspInelegiveis));
    r->arredondadoInteiro = inteiro;
    if (inteiro) r->lb = ceil(r->lb - 1e-9);
    free(dmin); free(b); free(F);
}
