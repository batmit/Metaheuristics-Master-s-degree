#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#include "exp_util.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#endif

double expRelogio(void)
{
#ifdef _WIN32
    LARGE_INTEGER v, f;
    QueryPerformanceCounter(&v);
    QueryPerformanceFrequency(&f);
    return (double)v.QuadPart / (double)f.QuadPart;
#elif defined(CLOCK_MONOTONIC)
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec;
#else
    struct timespec t;
    timespec_get(&t, TIME_UTC);
    return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec;
#endif
}

double expCpu(void)
{
#ifdef _WIN32
    FILETIME criacao, saida, kernel, usuario;
    if (!GetProcessTimes(GetCurrentProcess(), &criacao, &saida, &kernel, &usuario)) return -1.0;
    ULARGE_INTEGER k, u;
    k.LowPart = kernel.dwLowDateTime; k.HighPart = kernel.dwHighDateTime;
    u.LowPart = usuario.dwLowDateTime; u.HighPart = usuario.dwHighDateTime;
    return (double)(k.QuadPart + u.QuadPart) * 1e-7;
#elif defined(CLOCK_PROCESS_CPUTIME_ID)
    struct timespec t;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t) != 0) return -1.0;
    return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec;
#else
    clock_t c = clock();
    return c == (clock_t)-1 ? -1.0 : (double)c / CLOCKS_PER_SEC;
#endif
}

/* ---------------------------------------------------------------- JSON */
static void separar(ExpJson *j, const char *chave)
{
    if (j->profundidade > 0) {
        if (!j->primeiro[j->profundidade]) fputc(',', j->f);
        j->primeiro[j->profundidade] = false;
    }
    if (chave) {
        fputc('"', j->f);
        for (const char *c = chave; *c; c++) {
            if (*c == '"' || *c == '\\') fputc('\\', j->f);
            fputc(*c, j->f);
        }
        fputs("\":", j->f);
    }
}

void jsonIniciar(ExpJson *j, FILE *f)
{
    memset(j, 0, sizeof *j);
    j->f = f;
}

void jsonObjeto(ExpJson *j, const char *chave)
{
    separar(j, chave);
    fputc('{', j->f);
    if (j->profundidade < 95) j->primeiro[++j->profundidade] = true;
}

void jsonFimObjeto(ExpJson *j)
{
    fputc('}', j->f);
    if (j->profundidade > 0) j->profundidade--;
}

void jsonLista(ExpJson *j, const char *chave)
{
    separar(j, chave);
    fputc('[', j->f);
    if (j->profundidade < 95) j->primeiro[++j->profundidade] = true;
}

void jsonFimLista(ExpJson *j)
{
    fputc(']', j->f);
    if (j->profundidade > 0) j->profundidade--;
}

void jsonNumero(ExpJson *j, const char *chave, double v)
{
    separar(j, chave);
    if (!isfinite(v)) { fputs("null", j->f); return; }
    char buf[40];
    for (int prec = 15; prec <= 17; prec++) {  /* menor representacao que reproduz o valor */
        snprintf(buf, sizeof buf, "%.*g", prec, v);
        if (strtod(buf, NULL) == v) break;
    }
    fputs(buf, j->f);
}

void jsonInteiro(ExpJson *j, const char *chave, long long v)
{
    separar(j, chave);
    fprintf(j->f, "%lld", v);
}

void jsonNatural(ExpJson *j, const char *chave, unsigned long long v)
{
    separar(j, chave);
    fprintf(j->f, "%llu", v);
}

void jsonLogico(ExpJson *j, const char *chave, bool v)
{
    separar(j, chave);
    fputs(v ? "true" : "false", j->f);
}

void jsonTexto(ExpJson *j, const char *chave, const char *v)
{
    separar(j, chave);
    if (!v) { fputs("null", j->f); return; }
    fputc('"', j->f);
    for (const unsigned char *c = (const unsigned char *)v; *c; c++) {
        if (*c == '"' || *c == '\\') { fputc('\\', j->f); fputc(*c, j->f); }
        else if (*c == '\n') fputs("\\n", j->f);
        else if (*c == '\r') fputs("\\r", j->f);
        else if (*c == '\t') fputs("\\t", j->f);
        else if (*c < 0x20) fprintf(j->f, "\\u%04x", *c);
        else fputc(*c, j->f);
    }
    fputc('"', j->f);
}

void jsonNulo(ExpJson *j, const char *chave)
{
    separar(j, chave);
    fputs("null", j->f);
}

void jsonFinalizar(ExpJson *j)
{
    fputc('\n', j->f);
    fflush(j->f);
}

/* ---------------------------------------------------------- argumentos */
const char *argTexto(int argc, char **argv, const char *nome, const char *padrao)
{
    for (int i = 1; i + 1 < argc; i++)
        if (!strcmp(argv[i], nome)) return argv[i + 1];
    return padrao;
}

double argReal(int argc, char **argv, const char *nome, double padrao)
{
    const char *t = argTexto(argc, argv, nome, NULL);
    if (!t) return padrao;
    char *fim = NULL;
    double v = strtod(t, &fim);
    if (fim == t || *fim) {
        fprintf(stderr, "Valor real invalido para %s: %s\n", nome, t);
        exit(2);
    }
    return v;
}

long long argInteiro(int argc, char **argv, const char *nome, long long padrao)
{
    const char *t = argTexto(argc, argv, nome, NULL);
    if (!t) return padrao;
    char *fim = NULL;
    long long v = strtoll(t, &fim, 10);
    if (fim == t || *fim) {
        fprintf(stderr, "Valor inteiro invalido para %s: %s\n", nome, t);
        exit(2);
    }
    return v;
}

bool argPresente(int argc, char **argv, const char *nome)
{
    for (int i = 1; i < argc; i++)
        if (!strcmp(argv[i], nome)) return true;
    return false;
}
