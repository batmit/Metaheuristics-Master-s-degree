#ifndef EXP_UTIL_H
#define EXP_UTIL_H
/* Utilitarios da infraestrutura experimental: relogios, JSON e argumentos.
 * Nao contem logica dos algoritmos; apenas medicao e serializacao. */
#include <stdbool.h>
#include <stdio.h>

/* Relogio de parede monotonico (s). */
double expRelogio(void);
/* Tempo de CPU do processo (usuario+sistema, s); negativo se indisponivel. */
double expCpu(void);

/* Escritor JSON minimo, sem NaN/Infinity: valores nao finitos viram null. */
typedef struct ExpJson {
    FILE *f;
    int profundidade;
    bool primeiro[96];
} ExpJson;

void jsonIniciar(ExpJson *j, FILE *f);
void jsonObjeto(ExpJson *j, const char *chave);   /* chave NULL em listas/raiz */
void jsonFimObjeto(ExpJson *j);
void jsonLista(ExpJson *j, const char *chave);
void jsonFimLista(ExpJson *j);
void jsonNumero(ExpJson *j, const char *chave, double v);
void jsonInteiro(ExpJson *j, const char *chave, long long v);
void jsonNatural(ExpJson *j, const char *chave, unsigned long long v);
void jsonLogico(ExpJson *j, const char *chave, bool v);
void jsonTexto(ExpJson *j, const char *chave, const char *v);
void jsonNulo(ExpJson *j, const char *chave);
void jsonFinalizar(ExpJson *j);                   /* quebra de linha + flush */

/* Argumentos "--nome valor". Retorna o valor ou padrao. */
const char *argTexto(int argc, char **argv, const char *nome, const char *padrao);
double argReal(int argc, char **argv, const char *nome, double padrao);
long long argInteiro(int argc, char **argv, const char *nome, long long padrao);
bool argPresente(int argc, char **argv, const char *nome);

#endif
