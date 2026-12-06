/* Executa cem buscas por cada instancia ainda sem gap zero registrado. */
#define SELECAO_SEM_GAP_ZERO
#define PARAR_AO_ATINGIR_REFERENCIA
#define INSTANCIAS_SEM_GAP_ZERO \
    "99-rc-c", "105-rc-e", "108-rc-e", "121-rc-e", "126-r-c", \
    "144-rc-c", "173-rc-c", "187-rc-e", "200-r-e"
#define ROTULO_SELECAO "9 instancias ainda sem gap zero (referencia 2025)"
#define PREFIXO_REPETICOES "repeticoes_gap_nao_zero"
#include "repetir_gap5.c"
