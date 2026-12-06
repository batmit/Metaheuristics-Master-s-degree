/* Reutiliza catalogo, leitura, perfil e avaliacao do executavel principal. */
#define main mainLoteOriginal
#include "main.c"
#undef main

#ifndef REPETICOES_GAP5
#define REPETICOES_GAP5 100
#endif
#define ENTRADA_GAP5 "resultados/execucao_atual.csv"
#ifndef ROTULO_SELECAO
#define ROTULO_SELECAO "gap > 5%% em " ENTRADA_GAP5 " (referencia 2025)"
#endif
#ifndef PREFIXO_REPETICOES
#define PREFIXO_REPETICOES "repeticoes_gap5"
#endif

#ifndef SELECAO_SEM_GAP_ZERO
static int selecionarCasos(int selecionados[TOTAL_CASOS])
{
    FILE *f = fopen(ENTRADA_GAP5, "r");
    if (!f) { perror(ENTRADA_GAP5); return -1; }
    char linha[512], nome[64];
    if (!fgets(linha, sizeof linha, f)) { fclose(f); return -1; }
    char *titulo = linha;
    if (!strncmp(titulo, "\xEF\xBB\xBF", 3)) titulo += 3;
    if (strncmp(titulo, "instancia,resultado_atual,", 25)) {
        fprintf(stderr, "Cabecalho invalido em " ENTRADA_GAP5 ".\n");
        fclose(f); return -1;
    }
    int quantidade = 0;
    while (fgets(linha, sizeof linha, f)) {
        double valor;
        if (sscanf(linha, "%63[^,],%lf", nome, &valor) != 2 || !isfinite(valor) || valor <= 0) continue;
        for (size_t c = 0; c < TOTAL_CASOS; c++)
            if (!strcmp(nome, casos[c].nome) && !selecionados[c] &&
                valor > casos[c].literatura2025 * 1.05 + 1e-9) {
                selecionados[c] = 1; quantidade++;
            }
    }
    int erro = ferror(f);
    fclose(f);
    return erro ? -1 : quantidade;
}
#else
#ifndef INSTANCIAS_SEM_GAP_ZERO
#define INSTANCIAS_SEM_GAP_ZERO \
        "20-r-e", "21-r-e", "25-r-e", "26-r-c", "53-r-e", "67-c-c", \
        "82-rc-c", "99-rc-c", "101-r-c", "103-rc-c", "105-rc-e", \
        "108-rc-e", "114-rc-c", "121-rc-e", "126-r-c", "126-rc-e", \
        "144-rc-c", "165-r-c", "173-r-c", "173-rc-c", "187-rc-e", "200-r-e"
#endif
static int selecionarCasos(int selecionados[TOTAL_CASOS])
{
    static const char *nomes[] = { INSTANCIAS_SEM_GAP_ZERO };
    int quantidade = 0;
    for (size_t i = 0; i < sizeof nomes / sizeof nomes[0]; i++) {
        int encontrada = 0;
        for (size_t c = 0; c < TOTAL_CASOS; c++)
            if (!strcmp(nomes[i], casos[c].nome)) {
                selecionados[c] = 1; quantidade++; encontrada = 1; break;
            }
        if (!encontrada) { fprintf(stderr, "Instancia desconhecida: %s\n", nomes[i]); return -1; }
    }
    return quantidade;
}
#endif

static int executarRepeticoes(void)
{
    if (!prepararDiretorio()) return EXIT_FAILURE;
    int selecionados[TOTAL_CASOS] = {0};
    int quantidade = selecionarCasos(selecionados);
    if (quantidade < 0) return EXIT_FAILURE;
    printf("Selecao: " ROTULO_SELECAO ".\n");
    printf("%d instancias, %d buscas por instancia, teto %.0f s por busca.\n",
           quantidade, REPETICOES_GAP5, (double)SA_SEGUNDOS_POR_INSTANCIA);
    if (!quantidade) return EXIT_SUCCESS;

    char pasta[256], arquivo[320];
    time_t agora = time(NULL);
    struct tm *data = localtime(&agora);
    char etiqueta[32];
    if (!data || !strftime(etiqueta, sizeof etiqueta, "%Y%m%d_%H%M%S", data)) return EXIT_FAILURE;
    int criada = 0;
    for (int i = 0; i < 1000; i++) {
        snprintf(pasta, sizeof pasta, "resultados/" PREFIXO_REPETICOES "_%s_%d", etiqueta, i);
#ifdef _WIN32
        int rc = _mkdir(pasta);
#else
        int rc = mkdir(pasta, 0755);
#endif
        if (!rc) { criada = 1; break; }
        if (errno != EEXIST) { perror(pasta); return EXIT_FAILURE; }
    }
    if (!criada) return EXIT_FAILURE;
    snprintf(arquivo, sizeof arquivo, "%s/execucoes.csv", pasta);
    FILE *execucoes = fopen(arquivo, "w");
    if (!execucoes) return EXIT_FAILURE;
    snprintf(arquivo, sizeof arquivo, "%s/resumo.csv", pasta);
    FILE *resumo = fopen(arquivo, "w");
    if (!resumo) { fclose(execucoes); return EXIT_FAILURE; }
    fprintf(execucoes, "instancia,rodada,semente,makespan,gap_percentual,segundos,status\n");
    fprintf(resumo, "instancia,sucessos,falhas,melhor,media,pior,gap_melhor,gap_medio,tempo_medio_s\n");
    printf("Saida: %s\n", pasta);
    unsigned int sementeBase = (unsigned int)agora;
    printf("Semente base: %u\n\n", sementeBase);
    ParametrosSA p = parametrosSARapido();
    p.limiteSegundos = SA_SEGUNDOS_POR_INSTANCIA;
    int sucesso = 1;
    for (size_t c = 0; c < TOTAL_CASOS; c++) {
        if (!selecionados[c]) continue;
        Instancia inst = {0};
        if (!carregarCaso(&casos[c], &inst)) {
            fprintf(stderr, "Falha ao carregar %s.\n", casos[c].nome);
            liberarInstancia(&inst); sucesso = 0; continue;
        }
        double melhor = INFINITY, pior = -INFINITY, soma = 0, somaTempo = 0;
        int n = 0, falhas = 0;
        printf("%-12s %6s %10s %9s %10s %10s %10s %9s\n",
               "Instancia", "Rodada", "Atual", "Gap (%)", "Melhor", "Media", "Pior", "Tempo (s)");
        for (int r = 0; r < REPETICOES_GAP5; r++) {
            unsigned int seed = sementeBase + (unsigned int)(c * REPETICOES_GAP5 + r);
            srand(seed);
            double valor = INFINITY, inicio = segundosAgora();
            int ok = resolverCaso(&inst, &p, &valor) && isfinite(valor);
            double tempo = segundosAgora() - inicio;
            if (ok) {
                n++; soma += valor; somaTempo += tempo;
                melhor = fmin(melhor, valor); pior = fmax(pior, valor);
                double gap = 100 * (valor / casos[c].literatura2025 - 1);
                fprintf(execucoes, "%s,%d,%u,%.9f,%.9f,%.9f,ok\n", casos[c].nome, r+1, seed, valor, gap, tempo);
                printf("%-12s %3d/%-3d %10.2f %9.2f %10.2f %10.2f %10.2f %9.3f\n",
                       casos[c].nome, r+1, REPETICOES_GAP5, valor, gap, melhor, soma/n, pior, tempo);
            } else {
                falhas++; sucesso = 0;
                fprintf(execucoes, "%s,%d,%u,,,%.9f,falha\n", casos[c].nome, r+1, seed, tempo);
                printf("%-12s %3d/%-3d FALHA\n", casos[c].nome, r+1, REPETICOES_GAP5);
            }
            fflush(stdout);
            if (fflush(execucoes) || ferror(execucoes)) { liberarInstancia(&inst); fclose(execucoes); fclose(resumo); return EXIT_FAILURE; }
#ifdef PARAR_AO_ATINGIR_REFERENCIA
            if (ok && valor <= casos[c].literatura2025 + 1e-9) {
                printf("Referencia atingida em %s na rodada %d. Iniciando a proxima instancia.\n",
                       casos[c].nome, r+1);
                fflush(stdout);
                break;
            }
#endif
        }
        if (n) {
            double gm = 100*(melhor/casos[c].literatura2025-1);
            double ga = 100*(soma/n/casos[c].literatura2025-1);
            fprintf(resumo, "%s,%d,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n", casos[c].nome, n, falhas, melhor, soma/n, pior, gm, ga, somaTempo/n);
            printf("Resumo %s: melhor %.2f (gap %.2f%%), media %.2f (gap %.2f%%), pior %.2f; %d falhas.\n\n",
                   casos[c].nome, melhor, gm, soma/n, ga, pior, falhas);
        } else fprintf(resumo, "%s,0,%d,,,,,,\n", casos[c].nome, falhas);
        if (fflush(resumo) || ferror(resumo)) sucesso = 0;
        liberarInstancia(&inst);
    }
    if (fclose(execucoes)) sucesso = 0;
    if (fclose(resumo)) sucesso = 0;
    printf("Concluido. Resultados em %s\n", pasta);
    return sucesso ? EXIT_SUCCESS : EXIT_FAILURE;
}

#ifndef REPETICOES_SEM_MAIN
int main(void)
{
    int resultado = executarRepeticoes();
#ifdef _WIN32
    DWORD processos[2];
    if (GetConsoleProcessList(processos, 2) == 1) {
        fprintf(stderr, "\nPressione Enter para fechar.\n");
        (void)getchar();
    }
#endif
    return resultado;
}
#endif
