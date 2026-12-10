#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L /* clock_gettime(CLOCK_MONOTONIC) */
#endif
#include "SA.h"
#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#endif

/* Retorna o tempo de parede em segundos para limitar a busca. */
double relogioSA(void)
{
#ifdef _WIN32
    LARGE_INTEGER valor,frequencia;
    QueryPerformanceCounter(&valor);QueryPerformanceFrequency(&frequencia);
    return (double)valor.QuadPart/(double)frequencia.QuadPart;
#elif defined(CLOCK_MONOTONIC)
    /* Relogio monotonico: imune a ajustes do relogio do sistema. */
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (double)t.tv_sec+1e-9*t.tv_nsec;
#else
    struct timespec t;
    timespec_get(&t,TIME_UTC);
    return (double)t.tv_sec+1e-9*t.tv_nsec;
#endif
}

/* Instrumentacao: registra nova melhor solucao global (nao usa rand()). */
static void registrarMelhorSA(const ParametrosSA *p,EstatisticasSA *e,const Solucao *melhor,
                              double inicio,double temperatura)
{
    if(melhor->makespan<e->melhorRegistrado-1e-9) {
        e->melhorRegistrado=melhor->makespan;e->novosMelhoresGlobais++;
        e->segundosAteMelhor=relogioSA()-inicio;
        e->avaliacoesAteMelhor=e->avaliacoes;e->iteracoesAteMelhor=e->iteracoes;
        if(p->observarMelhoria) {
            RegistroMelhoriaSA r={melhor->makespan,melhor->tempoCaminhao,melhor->tempoDrones,
                                  temperatura,e->segundosAteMelhor,e->avaliacoes,e->iteracoes};
            p->observarMelhoria(&r,p->contextoMelhoria);
        }
    }
}

/* Instrumentacao: entrega um registro ao observador opcional. */
static void notificarMovimentoSA(const ParametrosSA *p,int tipo,int transferidos,bool aceito,
    bool melhorouAtual,bool novoMelhor,bool alterou,double delta,double candidata,
    double melhor,double temperatura,double segundos,unsigned long long avaliacoes)
{
    if(!p->observarMovimento) return;
    RegistroMovimentoSA r={tipo,transferidos,aceito,melhorouAtual,novoMelhor,alterou,delta,
                           candidata,melhor,temperatura,segundos,avaliacoes};
    p->observarMovimento(&r,p->contextoMovimento);
}

static void copiarSolucao(const Solucao *, Solucao *);

/* Sorteia propostas mistas apenas na calibracao, preservando a escala de T0. */
static int proporCalibracaoSA(const Instancia *inst,const Solucao *a,Solucao *b,
                    const ParametrosSA *p)
{
    if(p->trocasSimultaneas || p->reconstrucaoParcial) {
        double u=(double)rand()/((double)RAND_MAX+1.0);
        double troca=p->trocasSimultaneas?p->probTroca:0;
        if(u<troca) {return trocarRecursosCV(inst,a,b);}
        if(p->reconstrucaoParcial && u<troca+p->probReconstrucao) {
            return reconstruirParcialCV(inst,a,b,p->fracaoMinima,p->fracaoMaxima);
        }
    }
    return gerarVizinhoAvaliadoConfigurado(inst,a,b,NULL,NULL,p->movimentosGrupo);
}

/* Perfil ativo: regret-2 e refinamento periodico da elite como em outubro. */
ParametrosSA parametrosSARapido(void)
{
    return (ParametrosSA){
        .alpha=.99, .gamma=.8, .saMax=500, .tempInicial=10, .tempFinal=.01,
        .pesosAdaptativos=true, .taxaAdaptacao=.2, .pesoMinimo=.1,
        .movimentosGrupo=true, .trocasSimultaneas=true, .reconstrucaoParcial=true,
        .probTroca=.01, .probReconstrucao=.01, .fracaoMinima=.05, .fracaoMaxima=.15,
        .folgaElite=.10, .niveisSemMelhoraRetomada=20, .maxRetomadas=2,
        .reaquecimento=.15, .limiteSegundos=30,
        .minimoAvaliacoes=200000, .niveisParada=400,
        .refinoFinalBB=false, .bbPeriodico=true, .niveisSemMelhoraBB=5,
        .maxNosBB=10000, .segundosPorBB=.02,
        .perturbacaoCaminhao=8, /* Remocao parcial + regret-2 entre recursos. */
        .niveisPerturbacao=20,.maxPerturbacoes=2,.gatilhoFracaoT0=.15,.reaquecimentoFracaoT0=.30,
        .segundosTrocaRecursos=1
    };
}

/* Verifica faixas e consistencia dos parametros antes da busca. */
int validarParametrosSA(const ParametrosSA *parametros)
{
    if (parametros == NULL)
        return 0;

    return parametros->perturbacaoCaminhao>=0 && parametros->perturbacaoCaminhao<=12 &&
        (parametros->perturbacaoCaminhao<3 ||
         (isfinite(parametros->segundosTrocaRecursos) && parametros->segundosTrocaRecursos>0)) &&
        (!parametros->perturbacaoCaminhao ||
         (parametros->niveisPerturbacao>0 && parametros->maxPerturbacoes>0 &&
          isfinite(parametros->gatilhoFracaoT0) && parametros->gatilhoFracaoT0>0 && parametros->gatilhoFracaoT0<1 &&
          isfinite(parametros->reaquecimentoFracaoT0) &&
          parametros->reaquecimentoFracaoT0>parametros->gatilhoFracaoT0 && parametros->reaquecimentoFracaoT0<=1)) &&
        parametros->estagnacaoRecursoBB>=0 && isfinite(parametros->segundosPorBB) &&
        (!parametros->bbPeriodico || parametros->niveisSemMelhoraBB>0) &&
        parametros->segundosPorBB>=0 &&
        parametros->minimoAvaliacoes >= 0 && parametros->niveisParada >= 0 &&
        isfinite(parametros->alpha) &&
        parametros->alpha > 0.0 && parametros->alpha < 1.0 &&
        isfinite(parametros->gamma) &&
        parametros->gamma > 0.0 && parametros->gamma < 1.0 &&
        parametros->saMax > 0 &&
        isfinite(parametros->tempInicial) &&
        isfinite(parametros->tempFinal) &&
        parametros->tempFinal > 0.0 &&
        parametros->tempInicial > parametros->tempFinal &&
        isfinite(parametros->taxaAdaptacao) && parametros->taxaAdaptacao > 0.0 &&
        parametros->taxaAdaptacao <= 1.0 && isfinite(parametros->pesoMinimo) &&
        parametros->pesoMinimo > 0.0 && parametros->pesoMinimo <= 1.0 &&
        parametros->maxNosBB > 0 &&
        isfinite(parametros->probTroca) && parametros->probTroca>=0 &&
        isfinite(parametros->probReconstrucao) && parametros->probReconstrucao>=0 &&
        parametros->probTroca+parametros->probReconstrucao<=0.25 &&
        isfinite(parametros->fracaoMinima) && isfinite(parametros->fracaoMaxima) &&
        parametros->fracaoMinima>0 && parametros->fracaoMinima<=parametros->fracaoMaxima && parametros->fracaoMaxima<=1 &&
        isfinite(parametros->folgaElite) && parametros->folgaElite>=0 &&
        parametros->niveisSemMelhoraRetomada>0 && parametros->maxRetomadas>=0 &&
        isfinite(parametros->reaquecimento) && parametros->reaquecimento>0 && parametros->reaquecimento<=1 &&
        isfinite(parametros->limiteSegundos) && parametros->limiteSegundos>=0 &&
        parametros->mascaraMovimentosDesativados < (1u<<NUM_MOVIMENTOS)-1u;
}

/* Inicializa os pesos e contadores dos operadores. */
PesosMovimentosSA inicializarPesosMovimentosSA(void)
{
    PesosMovimentosSA estado = {0};
    for (int i = 0; i < NUM_MOVIMENTOS; i++) estado.pesos[i] = 1.0;
    return estado;
}

/* Atualiza os pesos segundo o desempenho dos operadores. */
void atualizarPesosMovimentosSA(PesosMovimentosSA *estado, const ParametrosSA *p)
{
    for (int i = 0; i < NUM_MOVIMENTOS; i++) {
        if (estado->tentativas[i] > 0) {
            double media = estado->pontos[i] / estado->tentativas[i];
            estado->pesos[i] = fmax(p->pesoMinimo,
                (1.0 - p->taxaAdaptacao) * estado->pesos[i] + p->taxaAdaptacao * media);
        }
        estado->pontos[i] = 0.0;
        estado->tentativas[i] = 0;
    }
}

/* Calibra a temperatura usando vizinhos de uma copia da solucao. */
int calculaTemperaturaInicial(const Instancia *inst, const Solucao *referencia, const ParametrosSA *parametros, double *temperatura)
{
    if (!validarParametrosSA(parametros) || inst == NULL || referencia == NULL ||
        temperatura == NULL || inst->n < 1 || inst->numDrones < 0)
        return 0;
    int nc = referencia->numMissoesCaminhao;
    int nd = referencia->numMissoesDrone;
    if (nc < 0 || nc > inst->n - 1 || nd != inst->n - 1 - nc ||
        (nc > 0 && referencia->missaoCaminhao == NULL) ||
        (nd > 0 && referencia->missaoDrone == NULL))
        return 0;

    Solucao base = {0}, candidata = {0};
    /* A alocacao usa apenas n; a instancia original permanece constante. */
    Instancia dimensoes = {.n = inst->n, .numDrones = inst->numDrones};
    alocarSolucao(&dimensoes, &base);
    alocarSolucao(&dimensoes, &candidata);
    int sucesso = 0;
    if (base.missaoCaminhao == NULL || base.missaoDrone == NULL ||
        candidata.missaoCaminhao == NULL || candidata.missaoDrone == NULL || base.prefixosDrone == NULL || candidata.prefixosDrone == NULL)
        goto finalizar;
    base.numMissoesCaminhao = nc;
    base.numMissoesDrone = nd;
    for (int i = 0; i < nc; i++)
        base.missaoCaminhao[i] = referencia->missaoCaminhao[i];
    for (int i = 0; i < nd; i++)
        base.missaoDrone[i] = referencia->missaoDrone[i];
    if (!escalonarMissoesDrone(inst, &base) || !calcularMakespan(inst, &base))
        goto finalizar;

    double inicio=relogioSA();
    double *deltas=malloc((size_t)parametros->saMax*sizeof *deltas);
    if(!deltas) goto finalizar;
    int n=0,passos=inst->n<100?2*inst->n:200;
    /* Caminhada de aquecimento em copia, sem BB nem mudancas na referencia. */
    for(int i=0;i<passos;i++) {
        if(parametros->limiteSegundos>0 && relogioSA()-inicio>=parametros->limiteSegundos) break;
        if(!proporCalibracaoSA(inst,&base,&candidata,parametros)) {free(deltas);goto finalizar;}
        if(candidata.makespan<=base.makespan || rand()%5==0) copiarSolucao(&candidata,&base);
    }
    for(int i=0;i<parametros->saMax;i++) {
        if(parametros->limiteSegundos>0 && relogioSA()-inicio>=parametros->limiteSegundos) break;
        if(!proporCalibracaoSA(inst,&base,&candidata,parametros)) {free(deltas);goto finalizar;}
        double d=candidata.makespan-base.makespan;
        if(d>0) deltas[n++]=d;
        if(d<=0 || rand()%5==0) copiarSolucao(&candidata,&base);
    }
    double t=parametros->tempInicial;
    if(n) {
        double maior=0;
        for(int i=0;i<n;i++) maior=fmax(maior,deltas[i]);
        double baixo=0,alto=-maior/log(parametros->gamma);
        for(int it=0;it<64;it++) {
            double meio=(baixo+alto)/2,media=0;
            for(int i=0;i<n;i++) media+=exp(-deltas[i]/meio);
            if(media/n<parametros->gamma) baixo=meio;else alto=meio;
        }
        t=fmax(alto,nextafter(parametros->tempFinal,INFINITY));
    }
    free(deltas);*temperatura=t;sucesso=1;

finalizar:
    liberarSolucao(&base);
    liberarSolucao(&candidata);
    return sucesso;
}

/* Os dois destinos sao previamente alocados para a mesma instancia. */
static void copiarSolucao(const Solucao *origem, Solucao *destino)
{
    memcpy(destino->missaoCaminhao, origem->missaoCaminhao,
           (size_t)origem->numMissoesCaminhao * sizeof *origem->missaoCaminhao);
    memcpy(destino->missaoDrone, origem->missaoDrone,
           (size_t)origem->numMissoesDrone * sizeof *origem->missaoDrone);
    destino->numMissoesCaminhao = origem->numMissoesCaminhao;
    destino->numMissoesDrone = origem->numMissoesDrone;
    destino->makespan = origem->makespan;
    destino->tempoCaminhao = origem->tempoCaminhao;
    destino->tempoDrones = origem->tempoDrones;
    destino->avaliacaoValida = origem->avaliacaoValida;
    destino->cronogramaValido = origem->cronogramaValido;

    if (origem->prefixosDrone && destino->prefixosDrone)
        memcpy(destino->prefixosDrone, origem->prefixosDrone,
               ((size_t)origem->numMissoesDrone + 1) * sizeof(double));
}

/* Ordena a elite por makespan crescente. */
static void ordenarEliteSA(Solucao melhores[NUM_MELHORES_SA], int quantidade)
{
    for (int i = 1; i < quantidade; i++) {
        int j = i;
        while (j > 0 && melhores[j].makespan < melhores[j - 1].makespan) {
            Solucao aux = melhores[j]; melhores[j] = melhores[j - 1]; melhores[j - 1] = aux;
            j--;
        }
    }
}

/* Conta diferencas de atribuicao dos clientes aos recursos. */
int distanciaAtribuicaoSA(const Instancia *inst,const Solucao *a,const Solucao *b)
{
    if(!inst || !a || !b || inst->n<1) return -1;
    /* Bitsets na pilha cobrem o benchmark; entradas maiores usam um buffer dinamico. */
    size_t palavras = ((size_t)inst->n + 63) / 64;
    unsigned long long local[4] = {0};
    unsigned long long *modal = palavras <= 4 ? local : calloc(palavras, sizeof *modal);
    if (!modal) return -1;
    for (int lado = 0; lado < 2; lado++) {
        const Solucao *s = lado ? b : a;
        for (int i = 0; i < s->numMissoesDrone; i++) {
            int j = s->missaoDrone[i].cliente;
            if (j <= 0 || j >= inst->n) {
                if (modal != local) free(modal);
                return -1;
            }
            modal[j / 64] ^= 1ULL << (j % 64);
        }
    }
    int distancia = 0;
    for (size_t i = 0; i < palavras; i++) {
        unsigned long long bits = modal[i];
        while (bits) { bits &= bits - 1; distancia++; }
    }
    if (modal != local) free(modal);
    return distancia;
}

/* Preserva o melhor e atribuicoes distintas dentro da folga permitida. */
int atualizarEliteDiversaSA(const Instancia *inst,const Solucao *c,Solucao melhores[NUM_MELHORES_SA],
                          int *quantidade,double folga)
{
    if(!inst || !c || !melhores || !quantidade || *quantidade<0 || *quantidade>NUM_MELHORES_SA ||
       !c->avaliacaoValida || !isfinite(c->makespan) || !isfinite(folga) || folga<0) return 0;
    int q=*quantidade,destino=q;
    if(q) {
        if(c->makespan>melhores[0].makespan+fmax(1.0,melhores[0].makespan)*folga) return 0;
        for(int i=0;i<q;i++) {
            int d=distanciaAtribuicaoSA(inst,c,&melhores[i]);
            if(d<0) return 0;
            if(!d) {
                if(c->makespan>melhores[i].makespan ||
                   (c->makespan==melhores[i].makespan &&
                    c->tempoCaminhao+c->tempoDrones>=melhores[i].tempoCaminhao+melhores[i].tempoDrones)) return 0;
                copiarSolucao(c,&melhores[i]);ordenarEliteSA(melhores,q);
                while(*quantidade>1 && melhores[*quantidade-1].makespan>
                      melhores[0].makespan+fmax(1.0,melhores[0].makespan)*folga) (*quantidade)--;
                return 1;
            }
        }
        if(c->makespan>melhores[0].makespan+fmax(1.0,melhores[0].makespan)*folga) return 0;
        if(q==NUM_MELHORES_SA) {
            /* Nunca substitui o slot zero por uma solucao pior. */
            destino=q-1;int distancia=inst->n;
            for(int i=1;i<q;i++) {
                int d=distanciaAtribuicaoSA(inst,c,&melhores[i]);
                if(d<0) return 0;
                if(d<distancia || (d==distancia && melhores[i].makespan>melhores[destino].makespan)) {distancia=d;destino=i;}
            }
            if(c->makespan>=melhores[destino].makespan) {
                int antiga=inst->n;
                for(int j=0;j<q;j++) if(j!=destino) {
                    int d=distanciaAtribuicaoSA(inst,&melhores[destino],&melhores[j]);
                    if(d<0) return 0;
                    if(d<antiga) antiga=d;
                }
                int nova=inst->n;
                for(int j=0;j<q;j++) if(j!=destino) {
                    int d=distanciaAtribuicaoSA(inst,c,&melhores[j]);
                    if(d<0) return 0;
                    if(d<nova) nova=d;
                }
                if(nova<=antiga) return 0;
            }
        }
    }
    copiarSolucao(c,&melhores[destino]);
    if(q<NUM_MELHORES_SA) (*quantidade)++;
    ordenarEliteSA(melhores,*quantidade);
    /* Ao melhorar o melhor, retira slots que ficaram fora da tolerancia. */
    while(*quantidade>1 && melhores[*quantidade-1].makespan>
          melhores[0].makespan+fmax(1.0,melhores[0].makespan)*folga) (*quantidade)--;
    return 1;
}

typedef struct EntradaBBElite {
    MissaoDrone *missoes;
    int quantidade;
    double tempo;
    unsigned long long maxNos;
    ResultadoBB resultado;
} EntradaBBElite;

typedef struct HistoricoBBElite {
    EntradaBBElite *entradas;
    size_t quantidade, capacidade;
} HistoricoBBElite;

static void liberarHistoricoBBElite(HistoricoBBElite *h)
{
    for(size_t i=0;i<h->quantidade;i++) free(h->entradas[i].missoes);
    free(h->entradas);
}

/* O subproblema fixa a ordem dos clientes; quantidades e horarios sao otimizados. */
static size_t localizarBBElite(const HistoricoBBElite *h, const Solucao *s)
{
    for(size_t i=0;i<h->quantidade;i++) {
        const EntradaBBElite *e=&h->entradas[i];
        if(e->quantidade!=s->numMissoesDrone) continue;
        int j=0;
        while(j<e->quantidade && e->missoes[j].cliente==s->missaoDrone[j].cliente) j++;
        if(j==e->quantidade) return i;
    }
    return h->quantidade;
}

static bool repetirBBElite(const EntradaBBElite *e,const Solucao *s,unsigned long long maxNos)
{
    if(e->resultado.motivo==BB_OTIMO || e->tempo<=s->tempoCaminhao) return false;
    if(e->resultado.motivo==BB_META_ATINGIDA) return true;
    return e->maxNos!=0 && (maxNos==0 || maxNos>e->maxNos);
}

static int guardarBBElite(HistoricoBBElite *h,size_t indice,const Solucao *s,
                          unsigned long long maxNos,ResultadoBB resultado)
{
    if(indice==h->quantidade) {
        if(h->quantidade==h->capacidade) {
            size_t nova=h->capacidade?2*h->capacidade:16;
            void *p=realloc(h->entradas,nova*sizeof *h->entradas);
            if(!p) return 0;
            h->entradas=p;h->capacidade=nova;
        }
        MissaoDrone *missoes=malloc((size_t)(s->numMissoesDrone?s->numMissoesDrone:1)*sizeof *missoes);
        if(!missoes) return 0;
        h->entradas[indice]=(EntradaBBElite){.missoes=missoes,.quantidade=s->numMissoesDrone};
        h->quantidade++;
    }
    EntradaBBElite *e=&h->entradas[indice];
    memcpy(e->missoes,s->missaoDrone,(size_t)s->numMissoesDrone*sizeof *e->missoes);
    e->tempo=s->tempoDrones;e->maxNos=maxNos;e->resultado=resultado;
    return 1;
}

/* Sorteia uma elite elegivel, aplica o cronograma conhecido ou busca com B&B. */
static int refinarElitePeriodicoSA(const Instancia *inst,Solucao melhores[NUM_MELHORES_SA],
    int *quantidade,unsigned long long maxNos,double prazo,double folga,
    HistoricoBBElite *h,EstatisticasSA *estat)
{
    int elegiveis[NUM_MELHORES_SA],total=0;
    for(int i=0;i<*quantidade;i++) {
        Solucao *s=&melhores[i];
        if(s->tempoDrones<=s->tempoCaminhao+1e-9) continue;
        size_t indice=localizarBBElite(h,s);
        if(indice==h->quantidade || h->entradas[indice].tempo<s->tempoDrones-1e-9 ||
           repetirBBElite(&h->entradas[indice],s,maxNos)) elegiveis[total++]=i;
    }
    if(!total) return 1;
    int escolhido=elegiveis[rand()%total];
    Solucao refinada={0};Instancia dimensoes={.n=inst->n,.numDrones=inst->numDrones};
    alocarSolucao(&dimensoes,&refinada);
    int ok=0;
    if(!refinada.missaoCaminhao || !refinada.missaoDrone || !refinada.prefixosDrone) goto fim;
    copiarSolucao(&melhores[escolhido],&refinada);
    size_t indice=localizarBBElite(h,&refinada);
    bool executar=indice==h->quantidade || repetirBBElite(&h->entradas[indice],&refinada,maxNos);
    if(indice<h->quantidade) {
        EntradaBBElite *e=&h->entradas[indice];
        if(e->tempo<refinada.tempoDrones-1e-9) {
            memcpy(refinada.missaoDrone,e->missoes,(size_t)e->quantidade*sizeof *e->missoes);
            if(!escalonarMissoesDrone(inst,&refinada) || !calcularMakespan(inst,&refinada)) goto fim;
        }
        estat->reutilizacoesBBElite++;
    }
    if(executar && (prazo<=0 || relogioSA()<prazo)) {
        double inicio=relogioSA();ResultadoBB resultado={0};
        double tempo=escalonarMissoesDroneBBPrazo(inst,refinada.missaoDrone,
            refinada.numMissoesDrone,maxNos,refinada.tempoCaminhao,prazo,&resultado);
        estat->chamadasBBElite++;estat->nosBBElite+=resultado.nos;
        estat->segundosBBElite+=relogioSA()-inicio;
        if(resultado.motivo>=0 && resultado.motivo<5) estat->motivosBBElite[resultado.motivo]++;
        estat->podadosBBElite+=resultado.podados;
        if(!isfinite(tempo) || resultado.motivo==BB_ERRO ||
           !escalonarMissoesDrone(inst,&refinada) || !calcularMakespan(inst,&refinada)) goto fim;
        if(!guardarBBElite(h,indice,&refinada,maxNos,resultado)) goto fim;
    }
    double antes=melhores[escolhido].makespan,global=melhores[0].makespan;
    if(refinada.makespan<antes-1e-9) estat->melhoriasBBElite++;
    atualizarEliteDiversaSA(inst,&refinada,melhores,quantidade,folga);
    if(melhores[0].makespan<global-1e-9) estat->melhoriasGlobaisBBElite++;
    ok=1;
fim:
    liberarSolucao(&refinada);
    return ok;
}

/* Refina somente o melhor cronograma, sem historico nem escolha de outra elite. */
static int refinarMelhorSA(const Instancia *inst, Solucao *melhor, unsigned long long maxNos,
                          EstatisticasSA *estat)
{
    if (melhor->tempoDrones <= melhor->tempoCaminhao) return 1;
    double inicio=relogioSA();estat->chamadasBBFinalDrone++;
    Solucao refinada = {0};
    Instancia dimensoes = {.n=inst->n, .numDrones=inst->numDrones};
    alocarSolucao(&dimensoes, &refinada);
    int ok = 0;
    if (!refinada.missaoCaminhao || !refinada.missaoDrone || !refinada.prefixosDrone) goto finalizar;
    copiarSolucao(melhor, &refinada);
    ResultadoBB resultado;
    double tempo = escalonarMissoesDroneBBMeta(inst, refinada.missaoDrone,
        refinada.numMissoesDrone, maxNos, refinada.tempoCaminhao, &resultado);
    estat->nosBBFinalDrone+=resultado.nos;
    if (!isfinite(tempo) || resultado.motivo == BB_ERRO ||
        !escalonarMissoesDrone(inst, &refinada) || !calcularMakespan(inst, &refinada)) goto finalizar;
    if (refinada.makespan < melhor->makespan) {
        copiarSolucao(&refinada, melhor);estat->melhoriasBBFinalDrone++;
    }
    ok = 1;
finalizar:
    liberarSolucao(&refinada);
    estat->segundosBBFinalDrone+=relogioSA()-inicio;
    return ok;
}

/* Verifica se a solucao admite algum operador de vizinhanca. */
static int existeMovimento(const Instancia *inst, const Solucao *solucao)
{
    if (solucao->numMissoesCaminhao >= 2 || solucao->numMissoesDrone > 0)
        return 1;
    if (solucao->numMissoesCaminhao == 0 || inst->clientes == NULL ||
        inst->tempoDrone == NULL)
        return 0;
    int cliente = solucao->missaoCaminhao[0].n;
    int k = inst->clientes[cliente].minDrones;
    return inst->clientes[cliente].elegivelDrone && k >= 1 &&
        k <= inst->numDrones && inst->tempoDrone[cliente] != NULL &&
        isfinite(inst->tempoDrone[cliente][k]) && inst->tempoDrone[cliente][k] >= 0.0;
}

/* Executa a busca com aceitacao probabilistica e devolve o melhor viavel. */
int simulatedAnnealing(const Instancia *inst, Solucao *solucao, const ParametrosSA *parametros){

    if (!validarParametrosSA(parametros) || inst == NULL || solucao == NULL || inst->n < 1 || inst->numDrones < 0 || solucao->missaoCaminhao == NULL || solucao->missaoDrone == NULL)
        return 0;

    int nc = solucao->numMissoesCaminhao, nd = solucao->numMissoesDrone;
    double inicioBusca=relogioSA();
    EstatisticasSA local={0};
    EstatisticasSA *estat=parametros->estatisticas?parametros->estatisticas:&local;
    *estat=(EstatisticasSA){.temperaturaInicial=parametros->tempInicial};
    
    if (nc < 0 || nc > inst->n - 1 || nd != inst->n - 1 - nc)
        return 0;

    /* Atual, candidata e quatro melhores com buffers independentes. */
    Solucao atual = {0}, candidata = {0}, auxiliarPerturbacao = {0};
    Solucao melhores[NUM_MELHORES_SA] = {0};
    int quantidadeMelhores = 0;
    HistoricoBBElite historicoBB={0};
    unsigned long long alternadorBlocoRegret=0;
    
    Instancia dimensoes = {.n = inst->n, .numDrones = inst->numDrones};
    
    alocarSolucao(&dimensoes, &atual);

    alocarSolucao(&dimensoes, &candidata);
    if(parametros->perturbacaoCaminhao==4) alocarSolucao(&dimensoes,&auxiliarPerturbacao);
    
    for (int i = 0; i < NUM_MELHORES_SA; i++)
        alocarSolucao(&dimensoes, &melhores[i]);
    
    int sucesso = 0;
    if(parametros->perturbacaoCaminhao==4 && (!auxiliarPerturbacao.missaoCaminhao ||
       !auxiliarPerturbacao.missaoDrone || !auxiliarPerturbacao.prefixosDrone)) goto finalizar;
    
    if (atual.missaoCaminhao == NULL || atual.missaoDrone == NULL || candidata.missaoCaminhao == NULL || candidata.missaoDrone == NULL || atual.prefixosDrone == NULL || candidata.prefixosDrone == NULL){
        goto finalizar;
    }
    for (int i = 0; i < NUM_MELHORES_SA; i++)
        if (melhores[i].missaoCaminhao == NULL || melhores[i].missaoDrone == NULL ||
            melhores[i].prefixosDrone == NULL) goto finalizar;
    copiarSolucao(solucao, &atual);
    
    if (!escalonarMissoesDrone(inst, &atual) || !calcularMakespan(inst, &atual)){
        goto finalizar;
    }
    atualizarEliteDiversaSA(inst,&atual,melhores,&quantidadeMelhores,parametros->folgaElite);
    estat->melhorRegistrado=melhores[0].makespan;
    const bool observar=parametros->observarMovimento!=NULL;
    
    double temperatura = parametros->tempInicial;
    PesosMovimentosSA pesos = inicializarPesosMovimentosSA();
    int niveisSemMelhora = 0;
    int niveisSemMelhoraBB = 0;
    int estagnacaoRetomada=0;
    int semMelhoraCaminhao=0,semMelhoraDrone=0;
    int estagnacaoPerturbacao=0,nivelObservado=0;
    double pesoReparoGreedy=1.0,pesoReparoRegret2=1.0;
    if(parametros->observarNivel) {
        RegistroNivelSA r={0,temperatura,melhores[0].makespan,atual.makespan,0,0};
        parametros->observarNivel(&r,parametros->contextoObservador);
    }
    //enquanto a temperatura for maior do que a final e existir movimento
    while (temperatura > parametros->tempFinal && existeMovimento(inst, &atual)) {
        if(parametros->limiteSegundos>0 && relogioSA()-inicioBusca>=parametros->limiteSegundos) {
            estat->terminouPorTempo=true;break;
        }
        double melhorInicioNivel = melhores[0].makespan;
        
        //Dentro do SAmax
        for (int iteracao = 0; iteracao < parametros->saMax; iteracao++) {
            if(parametros->limiteSegundos>0 && relogioSA()-inicioBusca>=parametros->limiteSegundos) {
                estat->terminouPorTempo=true;break;
            }
            if(parametros->maxAvaliacoes && estat->avaliacoes>=parametros->maxAvaliacoes) {
                estat->terminouPorAvaliacoes=true;break;
            }
            
            double antesCaminhao=atual.tempoCaminhao,antesDrone=atual.tempoDrones;
            //Aqui eu gero vizinho, escalono essa mudança e calculo o makespan
            TipoMovimento movimento;
            const double *pesosUsados=parametros->pesosAdaptativos?pesos.pesos:NULL;
            double pesosMascarados[NUM_MOVIMENTOS];
            if(parametros->mascaraMovimentosDesativados) {
                /* Operadores desativados recebem peso zero; os demais mantem o peso. */
                for(int t=0;t<NUM_MOVIMENTOS;t++)
                    pesosMascarados[t]=(parametros->mascaraMovimentosDesativados&(1u<<t))?0.0:
                        (parametros->pesosAdaptativos?pesos.pesos[t]:1.0);
                pesosUsados=pesosMascarados;
            }
            double inicioMovimento=observar?relogioSA():0.0;
            if (!gerarVizinhoAvaliadoConfigurado(inst,&atual,&candidata,
                    pesosUsados,&movimento,parametros->movimentosGrupo))
                goto finalizar;
            double custoMovimento=observar?relogioSA()-inicioMovimento:0.0;
            estat->avaliacoes++;estat->iteracoes++;
            double delta = candidata.makespan - atual.makespan;
            
            int aceitar = delta <= 0.0;
            
            if (!aceitar) {
                double sorteio = (double)rand() / ((double)RAND_MAX + 1.0);
                aceitar = sorteio < exp(-delta / temperatura);
            }
            if (parametros->pesosAdaptativos) {
                pesos.tentativas[movimento]++;
                if (aceitar && candidata.makespan < melhores[0].makespan)
                    pesos.pontos[movimento] += 5.0;
                else if (delta < 0.0)
                    pesos.pontos[movimento] += 3.0;
                else if (aceitar && delta > 0.0)
                    pesos.pontos[movimento] += 1.0;
            }
            /* Guarda candidatas boas mesmo quando o SA rejeita a transicao. */
            double melhorAntesMovimento=melhores[0].makespan;
            atualizarEliteDiversaSA(inst,&candidata,melhores,&quantidadeMelhores,parametros->folgaElite);
            registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
            estat->aceitos+=aceitar!=0;
            estat->melhorasAtual+=aceitar && delta<0.0;
            estat->pioresAceitos+=aceitar && delta>0.0;
            if(observar) {
                int transferidos=abs(candidata.numMissoesCaminhao-atual.numMissoesCaminhao);
                notificarMovimentoSA(parametros,(int)movimento,transferidos,aceitar!=0,
                    aceitar && delta<0.0,melhores[0].makespan<melhorAntesMovimento-1e-9,true,
                    delta,candidata.makespan,melhores[0].makespan,temperatura,custoMovimento,
                    estat->avaliacoes);
            }
            if (aceitar) {
                /* Troca apenas a propriedade dos buffers internos, sem copia rasa
                 * entre a solucao do chamador e as solucoes de trabalho. */
                Solucao auxiliar = atual;
                atual = candidata;
                candidata = auxiliar;
            }
            if(parametros->estagnacaoRecursoBB>0) {
                semMelhoraCaminhao=atual.tempoCaminhao<antesCaminhao-1e-9?0:semMelhoraCaminhao+1;
                semMelhoraDrone=atual.tempoDrones<antesDrone-1e-9?0:semMelhoraDrone+1;
                for(int recurso=0;recurso<2;recurso++) {
                    int *contador=recurso?&semMelhoraDrone:&semMelhoraCaminhao;
                    if(*contador<parametros->estagnacaoRecursoBB) continue;
                    *contador=0;
                    if(!recurso && parametros->apenasGargaloBBCaminhao &&
                       atual.tempoCaminhao<=atual.tempoDrones+1e-9) {
                        estat->bloqueiosBBCaminhao++;continue;
                    }
                    double inicioBB=relogioSA(),prazo=0;
                    if(parametros->limiteSegundos>0) prazo=inicioBusca+parametros->limiteSegundos;
                    if(prazo>0 && inicioBB>=prazo) break;
                    if(parametros->segundosPorBB>0) {
                        double fim=inicioBB+parametros->segundosPorBB;
                        prazo=prazo>0?fmin(prazo,fim):fim;
                    }
                    ResultadoBB r={0};
                    double antes=recurso?atual.tempoDrones:atual.tempoCaminhao;
                    double antesMakespanBB=atual.makespan,melhorAntesBB=melhores[0].makespan;
                    if(recurso) {
                        double t=escalonarMissoesDroneBBPrazo(inst,atual.missaoDrone,
                            atual.numMissoesDrone,parametros->maxNosBB,-1,prazo,&r);
                        if(!isfinite(t) || r.motivo==BB_ERRO ||
                           !escalonarMissoesDrone(inst,&atual) || !calcularMakespan(inst,&atual)) goto finalizar;
                        estat->chamadasBBDrone++;estat->nosBBDrone+=r.nos;
                        estat->melhoriasBBDrone+=atual.tempoDrones<antes-1e-9;
                        estat->segundosBBDrone+=relogioSA()-inicioBB;
                    } else {
                        if(!otimizarCaminhaoBB(inst,&atual,parametros->maxNosBB,prazo,&r)) goto finalizar;
                        estat->chamadasBBCaminhao++;estat->nosBBCaminhao+=r.nos;
                        estat->melhoriasBBCaminhao+=atual.tempoCaminhao<antes-1e-9;
                        estat->segundosBBCaminhao+=relogioSA()-inicioBB;
                    }
                    atualizarEliteDiversaSA(inst,&atual,melhores,&quantidadeMelhores,parametros->folgaElite);
                    registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
                    if(observar) notificarMovimentoSA(parametros,MOVIMENTO_BB_RECURSO_SA,0,true,
                        atual.makespan<antesMakespanBB-1e-9,melhores[0].makespan<melhorAntesBB-1e-9,
                        atual.makespan!=antesMakespanBB,atual.makespan-antesMakespanBB,atual.makespan,
                        melhores[0].makespan,temperatura,relogioSA()-inicioBB,estat->avaliacoes);
                }
            }
        }
        if(estat->terminouPorAvaliacoes) break;

        if(estat->terminouPorTempo || (parametros->limiteSegundos>0 && relogioSA()-inicioBusca>=parametros->limiteSegundos)) {
            estat->terminouPorTempo=true;break;
        }

        /* Apos cinco niveis estagnados, tenta um unico movimento composto. */
        if (niveisSemMelhora >= 5 &&
            (parametros->trocasSimultaneas || parametros->reconstrucaoParcial)) {
            int troca = parametros->trocasSimultaneas &&
                        (!parametros->reconstrucaoParcial || rand() % 2 == 0);
            double inicioMacro=observar?relogioSA():0.0;
            int ok = troca ? trocarRecursosCV(inst, &atual, &candidata) :
                reconstruirParcialCV(inst, &atual, &candidata,
                                     parametros->fracaoMinima, parametros->fracaoMaxima);
            if (!ok) goto finalizar;
            estat->avaliacoes++;
            estat->trocas += troca;
            estat->reconstrucoes += !troca;
            double delta = candidata.makespan - atual.makespan;
            int aceitar = delta <= 0 || (double)rand() / ((double)RAND_MAX + 1) < exp(-delta / temperatura);
            estat->melhoriasMacro += aceitar && candidata.makespan < melhores[0].makespan;
            double melhorAntesMacro=melhores[0].makespan;
            atualizarEliteDiversaSA(inst, &candidata, melhores, &quantidadeMelhores, parametros->folgaElite);
            registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
            if(observar) notificarMovimentoSA(parametros,troca?MOVIMENTO_MACRO_TROCA_SA:
                MOVIMENTO_MACRO_RECONSTRUCAO_SA,abs(candidata.numMissoesCaminhao-atual.numMissoesCaminhao),
                aceitar!=0,aceitar && delta<0,melhores[0].makespan<melhorAntesMacro-1e-9,
                distanciaAtribuicaoSA(inst,&candidata,&atual)!=0 ||
                fabs(candidata.makespan-atual.makespan)>1e-9,
                delta,candidata.makespan,melhores[0].makespan,temperatura,relogioSA()-inicioMacro,
                estat->avaliacoes);
            if (aceitar) {
                estat->trocasAceitas += troca;
                estat->reconstrucoesAceitas += !troca;
                Solucao aux = atual; atual = candidata; candidata = aux;
            }
        }
        if (melhores[0].makespan < melhorInicioNivel) {
            niveisSemMelhora = 0;
            niveisSemMelhoraBB = 0;
        } else {
            niveisSemMelhora++;
            niveisSemMelhoraBB++;
        }
        if(parametros->bbPeriodico && niveisSemMelhoraBB>=parametros->niveisSemMelhoraBB &&
           (parametros->limiteSegundos<=0 || relogioSA()-inicioBusca<parametros->limiteSegundos)) {
            double antes=melhores[0].makespan;
            double prazo=parametros->limiteSegundos>0?inicioBusca+parametros->limiteSegundos:0;
            estat->gatilhosBBElite++;
            double inicioElite=observar?relogioSA():0.0;
            unsigned long long chamadasAntes=estat->chamadasBBElite;
            if(!refinarElitePeriodicoSA(inst,melhores,&quantidadeMelhores,parametros->maxNosBB,
                prazo,parametros->folgaElite,&historicoBB,estat)) goto finalizar;
            registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
            if(observar) notificarMovimentoSA(parametros,MOVIMENTO_BB_ELITE_SA,0,
                melhores[0].makespan<antes-1e-9,melhores[0].makespan<antes-1e-9,
                melhores[0].makespan<antes-1e-9,estat->chamadasBBElite>chamadasAntes,
                melhores[0].makespan-antes,melhores[0].makespan,melhores[0].makespan,temperatura,
                relogioSA()-inicioElite,estat->avaliacoes);
            if(melhores[0].makespan<antes-1e-9) {
                copiarSolucao(&melhores[0],&atual);
                niveisSemMelhora=0;
            }
            niveisSemMelhoraBB=0;
        }
        if(parametros->limiteSegundos>0 && relogioSA()-inicioBusca>=parametros->limiteSegundos) {
            estat->terminouPorTempo=true;break;
        }
        if(melhores[0].makespan<melhorInicioNivel) estagnacaoRetomada=0;
        else estagnacaoRetomada++;
        if(melhores[0].makespan<melhorInicioNivel) estagnacaoPerturbacao=0;
        else estagnacaoPerturbacao++;
        bool perturbou=false;
        if(parametros->perturbacaoCaminhao &&
           estat->tentativasPerturbacao<(unsigned long long)parametros->maxPerturbacoes &&
           estagnacaoPerturbacao>=parametros->niveisPerturbacao &&
           temperatura<=parametros->tempInicial*parametros->gatilhoFracaoT0 &&
           (parametros->perturbacaoCaminhao==9?
            melhores[0].tempoDrones>=melhores[0].tempoCaminhao-1e-9 && melhores[0].numMissoesDrone>=2:
            (parametros->perturbacaoCaminhao>=7 || melhores[0].tempoCaminhao>melhores[0].tempoDrones+1e-9)) &&
           (parametros->perturbacaoCaminhao>=7?inst->n>1:
            melhores[0].numMissoesCaminhao>=(parametros->perturbacaoCaminhao>=3?2:8))) {
            double inicio=relogioSA();estat->tentativasPerturbacao++;
            estagnacaoPerturbacao=0;
            int modoPerturbacao=parametros->perturbacaoCaminhao;
            if(modoPerturbacao==10) {
                double sorteio=(double)rand()/((double)RAND_MAX+1.0);
                modoPerturbacao=sorteio < pesoReparoGreedy/(pesoReparoGreedy+pesoReparoRegret2)?7:8;
                if(modoPerturbacao==7) estat->escolhasReparoGreedy++;
                else estat->escolhasReparoRegret2++;
            }
            if(modoPerturbacao==12) {
                bool blocoAplicavel=melhores[0].tempoDrones>=melhores[0].tempoCaminhao-1e-9 &&
                    melhores[0].numMissoesDrone>=2;
                modoPerturbacao=blocoAplicavel && alternadorBlocoRegret%2==1?9:8;
                alternadorBlocoRegret++;
                if(modoPerturbacao==9) estat->escolhasBlocoCriticoAlternado++;
                else estat->escolhasRegret2Alternado++;
            }
            double melhorAntesReparo=melhores[0].makespan;
            double prazo=inicio+parametros->segundosTrocaRecursos;
            if(parametros->limiteSegundos>0) prazo=fmin(prazo,inicioBusca+parametros->limiteSegundos);
            /* Ate tres cortes diferentes para evitar um kick imediatamente anulado. */
            for(int tentativa=0;tentativa<3;tentativa++) {
                ResultadoPerturbacaoRecursos r={0};ResultadoRegretCV rr={0};bool combinou=false;
                if(parametros->perturbacaoCaminhao>=7) {
                    if(relogioSA()>=prazo) break;
                    int ok=modoPerturbacao==9?
                        perturbarBlocoDroneCV(inst,&melhores[0],&candidata,prazo,&rr):
                        modoPerturbacao==11?
                        reconstruirParcialRegretExpandidoCV(inst,&melhores[0],&candidata,
                        parametros->fracaoMinima,parametros->fracaoMaxima,prazo,&rr):
                        reconstruirParcialRegretCV(inst,&melhores[0],&candidata,
                        parametros->fracaoMinima,parametros->fracaoMaxima,
                        modoPerturbacao==8,prazo,&rr);
                    if(!ok) goto finalizar;
                    if(modoPerturbacao==9 && !rr.interrompida) {
                        estat->melhoriasDiretasBlocoDrone+=candidata.tempoDrones<melhores[0].tempoDrones-1e-9;
                        estat->melhoriasMakespanBlocoDrone+=candidata.makespan<melhores[0].makespan-1e-9;
                    }
                    estat->chamadasReparoRegret++;estat->avaliacoesReparoRegret+=rr.avaliacoes;
                    estat->removidosRegretCaminhao+=rr.removidosCaminhao;
                    estat->removidosRegretDrones+=rr.removidosDrones;
                    estat->reparosRegretInterrompidos+=rr.interrompida;
                    if(!rr.mudou) continue;
                } else if(parametros->perturbacaoCaminhao>=3) {
                    if(relogioSA()>=prazo) break;
                    int ok=parametros->perturbacaoCaminhao>=5?
                        perturbarCaminhaoParaDronesCV(inst,&melhores[0],&candidata,prazo,&r):
                        perturbarRecursosCV(inst,&melhores[0],&candidata,prazo,&r);
                    if(!ok) goto finalizar;
                    estat->avaliacoesReparoRecursos+=r.avaliacoesInsercao;
                    estat->reparosInterrompidos+=r.interrompida;
                    if(!r.mudou) continue;
                    if(parametros->perturbacaoCaminhao>=5 && r.paraCaminhao!=0) goto finalizar;
                    if(parametros->perturbacaoCaminhao==6) {
                        double inicioBB=relogioSA();if(inicioBB>=prazo) break;
                        double prazoBB=parametros->segundosPorBB>0?
                            fmin(prazo,inicioBB+parametros->segundosPorBB):prazo;
                        ResultadoBB bb;
                        double antesDrone=candidata.tempoDrones,antesMakespan=candidata.makespan;
                        double t=escalonarMissoesDroneBBPrazo(inst,candidata.missaoDrone,
                            candidata.numMissoesDrone,parametros->maxNosBB,candidata.tempoCaminhao,prazoBB,&bb);
                        if(!isfinite(t) || bb.motivo==BB_ERRO ||
                           !escalonarMissoesDrone(inst,&candidata) || !calcularMakespan(inst,&candidata)) goto finalizar;
                        estat->chamadasBBAposPerturbacao++;estat->nosBBAposPerturbacao+=bb.nos;
                        estat->melhoriasDroneBBAposPerturbacao+=candidata.tempoDrones<antesDrone-1e-9;
                        estat->melhoriasMakespanBBAposPerturbacao+=candidata.makespan<antesMakespan-1e-9;
                        estat->segundosBBAposPerturbacao+=relogioSA()-inicioBB;
                    }
                    if(parametros->perturbacaoCaminhao==4 && candidata.numMissoesCaminhao>=8) {
                        if(!perturbarDoubleBridgeCV(inst,&candidata,&auxiliarPerturbacao)) goto finalizar;
                        copiarSolucao(&auxiliarPerturbacao,&candidata);combinou=true;
                    }
                } else if(!perturbarDoubleBridgeCV(inst,&melhores[0],&candidata)) goto finalizar;
                bool mudou=parametros->perturbacaoCaminhao>=7?rr.mudou:parametros->perturbacaoCaminhao>=3?
                    distanciaAtribuicaoSA(inst,&candidata,&melhores[0])>0:
                    memcmp(candidata.missaoCaminhao,melhores[0].missaoCaminhao,
                           (size_t)candidata.numMissoesCaminhao*sizeof(Missao))!=0;
                if(candidata.makespan<=melhores[0].makespan*(1+parametros->folgaElite)+1e-9 &&
                   mudou) {
                    copiarSolucao(&candidata,&atual);perturbou=true;
                    if(parametros->perturbacaoCaminhao>=7) {
                        estat->kicksReconstrucao++;estat->clientesParaDrones+=rr.paraDrones;
                        estat->clientesParaCaminhao+=rr.paraCaminhao;
                        estat->perturbacoesRecursos+=(rr.paraDrones+rr.paraCaminhao)>0;
                    } else if(parametros->perturbacaoCaminhao>=3) {
                        estat->perturbacoesRecursos++;estat->clientesParaDrones+=r.paraDrones;
                        estat->clientesParaCaminhao+=r.paraCaminhao;
                        estat->combinacoesDoubleBridge+=combinou;
                        if(r.paraDrones>estat->maiorGrupoTransferido) estat->maiorGrupoTransferido=r.paraDrones;
                    }
                    estat->perturbacoesCaminhao++;break;
                }
            }
            if(perturbou) {
                atualizarEliteDiversaSA(inst,&atual,melhores,&quantidadeMelhores,parametros->folgaElite);
                registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
                if(melhores[0].makespan<melhorInicioNivel) {
                    niveisSemMelhora=0;estagnacaoRetomada=0;estagnacaoPerturbacao=0;
                }
                if(parametros->perturbacaoCaminhao==2) {
                    temperatura=fmax(temperatura,parametros->tempInicial*parametros->reaquecimentoFracaoT0);
                    estat->reaquecimentosPerturbacao++;
                }
            }
            if(parametros->perturbacaoCaminhao==10) {
                double recompensa=melhores[0].makespan<melhorAntesReparo-1e-9?5.0:perturbou?1.0:0.0;
                double *peso=modoPerturbacao==7?&pesoReparoGreedy:&pesoReparoRegret2;
                *peso=fmax(0.1,0.8*(*peso)+0.2*recompensa);
                if(recompensa>0) {
                    if(modoPerturbacao==7) estat->recompensasReparoGreedy++;
                    else estat->recompensasReparoRegret2++;
                }
            }
            estat->segundosPerturbacao+=relogioSA()-inicio;
            if(observar) notificarMovimentoSA(parametros,MOVIMENTO_PERTURBACAO_SA,0,perturbou,
                perturbou && atual.makespan<melhorAntesReparo-1e-9,
                melhores[0].makespan<melhorAntesReparo-1e-9,perturbou,
                perturbou?atual.makespan-melhorAntesReparo:NAN,perturbou?atual.makespan:NAN,
                melhores[0].makespan,temperatura,relogioSA()-inicio,estat->avaliacoes);
        }
        if(estagnacaoRetomada>=parametros->niveisSemMelhoraRetomada &&
           estat->retomadas<(unsigned long long)parametros->maxRetomadas && !perturbou) {
            int opcoes[NUM_MELHORES_SA],q=0;
            for(int i=0;i<quantidadeMelhores;i++)
                if(distanciaAtribuicaoSA(inst,&atual,&melhores[i])>0) opcoes[q++]=i;
            int escolhido=q?opcoes[rand()%q]:rand()%quantidadeMelhores;
            if(distanciaAtribuicaoSA(inst,&atual,&melhores[escolhido])>0) estat->retomadasDeOutraAtribuicao++;
            copiarSolucao(&melhores[escolhido],&atual);
            temperatura=fmax(temperatura,parametros->tempInicial*parametros->reaquecimento);
            estat->retomadas++;estagnacaoRetomada=0;
        }
        if (parametros->niveisParada > 0 &&
            niveisSemMelhora >= parametros->niveisParada &&
            estat->avaliacoes >= (unsigned long long)parametros->minimoAvaliacoes) {
            estat->terminouPorEstagnacao = true;
            break;
        }
        if (parametros->pesosAdaptativos) atualizarPesosMovimentosSA(&pesos, parametros);
        double proxima = temperatura * parametros->alpha;
        
        if (proxima >= temperatura)
            goto finalizar;
        
        temperatura = parametros->limiteSegundos>0?fmax(parametros->tempFinal,proxima):proxima;
        estat->niveis++;
        if(parametros->observarNivel) {
            RegistroNivelSA r={++nivelObservado,temperatura,melhores[0].makespan,
                              atual.makespan,estat->avaliacoes,estat->perturbacoesCaminhao};
            parametros->observarNivel(&r,parametros->contextoObservador);
        }
    }
    /* Uma chamada opcional ao B&B, exclusivamente no melhor e apos terminar o SA. */
    if (parametros->refinoFinalBB &&
        (parametros->limiteSegundos <= 0 || relogioSA()-inicioBusca < parametros->limiteSegundos)) {
        if (!refinarMelhorSA(inst, &melhores[0], parametros->maxNosBB,estat)) goto finalizar;
        registrarMelhorSA(parametros,estat,&melhores[0],inicioBusca,temperatura);
    }
    /* Uma verificacao completa ao final tambem elimina deriva numerica dos deltas. */
    if (!calcularMakespan(inst, &melhores[0])) goto finalizar;
    if(parametros->observarNivel) {
        RegistroNivelSA r={++nivelObservado,temperatura,melhores[0].makespan,
                          atual.makespan,estat->avaliacoes,estat->perturbacoesCaminhao};
        parametros->observarNivel(&r,parametros->contextoObservador);
    }
    copiarSolucao(&melhores[0], solucao);
    estat->makespanAtualFinal=atual.makespan;
    estat->temperaturaFinal=temperatura;
    estat->atribuicoesElite=quantidadeMelhores;
    sucesso = 1;

finalizar:
    liberarHistoricoBBElite(&historicoBB);
    liberarSolucao(&atual);
    liberarSolucao(&candidata);
    liberarSolucao(&auxiliarPerturbacao);
    for (int i = 0; i < NUM_MELHORES_SA; i++) liberarSolucao(&melhores[i]);
    estat->segundosBusca=relogioSA()-inicioBusca;
    return sucesso;
}

/* Compartilha o prazo entre calibracao da temperatura e busca. */
int resolverComCalibracaoSA(const Instancia *inst,Solucao *s,const ParametrosSA *p,double *temperatura)
{
    if(!validarParametrosSA(p) || !temperatura) return 0;
    double inicio=relogioSA();ParametrosSA busca=*p;
    if(!calculaTemperaturaInicial(inst,s,p,temperatura)) return 0;
    double gasto=relogioSA()-inicio;
    busca.tempInicial=*temperatura;
    if(p->limiteSegundos>0) {
        double restante=p->limiteSegundos-gasto;
        if(restante<=0) {
            if(p->estatisticas) *p->estatisticas=(EstatisticasSA){.segundosCalibracao=gasto,
                .temperaturaInicial=*temperatura,.terminouPorTempo=true};
            return escalonarMissoesDrone(inst,s)&&calcularMakespan(inst,s);
        }
        busca.limiteSegundos=restante;
    }
    int ok=simulatedAnnealing(inst,s,&busca);
    if(p->estatisticas) p->estatisticas->segundosCalibracao=gasto;
    return ok;
}
