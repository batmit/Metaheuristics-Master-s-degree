#include <stdio.h>
#include "cv.h"
#include "SA.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

static int alocarMatrizCaminhao(Instancia *inst);
static void alocarTempoDrone(Instancia *inst);

typedef struct BuscaCaminhaoBB {
    const Instancia *inst;
    int n, *clientes, *caminho, *melhor, *restantes, *pai, *grau, *opcoes;
    bool *usado, *arvore;
    double *pi, *chave, ub, prazo, lbRaiz;
    unsigned long long nos, maxNos;
    MotivoTerminoBB parada;
    /* Instrumentacao: nao participa das decisoes da busca. */
    unsigned long long podados, atualizacoes;
    double inicio, momentoMelhor;
} BuscaCaminhaoBB;

/* Relaxacao do caminho residual: MST(U) + conexoes distintas de v e 0.
 * Penalidades apenas em U; todo caminho completo tem grau dois em U.
 * Cada iteracao e um LB valido, mesmo sem convergencia dos subgradientes. */
static double boundCaminhaoBB(BuscaCaminhaoBB *b, int v, double g)
{
    int q=0;
    for(int i=0;i<b->n;i++) if(!b->usado[i]) b->restantes[q++]=b->clientes[i];
    double **c=b->inst->tempoCaminhao;
    if(q==0) return g+c[v][0];
    if(q==1) return g+c[v][b->restantes[0]]+c[b->restantes[0]][0];
    for(int i=0;i<q;i++) b->pi[i]=0;
    double melhor=-INFINITY;
    for(int passo=0;passo<8;passo++) {
        for(int i=0;i<q;i++) {
            b->chave[i]=INFINITY;b->arvore[i]=false;b->grau[i]=0;b->pai[i]=-1;
        }
        b->chave[0]=0;
        double valor=0;
        for(int k=0;k<q;k++) {
            int a=-1;
            for(int i=0;i<q;i++) if(!b->arvore[i] && (a<0 || b->chave[i]<b->chave[a])) a=i;
            b->arvore[a]=true;valor+=b->chave[a];
            if(b->pai[a]>=0) {b->grau[a]++;b->grau[b->pai[a]]++;}
            for(int j=0;j<q;j++) if(!b->arvore[j]) {
                double custo=c[b->restantes[a]][b->restantes[j]]+b->pi[a]+b->pi[j];
                if(custo<b->chave[j]) {b->chave[j]=custo;b->pai[j]=a;}
            }
        }
        /* Dois menores retornos tornam a escolha de conexoes O(q). */
        int primeiro=-1,segundo=-1;
        for(int i=0;i<q;i++) {
            double x=c[b->restantes[i]][0]+b->pi[i];
            if(primeiro<0 || x<c[b->restantes[primeiro]][0]+b->pi[primeiro]) {
                segundo=primeiro;primeiro=i;
            } else if(segundo<0 || x<c[b->restantes[segundo]][0]+b->pi[segundo]) segundo=i;
        }
        double conexao=INFINITY;int entrada=-1,saida=-1;
        for(int i=0;i<q;i++) {
            int j=i==primeiro?segundo:primeiro;
            double x=c[v][b->restantes[i]]+b->pi[i]+c[b->restantes[j]][0]+b->pi[j];
            if(x<conexao) {conexao=x;entrada=i;saida=j;}
        }
        valor+=conexao;b->grau[entrada]++;b->grau[saida]++;
        for(int i=0;i<q;i++) valor-=2*b->pi[i];
        valor+=g;melhor=fmax(melhor,valor);
        double norma=0;
        for(int i=0;i<q;i++) norma+=(b->grau[i]-2)*(b->grau[i]-2);
        if(norma==0 || melhor>=b->ub) break;
        double escala=(1.5/(1+passo/3.0))*(b->ub-valor)/norma;
        for(int i=0;i<q;i++) b->pi[i]+=escala*(b->grau[i]-2);
    }
    return melhor;
}

static void explorarCaminhaoBB(BuscaCaminhaoBB *b,int nivel,int v,double g)
{
    if(b->parada!=BB_OTIMO) return;
    if(b->prazo>0 && relogioSA()>=b->prazo) {b->parada=BB_LIMITE_TEMPO;return;}
    if(b->maxNos && b->nos>=b->maxNos) {b->parada=BB_LIMITE_NOS;return;}
    b->nos++;
    double lb=boundCaminhaoBB(b,v,g);
    if(nivel==0) b->lbRaiz=lb;
    /* Comparacao na tolerancia declarada na API. */
    if(lb>=b->ub-1e-10*fmax(1,b->ub)) {b->podados++;return;}
    if(nivel==b->n) {
        if(lb<b->ub) {
            b->ub=lb;memcpy(b->melhor,b->caminho,(size_t)b->n*sizeof(int));
            b->atualizacoes++;b->momentoMelhor=relogioSA();
        }
        return;
    }
    int *ordem=b->opcoes+(size_t)nivel*b->n,q=0;
    for(int i=0;i<b->n;i++) if(!b->usado[i]) {
        int j=q;
        while(j>0 && b->inst->tempoCaminhao[v][b->clientes[i]]<
              b->inst->tempoCaminhao[v][b->clientes[ordem[j-1]]]) {ordem[j]=ordem[j-1];j--;}
        ordem[j]=i;q++;
    }
    for(int j=0;j<q && b->parada==BB_OTIMO;j++) {
        int i=ordem[j],cliente=b->clientes[i];
        b->usado[i]=true;b->caminho[nivel]=cliente;
        explorarCaminhaoBB(b,nivel+1,cliente,g+b->inst->tempoCaminhao[v][cliente]);
        b->usado[i]=false;
    }
}

int otimizarCaminhaoBB(const Instancia *inst,Solucao *s,unsigned long long maxNos,
                       double prazo,ResultadoBB *resultado)
{
    if(resultado) *resultado=(ResultadoBB){.motivo=BB_ERRO};
    if(!inst || !s || !calcularMakespan(inst,s)) return 0;
    int n=s->numMissoesCaminhao;
    if(n<2) {if(resultado) *resultado=(ResultadoBB){.motivo=BB_OTIMO,.nos=0,.limiteInferior=s->tempoCaminhao};return 1;}
    BuscaCaminhaoBB b={.inst=inst,.n=n,.ub=s->tempoCaminhao,.maxNos=maxNos,
                       .prazo=prazo,.parada=BB_OTIMO};
    b.inicio=b.momentoMelhor=relogioSA();
    int *inteiros=calloc((size_t)n*(7+n),sizeof(int));
    double *reais=calloc((size_t)n*2,sizeof(double));
    bool *flags=calloc((size_t)n*2,sizeof(bool));
    if(!inteiros || !reais || !flags) {free(inteiros);free(reais);free(flags);return 0;}
    b.clientes=inteiros;b.caminho=inteiros+n;b.melhor=inteiros+2*n;
    b.restantes=inteiros+3*n;b.pai=inteiros+4*n;b.grau=inteiros+5*n;
    b.opcoes=inteiros+6*n;b.pi=reais;b.chave=reais+n;b.usado=flags;b.arvore=flags+n;
    for(int i=0;i<n;i++) b.clientes[i]=b.melhor[i]=s->missaoCaminhao[i].n;
    explorarCaminhaoBB(&b,0,0,0);
    for(int i=0;i<n;i++) s->missaoCaminhao[i].n=b.melhor[i];
    int ok=calcularMakespan(inst,s);
    if(resultado) *resultado=(ResultadoBB){b.parada,b.nos,b.lbRaiz,b.podados,
                                           b.atualizacoes,b.momentoMelhor-b.inicio};
    free(inteiros);free(reais);free(flags);return ok;
}

/* Aloca as matrizes de tempos do caminhao e dos drones. */
void alocarInstancias(Instancia *inst){

    alocarMatrizCaminhao(inst);
    alocarTempoDrone(inst);

}

/* Aloca os vetores e inicializa os indicadores da solucao. */
void alocarSolucao(Instancia *inst, Solucao *solucao){

    solucao->missaoCaminhao = calloc(inst->n, sizeof(Missao));
    solucao->missaoDrone = calloc(inst->n, sizeof(MissaoDrone));
    solucao->numMissoesCaminhao = 0;
    solucao->numMissoesDrone = 0;
    solucao->makespan = INFINITY;
    solucao->tempoCaminhao = solucao->tempoDrones = INFINITY;
    solucao->prefixosDrone = calloc((size_t)inst->n, sizeof(double));
    solucao->cronogramaValido = solucao->avaliacaoValida = false;

}

/* Libera os vetores e restaura uma solucao vazia. */
void liberarSolucao(Solucao *solucao){

    free(solucao->missaoCaminhao);
    free(solucao->missaoDrone);
    free(solucao->prefixosDrone);
    *solucao = (Solucao){0};

}

/* Calcula os tempos de viagem pela distancia Manhattan em minutos. */
void construirMatrizCaminhao(Instancia *inst){

    for (int i = 0; i < inst->n; i++) {
        for (int j = 0; j < inst->n; j++) {
            double dx = fabs(inst->clientes[i].x - inst->clientes[j].x);
            double dy = fabs(inst->clientes[i].y - inst->clientes[j].y);
            inst->tempoCaminhao[i][j] = (dx + dy) / inst->truckSpeed * 60.0;
        }
    }
}

/* Aloca a matriz quadrada de tempos de viagem. */
static int alocarMatrizCaminhao(Instancia *inst)
{
    inst->tempoCaminhao = calloc(
        inst->n, sizeof(double *)
    );

    if (inst->tempoCaminhao == NULL)
        return 0;

    for (int i = 0; i < inst->n; i++)
    {
        inst->tempoCaminhao[i] = malloc(
            inst->n * sizeof(double)
        );

        if (inst->tempoCaminhao[i] == NULL)
            return 0;
    }

    return 1;
}

/* Aloca uma duracao por cliente e quantidade de drones. */
static void alocarTempoDrone(Instancia *inst)
{
    // Aloca as linhas
    inst->tempoDrone = calloc(inst->n, sizeof(double *));

    if (inst->tempoDrone == NULL) {
        fprintf(stderr, "Erro ao alocar matriz tempoDrone.\n");
        return;
    }

    // Aloca as colunas de cada linha
    for (int i = 0; i < inst->n; i++) {

        inst->tempoDrone[i] = malloc(
            (inst->numDrones + 1) * sizeof(double)
        );

        if (inst->tempoDrone[i] == NULL) {
            fprintf(stderr, "Erro ao alocar linha %d.\n", i);

            // Libera as linhas ja alocadas
            for (int j = 0; j < i; j++) {
                free(inst->tempoDrone[j]);
            }

            free(inst->tempoDrone);
            inst->tempoDrone = NULL;
            return;
        }

        // Inicializa os tempos como inviaveis
        for (int k = 0; k <= inst->numDrones; k++) {
            inst->tempoDrone[i][k] = INFINITY;
        }
    }
}

static double tempoTrecho(const Instancia *inst, int a, int b);
static double arestaRota(const Instancia *inst, const Solucao *s, int p);

/* Delta da reversao inclui arcos internos, inclusive em matrizes assimetricas. */
static double deltaDoisOpt(const Instancia *inst, const Solucao *s, int i, int j)
{
    int a = i == 0 ? 0 : s->missaoCaminhao[i - 1].n;
    int b = s->missaoCaminhao[i].n;
    int c = s->missaoCaminhao[j].n;
    int d = j + 1 == s->numMissoesCaminhao ? 0 : s->missaoCaminhao[j + 1].n;
    double delta = tempoTrecho(inst,a,c) + tempoTrecho(inst,b,d)
                 - tempoTrecho(inst,a,b) - tempoTrecho(inst,c,d);
    for (int p = i; p < j; p++) {
        int u=s->missaoCaminhao[p].n, v=s->missaoCaminhao[p+1].n;
        delta += tempoTrecho(inst,v,u) - tempoTrecho(inst,u,v);
    }
    return delta;
}

/* Inverte um trecho da sequencia de clientes no proprio vetor. */
static void inverterTrecho(Missao *rota, int i, int j)
{
    while (i < j) { Missao aux=rota[i]; rota[i++]=rota[j]; rota[j--]=aux; }
}

//Todos os clientes no caminhão
/* Constroi a rota por vizinho mais proximo e melhora com 2-opt. */
int construirSolucaoInicial(const Instancia *inst, Solucao *solucao)
{
    if (solucao == NULL)
        return 0;

    solucao->makespan = INFINITY;

    solucao->cronogramaValido = false;

    solucao->numMissoesCaminhao = 0;
    solucao->numMissoesDrone = 0;

    if (inst == NULL || inst->n < 1 ||
        (inst->n > 1 && solucao->missaoCaminhao == NULL))
        return 0;

    /* Cada cliente e inserido uma vez; a avaliacao acrescenta os depositos. */
    for (int cliente = 1; cliente < inst->n; cliente++)
        solucao->missaoCaminhao[cliente - 1].n = cliente;

    solucao->numMissoesCaminhao = inst->n - 1;
    if (!calcularMakespan(inst, solucao)) return 0;
    if (inst->n <= 2) return 1;
    Missao *original = malloc((size_t)(inst->n - 1) * sizeof *original);
    bool *visitado = calloc((size_t)inst->n, sizeof *visitado);
    if (!original || !visitado) { free(original); free(visitado); return 0; }
    memcpy(original, solucao->missaoCaminhao, (size_t)(inst->n - 1) * sizeof *original);
    double referencia = solucao->makespan;
    int anterior = 0;
    for (int p = 0; p < inst->n - 1; p++) {
        int proximo = -1;
        for (int c = 1; c < inst->n; c++)
            if (!visitado[c] && isfinite(tempoTrecho(inst,anterior,c)) &&
                (proximo < 0 || tempoTrecho(inst,anterior,c) < tempoTrecho(inst,anterior,proximo)))
                proximo = c;
        if (proximo < 0) break;
        solucao->missaoCaminhao[p].n = proximo;
        visitado[proximo] = true;
        anterior = proximo;
    }
    if (!calcularMakespan(inst, solucao) || solucao->makespan > referencia)
        memcpy(solucao->missaoCaminhao, original, (size_t)(inst->n - 1) * sizeof *original);
    free(original); free(visitado);
    bool melhorou;
    do {
        melhorou = false;
        for (int i = 0; i < inst->n - 2 && !melhorou; i++)
            for (int j = i + 1; j < inst->n - 1; j++) {
                double delta = deltaDoisOpt(inst, solucao, i, j);
                if (isfinite(delta) && delta < -1e-9) {
                    inverterTrecho(solucao->missaoCaminhao, i, j);
                    melhorou = true; break;
                }
            }
    } while (melhorou);
    return calcularMakespan(inst, solucao);
}

//Apenas retorna se o cliente pode usar Drone
/* Verifica se existe quantidade viavel de drones para o cliente. */
static bool clientePodeUsarDrone(const Instancia *inst, int cliente){

    if (inst->clientes == NULL || inst->tempoDrone == NULL ||
        !inst->clientes[cliente].elegivelDrone || inst->tempoDrone[cliente] == NULL)
        return false;
    int k = inst->clientes[cliente].minDrones;
    return k >= 1 && k <= inst->numDrones &&
        isfinite(inst->tempoDrone[cliente][k]) && inst->tempoDrone[cliente][k] >= 0.0;
}

/* Conta ou sorteia quantidades viaveis, excluindo a quantidade atual. */
static int quantidadeDroneAlternativa(const Instancia *inst, int cliente,
                                      int excluir, bool sortear){
    int quantidade = 0;
    for (int k = inst->clientes[cliente].minDrones; k <= inst->numDrones; k++)
        if (k != excluir && isfinite(inst->tempoDrone[cliente][k]) &&
            inst->tempoDrone[cliente][k] >= 0.0)
            quantidade++;
    if (!sortear || quantidade == 0)
        return quantidade;
    int escolhido = rand() % quantidade;
    for (int k = inst->clientes[cliente].minDrones; k <= inst->numDrones; k++)
        if (k != excluir && isfinite(inst->tempoDrone[cliente][k]) &&
            inst->tempoDrone[cliente][k] >= 0.0 && escolhido-- == 0)
            return k;
    return 0;
}

typedef struct AlteracaoVizinho {
    int primeiraDrone;
    double deltaCaminhao;
} AlteracaoVizinho;

/* Consulta o tempo de viagem entre dois nos. */
static double tempoTrecho(const Instancia *inst, int a, int b){
    if (inst->tempoCaminhao == NULL || inst->tempoCaminhao[a] == NULL)
        return NAN;
    double tempo = inst->tempoCaminhao[a][b];
    return isfinite(tempo) && tempo >= 0.0 ? tempo : NAN;
}

/* Aresta de indice p: deposito/cliente anterior -> cliente/deposito seguinte. */
static double arestaRota(const Instancia *inst, const Solucao *s, int p){
    if (s->numMissoesCaminhao == 0) return 0.0;
    int a = p == 0 ? 0 : s->missaoCaminhao[p - 1].n;
    int b = p == s->numMissoesCaminhao ? 0 : s->missaoCaminhao[p].n;
    return tempoTrecho(inst, a, b);
}

/* Movimentos conjuntos: a ordem dos drones restantes e preservada. */
static double custoRotaMelhoria(const Instancia *inst, const Solucao *s)
{
    double valor=0.0; int anterior=0;
    for(int i=0;i<s->numMissoesCaminhao;i++) {
        int j=s->missaoCaminhao[i].n;
        valor+=tempoTrecho(inst,anterior,j); anterior=j;
    }
    return valor+tempoTrecho(inst,anterior,0);
}

/* Transfere um grupo entre caminhao e drones buscando melhoria. */
static int moverGrupoMelhoria(const Instancia *inst, Solucao *s, bool paraDrones)
{
    int nc=s->numMissoesCaminhao, nd=s->numMissoesDrone;
    int tamanho=paraDrones?nc:nd;
    if(tamanho<2 || !inst->clientes) return 0;
    int *selecionados=calloc((size_t)inst->n,sizeof *selecionados);
    if(!selecionados) return -1;
    int ancora=-1, contagem=0;
    /* Sorteio uniforme entre as ancoras viaveis. */
    for(int i=0;i<tamanho;i++) {
        int j=paraDrones?s->missaoCaminhao[i].n:s->missaoDrone[i].cliente;
        if(!paraDrones || clientePodeUsarDrone(inst,j)) {
            contagem++; if(rand()%contagem==0) ancora=j;
        }
    }
    if(ancora<0 || contagem<2) {free(selecionados); return 0;}
    int qtd=0;
    bool localCompleto=true;
    /* Grupo inteiro da mesma coordenada, se todos forem elegiveis. */
    for(int i=0;i<tamanho;i++) {
        int j=paraDrones?s->missaoCaminhao[i].n:s->missaoDrone[i].cliente;
        if(inst->clientes[j].x==inst->clientes[ancora].x &&
           inst->clientes[j].y==inst->clientes[ancora].y) {
            if(paraDrones && !clientePodeUsarDrone(inst,j)) {localCompleto=false; break;}
            selecionados[j]=1; qtd++;
        }
    }
    if(!localCompleto || qtd<2 || rand()%4==0) {
        memset(selecionados,0,(size_t)inst->n*sizeof *selecionados);
        selecionados[ancora]=1; qtd=1;
        int alvo=2+rand()%3; if(alvo>contagem) alvo=contagem;
        while(qtd<alvo) {
            int proximo=-1; double distancia=INFINITY;
            for(int i=0;i<tamanho;i++) {
                int j=paraDrones?s->missaoCaminhao[i].n:s->missaoDrone[i].cliente;
                if(selecionados[j] || (paraDrones && !clientePodeUsarDrone(inst,j))) continue;
                double d=fabs(inst->clientes[j].x-inst->clientes[ancora].x)+
                         fabs(inst->clientes[j].y-inst->clientes[ancora].y);
                if(d<distancia || (d==distancia && rand()%2)) {proximo=j;distancia=d;}
            }
            if(proximo<0) break;
            selecionados[proximo]=1; qtd++;
        }
    }
    if(paraDrones) {
        int saida=0, destino=rand()%(nd+1);
        memmove(s->missaoDrone+destino+qtd,s->missaoDrone+destino,(size_t)(nd-destino)*sizeof *s->missaoDrone);
        int pos=destino;
        for(int i=0;i<nc;i++) {
            int j=s->missaoCaminhao[i].n;
            if(selecionados[j]) s->missaoDrone[pos++]=(MissaoDrone){j,quantidadeDroneAlternativa(inst,j,0,true),0,0};
            else s->missaoCaminhao[saida++]=s->missaoCaminhao[i];
        }
        s->numMissoesCaminhao=saida; s->numMissoesDrone=nd+qtd;
    } else {
        int saida=0;
        for(int i=0;i<nd;i++) {
            int j=s->missaoDrone[i].cliente;
            if(!selecionados[j]) {s->missaoDrone[saida++]=s->missaoDrone[i];continue;}
            /* Melhor insercao, sorteando empates. */
            int destino=0, empates=0; double menor=INFINITY;
            for(int p=0;p<=nc;p++) {
                int a=p?s->missaoCaminhao[p-1].n:0;
                int b=p<nc?s->missaoCaminhao[p].n:0;
                double delta=tempoTrecho(inst,a,j)+tempoTrecho(inst,j,b)-(nc?tempoTrecho(inst,a,b):0.0);
                if(delta<menor) {menor=delta;destino=p;empates=1;}
                else if(delta==menor && rand()%++empates==0) destino=p;
            }
            memmove(s->missaoCaminhao+destino+1,s->missaoCaminhao+destino,(size_t)(nc-destino)*sizeof *s->missaoCaminhao);
            s->missaoCaminhao[destino].n=j; nc++;
        }
        s->numMissoesCaminhao=nc; s->numMissoesDrone=saida;
    }
    free(selecionados); return 1;
}

/* Aplica o operador sorteado e informa as partes alteradas. */
static int gerarVizinhoInterno(const Instancia *inst, const Solucao *atual,
                              Solucao *vizinho, AlteracaoVizinho *alteracao,
                              const double *pesos, TipoMovimento *tipo, bool grupos){

    if (inst == NULL || atual == NULL || vizinho == NULL || atual == vizinho ||
        inst->n < 1 || inst->numDrones < 0)
        return 0;

    //nc = numero de missoes caminhao
    //nd = numero de missoes drone

    int nc = atual->numMissoesCaminhao, nd = atual->numMissoesDrone;
    /* Peso zero desativa o tipo (instrumentacao experimental); antes era
     * entrada invalida, portanto chamadas existentes nao mudam. */
    if (pesos != NULL)
        for (int i = 0; i < NUM_MOVIMENTOS; i++)
            if (!isfinite(pesos[i]) || pesos[i] < 0.0) return 0;
#define TIPO_HABILITADO(t) (pesos == NULL || pesos[(t)] > 0.0)
    
    //verificação de falha
    if (nc < 0 || nc > inst->n - 1 || nd != inst->n - 1 - nc ||
        (nc > 0 && atual->missaoCaminhao == NULL) ||
        (nd > 0 && atual->missaoDrone == NULL) ||
        vizinho->missaoCaminhao == NULL || vizinho->missaoDrone == NULL ||
        vizinho->missaoCaminhao == atual->missaoCaminhao ||
        vizinho->missaoDrone == atual->missaoDrone)
        return 0;

    bool *visitado = calloc(inst->n, sizeof *visitado);
    if (visitado == NULL)
        return 0;
    int elegiveis = 0, alteraveis = 0;

    //O objetivo é elencar a quantidade de clientes que estão no caminhão e que podem ser elegíveis para drones
    for (int i = 0; i < nc + nd; i++) {
        //Pego o cliente a ser analisado
        int cliente = i < nc ? atual->missaoCaminhao[i].n :
            atual->missaoDrone[i - nc].cliente;
        //Verificação se posso usar drone no cliente
        if (cliente <= 0 || cliente >= inst->n || visitado[cliente] ||
            (i >= nc && !clientePodeUsarDrone(inst, cliente))) {
            free(visitado);
            return 0;
        }
        visitado[cliente] = true;

        if (i < nc && clientePodeUsarDrone(inst, cliente))
            elegiveis++;
        if (i >= nc && quantidadeDroneAlternativa(inst, cliente,
                atual->missaoDrone[i - nc].qtdDrones, false) > 0)
            alteraveis++;
    }
    free(visitado);

    int movimentos[NUM_MOVIMENTOS], quantidade = 0;

    //Defino a quantidade de movimentos que estão disponíveis, e efetivamente quais são eles
    //Uma maneira muito elegante, crio um vetor que recebe progressivamente quais tipos de movimentos
    //são possíveis de serem realizados e, paralelamente, um contar para quantos são
    if (nc >= 2 && TIPO_HABILITADO(TROCAR_CAMINHAO)) movimentos[quantidade++] = TROCAR_CAMINHAO;
    if (nc >= 3 && TIPO_HABILITADO(REINSERIR_CAMINHAO)) movimentos[quantidade++] = REINSERIR_CAMINHAO;
    if (nc >= 3 && TIPO_HABILITADO(DOIS_OPT_CAMINHAO)) movimentos[quantidade++] = DOIS_OPT_CAMINHAO;
    if (nd >= 2 && TIPO_HABILITADO(TROCAR_DRONES)) movimentos[quantidade++] = TROCAR_DRONES;
    if (elegiveis > 0 && TIPO_HABILITADO(PARA_DRONES)) movimentos[quantidade++] = PARA_DRONES;
    if (nd > 0 && TIPO_HABILITADO(PARA_CAMINHAO)) movimentos[quantidade++] = PARA_CAMINHAO;
    if (alteraveis > 0 && TIPO_HABILITADO(ALTERAR_QUANTIDADE_DRONES)) movimentos[quantidade++] = ALTERAR_QUANTIDADE_DRONES;
#undef TIPO_HABILITADO
    if (quantidade == 0)
        return 0;

    //Inicialmente eu copio a solução atual para o vizinho
    for (int i = 0; i < nc; i++)
        vizinho->missaoCaminhao[i] = atual->missaoCaminhao[i];
    for (int i = 0; i < nd; i++)
        vizinho->missaoDrone[i] = atual->missaoDrone[i];

    //Apenas um sorteio para ver qual movimento é possível
    vizinho->numMissoesCaminhao = nc;
    vizinho->numMissoesDrone = nd;
    if (alteracao) *alteracao = (AlteracaoVizinho){nd, 0.0};
    int movimento;
    if (pesos == NULL) {
        movimento = movimentos[rand() % quantidade];
    } else {
        /* Normaliza pelo maior peso para evitar overflow na soma. */
        double maior = 0.0, soma = 0.0;
        for (int i = 0; i < quantidade; i++) maior = fmax(maior, pesos[movimentos[i]]);
        for (int i = 0; i < quantidade; i++) soma += pesos[movimentos[i]] / maior;
        double sorteio = ((double)rand() / ((double)RAND_MAX + 1.0)) * soma;
        movimento = movimentos[quantidade - 1];
        for (int i = 0; i < quantidade; i++) {
            double parcela = pesos[movimentos[i]] / maior;
            if (sorteio < parcela) { movimento = movimentos[i]; break; }
            sorteio -= parcela;
        }
    }

    int grupo=0;
    if(grupos && (movimento==PARA_DRONES || movimento==PARA_CAMINHAO) && rand()%4==0) {
        grupo=moverGrupoMelhoria(inst,vizinho,movimento==PARA_DRONES);
        if(grupo<0) return 0;
    }
    if(grupo) {
        nc=vizinho->numMissoesCaminhao; nd=vizinho->numMissoesDrone;
        if(alteracao) {alteracao->primeiraDrone=0;alteracao->deltaCaminhao=custoRotaMelhoria(inst,vizinho)-atual->tempoCaminhao;}
    } else if (movimento == TROCAR_CAMINHAO || movimento == TROCAR_DRONES) {

        //pego o tamanho
        int tamanho = movimento == TROCAR_CAMINHAO ? nc : nd;

        //sorteio as duas posições a serem trocadas
        int i = rand() % tamanho, j = rand() % (tamanho - 1);
        
        //preciso desse if j >= i para conseguir alcançar a última posição do vetor
        if (j >= i) j++;
        if (movimento == TROCAR_CAMINHAO) {
            Missao auxiliar = vizinho->missaoCaminhao[i];
            vizinho->missaoCaminhao[i] = vizinho->missaoCaminhao[j];
            vizinho->missaoCaminhao[j] = auxiliar;
            if (alteracao) {
                int posicoes[] = {i, i + 1, j, j + 1};
                for (int a = 0; a < 4; a++) {
                    int repetida = 0;
                    for (int b = 0; b < a; b++)
                        if (posicoes[a] == posicoes[b]) repetida = 1;
                    if (!repetida)
                        alteracao->deltaCaminhao += arestaRota(inst, vizinho, posicoes[a])
                            - arestaRota(inst, atual, posicoes[a]);
                }
            }
        } else {
            MissaoDrone auxiliar = vizinho->missaoDrone[i];
            vizinho->missaoDrone[i] = vizinho->missaoDrone[j];
            vizinho->missaoDrone[j] = auxiliar;
            if (alteracao) alteracao->primeiraDrone = i < j ? i : j;
        }

    } else if (movimento == REINSERIR_CAMINHAO) {
        int origem=rand()%nc, destino=rand()%(nc-1);
        if (destino >= origem) destino++;
        int a=origem==0?0:atual->missaoCaminhao[origem-1].n;
        int x=atual->missaoCaminhao[origem].n;
        int b=origem==nc-1?0:atual->missaoCaminhao[origem+1].n;
        Missao movida=vizinho->missaoCaminhao[origem];
        if (origem < destino)
            for(int p=origem;p<destino;p++) vizinho->missaoCaminhao[p]=vizinho->missaoCaminhao[p+1];
        else
            for(int p=origem;p>destino;p--) vizinho->missaoCaminhao[p]=vizinho->missaoCaminhao[p-1];
        vizinho->missaoCaminhao[destino]=movida;
        int u=destino==0?0:vizinho->missaoCaminhao[destino-1].n;
        int v=destino==nc-1?0:vizinho->missaoCaminhao[destino+1].n;
        if(alteracao) alteracao->deltaCaminhao = tempoTrecho(inst,a,b)-tempoTrecho(inst,a,x)
            -tempoTrecho(inst,x,b)+tempoTrecho(inst,u,x)+tempoTrecho(inst,x,v)-tempoTrecho(inst,u,v);
    } else if (movimento == DOIS_OPT_CAMINHAO) {
        int i=rand()%nc, j=rand()%(nc-1);
        if(j>=i) j++;
        if(i>j) {int aux=i;i=j;j=aux;}
        if(alteracao) alteracao->deltaCaminhao=deltaDoisOpt(inst,atual,i,j);
        inverterTrecho(vizinho->missaoCaminhao,i,j);
    } else if (movimento == PARA_DRONES) {
        //sorteio um dos elegíveis
        int escolhido = rand() % elegiveis, origem = 0;
        //dentro do vetor de clientes do caminhão, analisamos aqueles que podem ir de drone, e pegamos a posição escolhida
        for (; origem < nc; origem++) {
            if (clientePodeUsarDrone(inst, vizinho->missaoCaminhao[origem].n) &&
                escolhido-- == 0)
                break;
        }
        //selecionamos aquele que será alterado
        int cliente = vizinho->missaoCaminhao[origem].n;
        int destino = rand() % (nd + 1);
        if (alteracao) {
            int a = origem == 0 ? 0 : atual->missaoCaminhao[origem - 1].n;
            int b = origem == nc - 1 ? 0 : atual->missaoCaminhao[origem + 1].n;
            alteracao->deltaCaminhao = (nc == 1 ? 0.0 : tempoTrecho(inst, a, b))
                - arestaRota(inst, atual, origem) - arestaRota(inst, atual, origem + 1);
            alteracao->primeiraDrone = destino;
        }
        //Sorteamos a posição de inserção e colocamos no vetor
        for (int i = origem; i < nc - 1; i++)
            vizinho->missaoCaminhao[i] = vizinho->missaoCaminhao[i + 1];
        for (int i = nd; i > destino; i--)
            vizinho->missaoDrone[i] = vizinho->missaoDrone[i - 1];
        int k = quantidadeDroneAlternativa(inst, cliente, 0, true);
        vizinho->missaoDrone[destino] = (MissaoDrone){cliente, k, 0.0, 0.0};
        nc--; nd++;
    } else if (movimento == ALTERAR_QUANTIDADE_DRONES) {
        int escolhido = rand() % alteraveis;
        for (int i = 0; i < nd; i++) {
            MissaoDrone *m = &vizinho->missaoDrone[i];
            if (quantidadeDroneAlternativa(inst, m->cliente, m->qtdDrones, false) > 0 &&
                escolhido-- == 0) {
                if (alteracao) alteracao->primeiraDrone = i;
                m->qtdDrones = quantidadeDroneAlternativa(inst, m->cliente, m->qtdDrones, true);
                break;
            }
        }
    } else {
        //sorteamos um dos drones e colocamos no caminhão
        int origem = rand() % nd, destino = rand() % (nc + 1);
        int cliente = vizinho->missaoDrone[origem].cliente;
        if (alteracao) {
            int a = destino == 0 ? 0 : atual->missaoCaminhao[destino - 1].n;
            int b = destino == nc ? 0 : atual->missaoCaminhao[destino].n;
            alteracao->deltaCaminhao = tempoTrecho(inst, a, cliente)
                + tempoTrecho(inst, cliente, b) - arestaRota(inst, atual, destino);
            alteracao->primeiraDrone = origem;
        }
        for (int i = origem; i < nd - 1; i++)
            vizinho->missaoDrone[i] = vizinho->missaoDrone[i + 1];
        for (int i = nc; i > destino; i--)
            vizinho->missaoCaminhao[i] = vizinho->missaoCaminhao[i - 1];
        vizinho->missaoCaminhao[destino].n = cliente;
        nd--; nc++;
    }
    vizinho->numMissoesCaminhao = nc;
    vizinho->numMissoesDrone = nd;
    vizinho->makespan = INFINITY;
    vizinho->avaliacaoValida = vizinho->cronogramaValido = false;
    //Depois vamos apenas salvar os dados, até porque foi alterado o vetor dos drones
    //O escalonamento será feito posteriormente
    for (int i = 0; i < nd; i++) {
        MissaoDrone *m = &vizinho->missaoDrone[i];
        if (m->qtdDrones == 0)
            m->qtdDrones = inst->clientes[m->cliente].minDrones;
        if (!alteracao || i >= alteracao->primeiraDrone) {
            m->tempoInicio = INFINITY;
            m->tempoFim = INFINITY;
        }
    }
    if (tipo != NULL) *tipo = (TipoMovimento)movimento;
    return 1;
}

/* Perfil de ocupacao: eventos ordenados; retornos e partidas no mesmo
 * instante sao agregados, respeitando intervalos [inicio,fim). */
typedef struct EventoDrone { double tempo; int delta; } EventoDrone;
typedef struct PerfilDrone { EventoDrone *eventos; int quantidade; } PerfilDrone;

/* Insere uma mudanca de ocupacao no perfil ordenado de drones. */
static void inserirEventoDrone(PerfilDrone *p, double tempo, int delta)
{
    int i=0;
    while(i<p->quantidade && p->eventos[i].tempo<tempo) i++;
    if(i<p->quantidade && p->eventos[i].tempo==tempo) {
        p->eventos[i].delta+=delta;
        if(p->eventos[i].delta==0) {
            memmove(p->eventos+i,p->eventos+i+1,(size_t)(p->quantidade-i-1)*sizeof(EventoDrone));
            p->quantidade--;
        }
    } else {
        memmove(p->eventos+i+1,p->eventos+i,(size_t)(p->quantidade-i)*sizeof(EventoDrone));
        p->eventos[i]=(EventoDrone){tempo,delta}; p->quantidade++;
    }
}

/* Registra a ocupacao de drones durante o intervalo da missao. */
static void ocuparPerfilDrone(PerfilDrone *p, double inicio, double fim, int drones)
{
    if(inicio==fim) return;
    inserirEventoDrone(p,inicio,drones);
    inserirEventoDrone(p,fim,-drones);
}

/* Uma varredura do perfil encontra a primeira janela continua com capacidade. */
static double primeiroInicioPerfil(const PerfilDrone *p, int frota, double duracao, int drones)
{
    if(duracao==0.0) return 0.0;
    int uso=0, capacidade=frota-drones;
    double candidato=0.0;
    for(int i=0;i<p->quantidade;i++) {
        double t=p->eventos[i].tempo;
        if(uso>capacidade) candidato=t;
        else if(t-candidato>=duracao) return candidato;
        uso+=p->eventos[i].delta;
        if(uso>capacidade) candidato=t;
    }
    return candidato;
}

/* Recalcula o cronograma a partir do primeiro prefixo alterado. */
static int escalonarDesde(const Instancia *inst, Solucao *solucao,
                         const Solucao *base, int primeira){
    
    if (solucao == NULL)
        return 0;
    solucao->makespan = INFINITY;
    solucao->avaliacaoValida = solucao->cronogramaValido = false;

    if (inst == NULL || inst->n < 1 || inst->numDrones < 0 ||
        solucao->numMissoesDrone < 0 || solucao->numMissoesDrone > inst->n - 1)
        return 0;
    
    int quantidade = solucao->numMissoesDrone;
    
    if (quantidade == 0) {
        solucao->tempoDrones = 0.0;
        solucao->cronogramaValido = true;
        if (solucao->prefixosDrone)
            solucao->prefixosDrone[0] = 0.0;
        return 1;
    }
    if (inst->numDrones == 0 || inst->clientes == NULL || inst->tempoDrone == NULL || solucao->missaoDrone == NULL)
        return 0;

    /* A vizinhanca chama este escalonador muitas vezes. As instancias usuais
     * cabem na pilha; somente entradas maiores precisam de alocacao. */
    enum { LIMITE_LOCAL = 256 };
    bool visitadoLocal[LIMITE_LOCAL] = {false};
    MissaoDrone cronogramaLocal[LIMITE_LOCAL];
    EventoDrone eventosLocais[2 * LIMITE_LOCAL];
    bool dinamico = inst->n > LIMITE_LOCAL;
    bool *visitado = dinamico ? calloc((size_t)inst->n, sizeof *visitado) : visitadoLocal;
    MissaoDrone *cronograma = dinamico ? malloc((size_t)quantidade * sizeof *cronograma) : cronogramaLocal;
    EventoDrone *eventos = dinamico ? malloc((size_t)quantidade * 2 * sizeof *eventos) : eventosLocais;
    PerfilDrone perfil = {eventos,0};
    int sucesso = 0;
    if (visitado == NULL || cronograma == NULL || eventos == NULL) goto finalizar;
    double maximo = primeira > 0 ? base->prefixosDrone[primeira] : 0.0;
    for (int i = 0; i < primeira; i++) {
        cronograma[i] = solucao->missaoDrone[i];
        visitado[cronograma[i].cliente] = true;
        ocuparPerfilDrone(&perfil,cronograma[i].tempoInicio,cronograma[i].tempoFim,cronograma[i].qtdDrones);
    }
    for (int i = primeira; i < quantidade; i++) {
        int cliente = solucao->missaoDrone[i].cliente;
        if (cliente <= 0 || cliente >= inst->n || visitado[cliente] ||
            !inst->clientes[cliente].elegivelDrone || inst->tempoDrone[cliente] == NULL)
            goto finalizar;
        int minimo = inst->clientes[cliente].minDrones;
        int k = solucao->missaoDrone[i].qtdDrones;
        if (k == 0) k = minimo;
        if (minimo < 1 || k < minimo || k > inst->numDrones)
            goto finalizar;
        double duracao = inst->tempoDrone[cliente][k];
        if (!isfinite(duracao) || duracao < 0.0)
            goto finalizar;
        visitado[cliente] = true;

        double inicio = primeiroInicioPerfil(&perfil, inst->numDrones, duracao, k);
        double fim = inicio + duracao;
        if (!isfinite(fim)) goto finalizar;
        cronograma[i] = (MissaoDrone){cliente, k, inicio, fim};
        ocuparPerfilDrone(&perfil,inicio,fim,k);
        maximo = fmax(maximo, fim);
    }

    /* Publica somente depois de validar e escalonar todas as missoes. */
    if (solucao->prefixosDrone) {
        solucao->prefixosDrone[0] = 0.0;
        for (int i = 0; i < quantidade; i++)
            solucao->prefixosDrone[i + 1] = fmax(solucao->prefixosDrone[i], cronograma[i].tempoFim);
    }
    memcpy(solucao->missaoDrone, cronograma, (size_t)quantidade * sizeof *cronograma);
    solucao->tempoDrones = maximo;
    solucao->cronogramaValido = true;
    sucesso = 1;

finalizar:
    if (dinamico) {
        free(visitado);
        free(cronograma);
        free(eventos);
    }
    return sucesso;
}

/* Escalona as missoes e atualiza os caches de prefixos. */
int escalonarMissoesDrone(const Instancia *inst, Solucao *solucao){
    return escalonarDesde(inst, solucao, NULL, 0);
}

/* Branch and Bound apenas sobre as quantidades de drones.
 * O nivel da arvore corresponde ao mesmo indice no vetor de entrada.
 * Cada configuracao usa insercao no primeiro intervalo viavel do cronograma;
 * a ordem de processamento e fixa e nao representa uma precedencia temporal. */
typedef struct OpcaoDroneBB {
    int k;
    double inicio, fim;
    long double consumo;
} OpcaoDroneBB;

typedef struct BuscaDroneBB {
    int quantidade, frota;
    const Instancia *inst;
    MissaoDrone *tarefas, *parcial, *melhor;
    long double *cargaSufixo;
    PerfilDrone *perfis;
    EventoDrone *eventos;
    OpcaoDroneBB *opcoes;
    bool temposInteiros, interrompida, metaAtingida;
    double limiteSuperior, meta;
    unsigned long long nos, maxNos;
    double prazo;
    bool tempoEsgotado;
    /* Instrumentacao: nao participa das decisoes da busca. */
    unsigned long long podados, atualizacoes;
    double inicio, momentoMelhor;
} BuscaDroneBB;

/* Consulta a duracao de uma tarefa para a quantidade escolhida. */
static double duracaoConfiguracaoBB(const BuscaDroneBB *b, int tarefa, int k)
{
    int cliente=b->tarefas[tarefa].cliente;
    if(k<b->inst->clientes[cliente].minDrones) return INFINITY;
    double t=b->inst->tempoDrone[cliente][k];
    return isfinite(t) && t>=0.0 ? t : INFINITY;
}

/* Desigualdade (16), com soma minima do sufixo pre-calculada: O(1) por no. */
static long double limiteCargaDroneBB(const BuscaDroneBB *b, int nivel, long double fixada)
{
    long double carga=nextafterl(fixada+b->cargaSufixo[nivel],-INFINITY);
    long double limite=nextafterl(carga/b->frota,-INFINITY);
    return b->temposInteiros ? ceill(limite) : limite;
}

/* Prepara as quantidades viaveis para o proximo nivel da busca. */
static int prepararOpcoesBB(BuscaDroneBB *b, int nivel)
{
    OpcaoDroneBB *opcoes=b->opcoes+(size_t)nivel*b->frota;
    int total=0;
    for(int k=1;k<=b->frota;k++) {
        double duracao=duracaoConfiguracaoBB(b,nivel,k);
        if(!isfinite(duracao)) continue;
        double inicio=primeiroInicioPerfil(&b->perfis[nivel],b->frota,duracao,k);
        double fim=inicio+duracao;
        if(!isfinite(fim)) continue;
        OpcaoDroneBB opcao={k,inicio,fim,nextafterl((long double)k*duracao,-INFINITY)};
        int j=total;
        while(j>0 && (opcao.fim<opcoes[j-1].fim ||
              (opcao.fim==opcoes[j-1].fim && opcao.consumo<opcoes[j-1].consumo))) {
            opcoes[j]=opcoes[j-1]; j--;
        }
        opcoes[j]=opcao; total++;
    }
    return total;
}

/* Explora configuracoes com podas e limite de nos. */
static void explorarDroneBB(BuscaDroneBB *b, int nivel, double makespan, long double cargaFixada)
{
    if(b->prazo>0 && relogioSA()>=b->prazo) {
        b->tempoEsgotado=true; b->interrompida=true; return;
    }
    if(b->maxNos && b->nos>=b->maxNos) {b->interrompida=true; return;}
    b->nos++;
    if(makespan>=b->limiteSuperior) {b->podados++;return;}
    if(nivel==b->quantidade) {
        b->limiteSuperior=makespan;
        memcpy(b->melhor,b->parcial,(size_t)nivel*sizeof *b->melhor);
        b->atualizacoes++;b->momentoMelhor=relogioSA();
        if(b->meta>=0.0 && makespan<=b->meta) b->metaAtingida=true;
        return;
    }
    if(limiteCargaDroneBB(b,nivel,cargaFixada)>=(long double)b->limiteSuperior) {b->podados++;return;}
    /* Limite de cada missao restante, consultando o perfil em tempo linear. */
    for(int i=nivel;i<b->quantidade;i++) {
        double menor=INFINITY;
        for(int k=1;k<=b->frota;k++) {
            double duracao=duracaoConfiguracaoBB(b,i,k);
            if(!isfinite(duracao)) continue;
            double inicio=primeiroInicioPerfil(&b->perfis[nivel],b->frota,duracao,k);
            menor=fmin(menor,inicio+duracao);
        }
        if(menor>=b->limiteSuperior) {b->podados++;return;}
    }
    int total=prepararOpcoesBB(b,nivel);
    OpcaoDroneBB *opcoes=b->opcoes+(size_t)nivel*b->frota;
    for(int j=0;j<total;j++) {
        OpcaoDroneBB opcao=opcoes[j];
        if(opcao.fim>=b->limiteSuperior) {b->podados++;continue;}
        b->parcial[nivel]=(MissaoDrone){b->tarefas[nivel].cliente,opcao.k,opcao.inicio,opcao.fim};
        PerfilDrone *filho=&b->perfis[nivel+1], *pai=&b->perfis[nivel];
        filho->quantidade=pai->quantidade;
        memcpy(filho->eventos,pai->eventos,(size_t)pai->quantidade*sizeof(EventoDrone));
        ocuparPerfilDrone(filho,opcao.inicio,opcao.fim,opcao.k);
        long double carga=nextafterl(cargaFixada+opcao.consumo,-INFINITY);
        explorarDroneBB(b,nivel+1,fmax(makespan,opcao.fim),carga);
        if(b->interrompida || b->metaAtingida) break;
    }
}

/* Reconstrucao de incumbentes com a regra compartilhada. Passo 0 utiliza
 * as quantidades recebidas; passo 1 escolhe menor termino em cada missao. */
static void construirIncumbenteBB(BuscaDroneBB *b, bool guloso)
{
    PerfilDrone *perfil=&b->perfis[0]; perfil->quantidade=0;
    double maximo=0.0;
    for(int i=0;i<b->quantidade;i++) {
        int escolhido=0; double inicioMelhor=0.0, fimMelhor=INFINITY;
        int recebido=b->tarefas[i].qtdDrones;
        if(recebido==0) recebido=b->inst->clientes[b->tarefas[i].cliente].minDrones;
        for(int k=1;k<=b->frota;k++) {
            if(!guloso && k!=recebido) continue;
            double duracao=duracaoConfiguracaoBB(b,i,k);
            if(!isfinite(duracao)) continue;
            double inicio=primeiroInicioPerfil(perfil,b->frota,duracao,k);
            if(inicio+duracao<fimMelhor) {
                escolhido=k; inicioMelhor=inicio; fimMelhor=inicio+duracao;
            }
        }
        if(!escolhido || !isfinite(fimMelhor)) {perfil->quantidade=0; return;}
        b->parcial[i]=(MissaoDrone){b->tarefas[i].cliente,escolhido,inicioMelhor,fimMelhor};
        ocuparPerfilDrone(perfil,inicioMelhor,fimMelhor,escolhido);
        maximo=fmax(maximo,fimMelhor);
    }
    if(maximo<b->limiteSuperior) {
        b->limiteSuperior=maximo;
        memcpy(b->melhor,b->parcial,(size_t)b->quantidade*sizeof *b->melhor);
        b->atualizacoes++;b->momentoMelhor=relogioSA();
    }
    perfil->quantidade=0;
}

/* Refina o cronograma com meta de tempo e orcamento de nos. */
double escalonarMissoesDroneBBPrazo(const Instancia *inst, MissaoDrone *missoes,
                                 int quantidade, unsigned long long maxNos,
                                 double meta, double prazo, ResultadoBB *resultado)
{
    if(resultado) *resultado=(ResultadoBB){.motivo=BB_ERRO};
    if(!inst || inst->n<1 || inst->numDrones<0 || quantidade<0 || quantidade>inst->n-1 ||
       !isfinite(meta) || (meta<0.0 && meta!=-1.0)) return INFINITY;
    if(quantidade==0) {
        if(resultado) *resultado=(ResultadoBB){.motivo=BB_OTIMO};
        return 0.0;
    }
    if(!missoes || !inst->clientes || !inst->tempoDrone || inst->numDrones==0) return INFINITY;
    BuscaDroneBB b={0}; b.inst=inst; b.quantidade=quantidade; b.frota=inst->numDrones;
    b.temposInteiros=true; b.maxNos=maxNos; b.meta=meta; b.prazo=prazo; b.limiteSuperior=INFINITY;
    b.inicio=b.momentoMelhor=relogioSA();
    size_t n=(size_t)quantidade, capacidadePerfil=2*n+2;
    b.tarefas=malloc(n*sizeof *b.tarefas); b.parcial=malloc(n*sizeof *b.parcial);
    b.melhor=malloc(n*sizeof *b.melhor);
    b.cargaSufixo=calloc(n+1,sizeof *b.cargaSufixo);
    b.perfis=calloc(n+1,sizeof *b.perfis);
    b.eventos=malloc((n+1)*capacidadePerfil*sizeof *b.eventos);
    b.opcoes=malloc(n*(size_t)b.frota*sizeof *b.opcoes);
    if(!b.tarefas || !b.parcial || !b.melhor || !b.cargaSufixo ||
       !b.perfis || !b.eventos || !b.opcoes) goto finalizar;
    for(size_t i=0;i<=n;i++) b.perfis[i].eventos=b.eventos+i*capacidadePerfil;
    for(int i=0;i<quantidade;i++) {
        int cliente=missoes[i].cliente;
        if(cliente<=0 || cliente>=inst->n || !inst->clientes[cliente].elegivelDrone ||
           !inst->tempoDrone[cliente]) goto finalizar;
        for(int j=0;j<i;j++) if(missoes[j].cliente==cliente) goto finalizar;
        int minimo=inst->clientes[cliente].minDrones;
        if(minimo<1 || minimo>b.frota) goto finalizar;
        b.tarefas[i]=missoes[i];
    }
    for(int i=quantidade-1;i>=0;i--) {
        long double menor=INFINITY;
        for(int k=1;k<=b.frota;k++) {
            double duracao=duracaoConfiguracaoBB(&b,i,k);
            if(!isfinite(duracao)) continue;
            if(floor(duracao)!=duracao) b.temposInteiros=false;
            menor=fminl(menor,nextafterl((long double)k*duracao,-INFINITY));
        }
        if(!isfinite(menor)) goto finalizar;
        b.cargaSufixo[i]=nextafterl(menor+b.cargaSufixo[i+1],-INFINITY);
    }
    construirIncumbenteBB(&b,false);
    construirIncumbenteBB(&b,true);
    if(!isfinite(b.limiteSuperior)) goto finalizar;
    if(meta>=0.0 && b.limiteSuperior<=meta) b.metaAtingida=true;
    else explorarDroneBB(&b,0,0.0,0.0L);
    memcpy(missoes,b.melhor,n*sizeof *missoes);
    if(resultado) {
        resultado->motivo=b.metaAtingida ? BB_META_ATINGIDA : b.tempoEsgotado ? BB_LIMITE_TEMPO : b.interrompida ? BB_LIMITE_NOS : BB_OTIMO;
        resultado->nos=b.nos;
        resultado->limiteInferior=(double)limiteCargaDroneBB(&b,0,0.0L);
        resultado->podados=b.podados;resultado->atualizacoesIncumbente=b.atualizacoes;
        resultado->segundosAteMelhor=b.momentoMelhor-b.inicio;
    }
finalizar:
    free(b.tarefas); free(b.parcial); free(b.melhor); free(b.cargaSufixo);
    free(b.perfis); free(b.eventos); free(b.opcoes);
    return b.limiteSuperior;
}

double escalonarMissoesDroneBBMeta(const Instancia *inst, MissaoDrone *missoes,
    int quantidade, unsigned long long maxNos, double meta, ResultadoBB *resultado)
{
    return escalonarMissoesDroneBBPrazo(inst,missoes,quantidade,maxNos,meta,0,resultado);
}

/* Refina o cronograma sem limite explicito de nos. */
double escalonarMissoesDroneBB(const Instancia *inst, MissaoDrone *missoes, int quantidade)
{
    return escalonarMissoesDroneBBMeta(inst,missoes,quantidade,0,-1.0,NULL);
}

/* Gera e avalia uma vizinha com pesos e operadores configurados. */
int gerarVizinhoAvaliadoConfigurado(const Instancia *inst, const Solucao *atual,
                                Solucao *vizinho, const double *pesos,
                                TipoMovimento *tipo, bool grupos){
    if (inst == NULL || atual == NULL || vizinho == NULL ||
        !atual->avaliacaoValida || !atual->cronogramaValido ||
        atual->prefixosDrone == NULL || vizinho->prefixosDrone == NULL)
        return 0;
    AlteracaoVizinho alteracao;
    if (!gerarVizinhoInterno(inst, atual, vizinho, &alteracao, pesos, tipo, grupos)) return 0;
    if (alteracao.primeiraDrone == atual->numMissoesDrone &&
        vizinho->numMissoesDrone == atual->numMissoesDrone) {
        /* Apenas a rota mudou: preserva todo o cronograma e seu estado. */
        memcpy(vizinho->prefixosDrone, atual->prefixosDrone,
               ((size_t)atual->numMissoesDrone + 1) * sizeof(double));
        vizinho->tempoDrones = atual->tempoDrones;
        vizinho->cronogramaValido = atual->cronogramaValido;
    } else if (!escalonarDesde(inst, vizinho, atual,
                    atual->cronogramaValido ? alteracao.primeiraDrone : 0)) return 0;
    double tempo = atual->tempoCaminhao + alteracao.deltaCaminhao;
    if (vizinho->numMissoesCaminhao == 0) tempo = 0.0;
    if (!isfinite(tempo) || tempo < -1e-9) return 0;
    vizinho->tempoCaminhao = fmax(0.0, tempo);
    vizinho->makespan = fmax(vizinho->tempoCaminhao, vizinho->tempoDrones);
    vizinho->avaliacaoValida = true;
    return 1;
}

/* Gera uma vizinha avaliada usando os pesos dos operadores locais. */
int gerarVizinhoAvaliadoPonderado(const Instancia *inst, const Solucao *atual,
                                Solucao *vizinho, const double pesos[NUM_MOVIMENTOS], TipoMovimento *tipo){
    return gerarVizinhoAvaliadoConfigurado(inst,atual,vizinho,pesos,tipo,false);
}
/* Gera e avalia uma vizinha com selecao uniforme dos operadores. */
int gerarVizinhoAvaliado(const Instancia *inst, const Solucao *atual, Solucao *vizinho){
    return gerarVizinhoAvaliadoPonderado(inst, atual, vizinho, NULL, NULL);
}

/* Valida a cobertura e calcula o maior tempo entre caminhao e drones. */
int calcularMakespan(const Instancia *inst, Solucao *solucao){

    const double tolerancia = 1e-9;
    if (solucao == NULL)
        return 0;
    solucao->makespan = INFINITY;
    solucao->avaliacaoValida = false;

    if (inst == NULL || inst->n < 1 || inst->numDrones < 0 || solucao->numMissoesCaminhao < 0 || solucao->numMissoesDrone < 0 || solucao->numMissoesCaminhao > inst->n - 1 || solucao->numMissoesDrone != inst->n - 1 - solucao->numMissoesCaminhao || (solucao->numMissoesCaminhao > 0 && (solucao->missaoCaminhao == NULL || inst->tempoCaminhao == NULL)) || (solucao->numMissoesDrone > 0 && (solucao->missaoDrone == NULL || inst->tempoDrone == NULL)))
        return 0;

    bool *visitado = calloc(inst->n, sizeof *visitado);
    if (visitado == NULL)
        return 0;

    double tempoCaminhao = 0.0, tempoDrones = 0.0;
    
    int anterior = 0;
    
    //Apenas somar o tempo do caminhao da forma mais padrao de todas
    for (int i = 0; i < solucao->numMissoesCaminhao; i++) {

        int cliente = solucao->missaoCaminhao[i].n;
        
        if (cliente <= 0 || cliente >= inst->n || visitado[cliente] || inst->tempoCaminhao[anterior] == NULL) goto invalida;
        
            double trecho = inst->tempoCaminhao[anterior][cliente];
        
        if (!isfinite(trecho) || trecho < 0.0) goto invalida;
        tempoCaminhao += trecho;
        
        visitado[cliente] = true;
        
        anterior = cliente;
    }
    if (solucao->numMissoesCaminhao > 0) {
        if (inst->tempoCaminhao[anterior] == NULL)
            goto invalida;
        double retorno = inst->tempoCaminhao[anterior][0];
        if (!isfinite(retorno) || retorno < 0.0)
            goto invalida;
        tempoCaminhao += retorno;
    }

    for (int i = 0; i < solucao->numMissoesDrone; i++) {
        
        const MissaoDrone *m = &solucao->missaoDrone[i];
        
        if (m->cliente <= 0 || m->cliente >= inst->n || visitado[m->cliente] || m->qtdDrones < 1 || m->qtdDrones > inst->numDrones || !isfinite(m->tempoInicio) || !isfinite(m->tempoFim) || m->tempoInicio < 0.0 || m->tempoFim < m->tempoInicio || inst->tempoDrone[m->cliente] == NULL){
            goto invalida;
        }
        
        double duracao = inst->tempoDrone[m->cliente][m->qtdDrones];
        
        if (!isfinite(duracao) || duracao < 0.0 || fabs((m->tempoFim - m->tempoInicio) - duracao) > tolerancia * fmax(1.0, duracao)){
            goto invalida;
        }
        visitado[m->cliente] = true;

        //pego o maior tempoDrones
        //Não é o escalonamento, estou apenas pegando o maior tempo fim
        //Vou em cada missao e pego o maior tempo fim
        tempoDrones = fmax(tempoDrones, m->tempoFim);
    }

    /* O uso da frota so pode aumentar no inicio de uma missao.
     * Intervalos [inicio, fim): drones que retornam podem sair no mesmo instante. */
    for (int i = 0; i < solucao->numMissoesDrone; i++) {
        
        double instante = solucao->missaoDrone[i].tempoInicio;
        
        int disponiveis = inst->numDrones;
        
        for (int j = 0; j < solucao->numMissoesDrone; j++) {
        
            const MissaoDrone *m = &solucao->missaoDrone[j];
        
            if (m->tempoInicio <= instante && instante < m->tempoFim) {
        
                if (m->qtdDrones > disponiveis)
                    goto invalida;
                disponiveis -= m->qtdDrones;
            }
        }
    }

    if (!isfinite(tempoCaminhao))
        goto invalida;
    solucao->tempoCaminhao = tempoCaminhao;
    solucao->tempoDrones = tempoDrones;
    solucao->makespan = fmax(tempoCaminhao, tempoDrones);
    solucao->avaliacaoValida = true;
    free(visitado);
    return 1;

invalida:
    free(visitado);
    return 0;
}

/* Reconstrucoes trabalham com cobertura parcial apenas nestas funcoes privadas.
 * Nenhuma solucao parcial e publicada ao SA ou passada a calcularMakespan. */
static void copiarDecisoesCV(const Solucao *a, Solucao *b)
{
    b->numMissoesCaminhao=a->numMissoesCaminhao;
    b->numMissoesDrone=a->numMissoesDrone;
    memcpy(b->missaoCaminhao,a->missaoCaminhao,(size_t)a->numMissoesCaminhao*sizeof(Missao));
    memcpy(b->missaoDrone,a->missaoDrone,(size_t)a->numMissoesDrone*sizeof(MissaoDrone));
    b->avaliacaoValida=b->cronogramaValido=false;

}

/* Avalia uma solucao parcial durante a reconstrucao. */
static int avaliarParcialCV(const Instancia *inst, Solucao *s)
{
    if(!escalonarMissoesDrone(inst,s)) return 0;
    s->tempoCaminhao=custoRotaMelhoria(inst,s);
    s->makespan=fmax(s->tempoCaminhao,s->tempoDrones);
    return isfinite(s->makespan);
}

/* Calcula a menor carga viavel de drones para um cliente. */
static double cargaMinimaClienteCV(const Instancia *inst,int j)
{
    double menor=INFINITY;
    if(clientePodeUsarDrone(inst,j))
        for(int k=inst->clientes[j].minDrones;k<=inst->numDrones;k++) {
            double t=inst->tempoDrone[j][k];
            if(isfinite(t) && t>=0) menor=fmin(menor,k*t);
        }
    return menor;
}

/* Encontra a insercao do cliente com menor acrescimo na rota. */
static int melhorPosicaoCaminhaoCV(const Instancia *inst,const Solucao *s,int j,double *delta)
{
    int pos=0,empates=0; *delta=INFINITY;
    for(int p=0;p<=s->numMissoesCaminhao;p++) {
        int a=p?s->missaoCaminhao[p-1].n:0;
        int b=p<s->numMissoesCaminhao?s->missaoCaminhao[p].n:0;
        double d=tempoTrecho(inst,a,j)+tempoTrecho(inst,j,b)-tempoTrecho(inst,a,b);
        if(d<*delta-1e-9) {*delta=d;pos=p;empates=1;}
        else if(fabs(d-*delta)<1e-9 && rand()%++empates==0) pos=p;
    }
    return pos;
}

/* Insere o cliente na posicao indicada da rota. */
static void inserirCaminhaoCV(Solucao *s,int j,int pos)
{
    memmove(s->missaoCaminhao+pos+1,s->missaoCaminhao+pos,
            (size_t)(s->numMissoesCaminhao-pos)*sizeof(Missao));
    s->missaoCaminhao[pos].n=j; s->numMissoesCaminhao++;
}

/* Escolhe a quantidade de drones com menor carga para o cliente. */
static int menorCargaKCV(const Instancia *inst,int j)
{
    int escolhido=0;double menor=INFINITY;
    for(int k=inst->clientes[j].minDrones;k<=inst->numDrones;k++) {
        double t=inst->tempoDrone[j][k];
        if(isfinite(t) && t>=0 && k*t<menor) {menor=k*t;escolhido=k;}
    }
    return escolhido;
}

/* destino: -1 livre, 0 caminhao, 1 drones. Compara makespan e soma de tempos.
 * A posicao aleatoria e os desempates mantem caminhos diferentes entre sementes. */
static int inserirReconstrucaoCV(const Instancia *inst,Solucao *s,Solucao *teste,
                                Solucao *melhor,int j,int destino)
{
    double valor=INFINITY,soma=INFINITY;
    if(destino!=1) {
        double delta;int p=melhorPosicaoCaminhaoCV(inst,s,j,&delta);
        copiarDecisoesCV(s,melhor);inserirCaminhaoCV(melhor,j,p);
        if(!avaliarParcialCV(inst,melhor)) return 0;
        valor=melhor->makespan;soma=melhor->tempoCaminhao+melhor->tempoDrones;
    }
    if(destino!=0 && clientePodeUsarDrone(inst,j)) {
        int nd=s->numMissoesDrone;
        int posicoes[3]={0,nd,rand()%(nd+1)};
        for(int h=0;h<3;h++) {
            int pos=posicoes[h];
            if((h==1 && pos==posicoes[0]) || (h==2 && (pos==posicoes[0] || pos==posicoes[1]))) continue;
            for(int k=inst->clientes[j].minDrones;k<=inst->numDrones;k++) {
                double t=inst->tempoDrone[j][k];if(!isfinite(t) || t<0) continue;
                copiarDecisoesCV(s,teste);
                memmove(teste->missaoDrone+pos+1,teste->missaoDrone+pos,(size_t)(nd-pos)*sizeof(MissaoDrone));
                teste->missaoDrone[pos]=(MissaoDrone){j,k,0,0};teste->numMissoesDrone++;
                if(!avaliarParcialCV(inst,teste)) return 0;
                double total=teste->tempoCaminhao+teste->tempoDrones;
                if(teste->makespan<valor-1e-9 ||
                   (fabs(teste->makespan-valor)<1e-9 && (total<soma-1e-9 ||
                    (fabs(total-soma)<1e-9 && rand()%2)))) {
                    copiarDecisoesCV(teste,melhor);valor=teste->makespan;soma=total;
                }
            }
        }
    }
    if(!isfinite(valor)) return 0;
    copiarDecisoesCV(melhor,s);return avaliarParcialCV(inst,s);
}

/* Melhora a rota reconstruida por inversoes 2-opt. */
static void polirRotaReconstrucaoCV(const Instancia *inst,Solucao *s)
{
    /* Passes limitados: custo previsivel por proposta, sem impedir pioras no SA. */
    for(int passe=0;passe<2;passe++) {
        bool mudou=false;
        for(int i=0;i<s->numMissoesCaminhao-1;i++)
            for(int j=i+1;j<s->numMissoesCaminhao;j++)
                if(deltaDoisOpt(inst,s,i,j)<-1e-9) {inverterTrecho(s->missaoCaminhao,i,j);mudou=true;}
        if(!mudou) break;
    }
}

/* Prepara uma copia e os vetores auxiliares de um movimento composto. */
int perturbarDoubleBridgeCV(const Instancia *inst,const Solucao *a,Solucao *b)
{
    if(!inst || !a || !b || a==b || !a->avaliacaoValida || a->numMissoesCaminhao<8 ||
       !b->missaoCaminhao || !b->missaoDrone || !b->prefixosDrone ||
       a->missaoCaminhao==b->missaoCaminhao || a->missaoDrone==b->missaoDrone) return 0;
    int n=a->numMissoesCaminhao,cortes[4];
    /* Escolha uniforme entre cortes separados por pelo menos duas visitas.
     * q[0]<...<q[3] em 1..n-4; cortes[i]=q[i]+i. */
    for(int i=0;i<4;i++) {
        int q,novo;
        do {
            q=1+rand()%(n-4);novo=1;
            for(int j=0;j<i;j++) if(cortes[j]==q) novo=0;
        } while(!novo);
        cortes[i]=q;
    }
    for(int i=1;i<4;i++) {
        int q=cortes[i],j=i;
        while(j>0 && cortes[j-1]>q) {cortes[j]=cortes[j-1];j--;}
        cortes[j]=q;
    }
    for(int i=0;i<4;i++) cortes[i]+=i;
    copiarDecisoesCV(a,b);
    int ini[5]={0,cortes[2],cortes[1],cortes[0],cortes[3]};
    int fim[5]={cortes[0],cortes[3],cortes[2],cortes[1],n};
    int destino=0;
    for(int bloco=0;bloco<5;bloco++)
        for(int i=ini[bloco];i<fim[bloco];i++) b->missaoCaminhao[destino++]=a->missaoCaminhao[i];
    polirRotaReconstrucaoCV(inst,b);
    return escalonarMissoesDrone(inst,b) && calcularMakespan(inst,b);
}

static int prepararMacroCV(const Instancia *inst,const Solucao *a,Solucao *b,
                          Solucao *teste,Solucao *melhor)
{
    if(!inst || inst->n<1 || !a || !b || a==b || !a->avaliacaoValida || !inst->clientes ||
       !b->missaoCaminhao || !b->missaoDrone || !b->prefixosDrone ||
       a->missaoCaminhao==b->missaoCaminhao || a->missaoDrone==b->missaoDrone) return 0;
    Instancia dimensoes={.n=inst->n,.numDrones=inst->numDrones};
    alocarSolucao(&dimensoes,teste);alocarSolucao(&dimensoes,melhor);
    if(!teste->missaoCaminhao || !teste->missaoDrone || !teste->prefixosDrone ||
       !melhor->missaoCaminhao || !melhor->missaoDrone || !melhor->prefixosDrone) return 0;
    copiarDecisoesCV(a,b);return 1;
}

/* Tenta trocar clientes entre os recursos preservando viabilidade. */
int trocarRecursosCV(const Instancia *inst,const Solucao *atual,Solucao *s)
{
    Solucao teste={0},melhor={0};int ok=0;int *grupo=NULL;
    if(!prepararMacroCV(inst,atual,s,&teste,&melhor)) goto fim;
    grupo=calloc((size_t)inst->n,sizeof *grupo);if(!grupo) goto fim;
    int ancora=-1,total=0;
    for(int i=0;i<s->numMissoesCaminhao;i++) {
        int j=s->missaoCaminhao[i].n;
        if(clientePodeUsarDrone(inst,j) && rand()%++total==0) ancora=j;
    }
    if(ancora<0 || !s->numMissoesDrone) {ok=escalonarMissoesDrone(inst,s)&&calcularMakespan(inst,s);goto fim;}
    /* Metade das propostas prioriza um local que efetivamente encurta a rota;
     * a outra metade conserva a ancora uniforme. */
    if(rand()%2) {
        double economia=0;
        for(int h=0;h<s->numMissoesCaminhao;h++) {
            int x=s->missaoCaminhao[h].n,anterior=0;double rota=0;bool viavel=true;
            if(!clientePodeUsarDrone(inst,x)) continue;
            for(int i=0;i<s->numMissoesCaminhao;i++) {
                int j=s->missaoCaminhao[i].n;
                if(inst->clientes[j].x==inst->clientes[x].x && inst->clientes[j].y==inst->clientes[x].y) {
                    if(!clientePodeUsarDrone(inst,j)) {viavel=false;break;}
                } else {rota+=tempoTrecho(inst,anterior,j);anterior=j;}
            }
            rota+=tempoTrecho(inst,anterior,0);
            double ganho=atual->tempoCaminhao-rota;
            if(viavel && ganho>economia+1e-9) {economia=ganho;ancora=x;}
        }
    }
    /* Um local inteiro pode conter mais clientes que a fracao de um LNS. */
    bool completo=true;
    for(int i=0;i<s->numMissoesCaminhao;i++) {
        int j=s->missaoCaminhao[i].n;
        if(inst->clientes[j].x==inst->clientes[ancora].x && inst->clientes[j].y==inst->clientes[ancora].y) {
            if(!clientePodeUsarDrone(inst,j)) completo=false;
            grupo[j]=1;
        }
    }
    if(!completo) {memset(grupo,0,(size_t)inst->n*sizeof *grupo);grupo[ancora]=1;}
    int tamanhoGrupo=0;for(int j=1;j<inst->n;j++) tamanhoGrupo+=grupo[j];
    if(tamanhoGrupo==1 && rand()%2) {
        int alvoGrupo=2+rand()%3;
        while(tamanhoGrupo<alvoGrupo) {
            int proximo=-1;double distancia=INFINITY;
            for(int i=0;i<s->numMissoesCaminhao;i++) {
                int j=s->missaoCaminhao[i].n;
                if(grupo[j] || !clientePodeUsarDrone(inst,j)) continue;
                double d=fabs(inst->clientes[j].x-inst->clientes[ancora].x)+fabs(inst->clientes[j].y-inst->clientes[ancora].y);
                if(d<distancia || (d==distancia && rand()%2)) {distancia=d;proximo=j;}
            }
            if(proximo<0) break;
            grupo[proximo]=1;tamanhoGrupo++;
        }
    }
    int nc=0;
    double carga=0;
    for(int i=0;i<s->numMissoesCaminhao;i++) {
        int j=s->missaoCaminhao[i].n;
        if(grupo[j]) carga+=cargaMinimaClienteCV(inst,j);
        else s->missaoCaminhao[nc++]=s->missaoCaminhao[i];
    }
    s->numMissoesCaminhao=nc;
    for(int i=0;i<s->numMissoesDrone;i++) carga+=cargaMinimaClienteCV(inst,s->missaoDrone[i].cliente);
    double alvo=fmin(atual->makespan,custoRotaMelhoria(inst,s));
    /* Pelo menos um retorno, depois libera carga suficiente para a meta estimada.
     * 20% de escolhas uniformes evitam uma unica regra de retorno. */
    int retornados=0;
    while(s->numMissoesDrone && (!retornados || carga>inst->numDrones*alvo)) {
        int escolhido=rand()%s->numMissoesDrone;
        if(rand()%5) {
            double maior=-INFINITY;
            for(int i=0;i<s->numMissoesDrone;i++) {
                int j=s->missaoDrone[i].cliente;double delta;
                melhorPosicaoCaminhaoCV(inst,s,j,&delta);
                double ganho=cargaMinimaClienteCV(inst,j)/(1.0+fmax(0,delta));
                if(ganho>maior) {maior=ganho;escolhido=i;}
            }
        }
        int j=s->missaoDrone[escolhido].cliente;double delta;
        int pos=melhorPosicaoCaminhaoCV(inst,s,j,&delta);inserirCaminhaoCV(s,j,pos);
        carga-=cargaMinimaClienteCV(inst,j);
        memmove(s->missaoDrone+escolhido,s->missaoDrone+escolhido+1,
                (size_t)(s->numMissoesDrone-escolhido-1)*sizeof(MissaoDrone));
        s->numMissoesDrone--;retornados++;
        alvo=fmin(atual->makespan,custoRotaMelhoria(inst,s));
    }
    /* A carga minima e um incumbente de reparo, nunca uma poda de quantidades. */
    for(int i=0;i<s->numMissoesDrone;i++)
        s->missaoDrone[i].qtdDrones=menorCargaKCV(inst,s->missaoDrone[i].cliente);
    if(!avaliarParcialCV(inst,s)) goto fim;
    int inicio=rand()%(inst->n-1)+1;
    for(int h=0;h<inst->n-1;h++) {
        int j=1+(inicio-1+h)%(inst->n-1);
        if(grupo[j] && !inserirReconstrucaoCV(inst,s,&teste,&melhor,j,1)) goto fim;
    }
    polirRotaReconstrucaoCV(inst,s);
    ok=escalonarMissoesDrone(inst,s)&&calcularMakespan(inst,s);
fim:
    free(grupo);liberarSolucao(&teste);liberarSolucao(&melhor);return ok;
}

/* Remove uma fracao dos clientes e os reinsere nos recursos. */
int reconstruirParcialCV(const Instancia *inst,const Solucao *atual,Solucao *s,
                        double minimo,double maximo)
{
    Solucao teste={0},melhor={0};int ok=0;int *removidos=NULL,*lista=NULL;
    if(!isfinite(minimo) || !isfinite(maximo) || minimo<=0 || minimo>maximo || maximo>1) return 0;
    if(!prepararMacroCV(inst,atual,s,&teste,&melhor)) goto fim;
    if(inst->n<=1) {ok=escalonarMissoesDrone(inst,s)&&calcularMakespan(inst,s);goto fim;}
    removidos=calloc((size_t)inst->n,sizeof *removidos);
    lista=malloc((size_t)inst->n*sizeof *lista);if(!removidos || !lista) goto fim;
    double fracao=minimo+(maximo-minimo)*(double)rand()/((double)RAND_MAX+1.0);
    int alvo=(int)ceil(fracao*(inst->n-1));if(alvo<1) alvo=1;
    int modo=rand()%3,ancora=1+rand()%(inst->n-1);
    for(int h=0;h<alvo;h++) {
        int j=0,total=0;double maior=-INFINITY;
        for(int x=1;x<inst->n;x++) if(!removidos[x]) {
            if(!modo) {if(rand()%++total==0) j=x;continue;}
            double valor;
            if(modo==1) valor=-fabs(inst->clientes[x].x-inst->clientes[ancora].x)-fabs(inst->clientes[x].y-inst->clientes[ancora].y);
            else {
                valor=-1;
                for(int i=0;i<atual->numMissoesCaminhao;i++) if(atual->missaoCaminhao[i].n==x) {
                    int a=i?atual->missaoCaminhao[i-1].n:0;
                    int b=i+1<atual->numMissoesCaminhao?atual->missaoCaminhao[i+1].n:0;
                    valor=tempoTrecho(inst,a,x)+tempoTrecho(inst,x,b)-tempoTrecho(inst,a,b);
                }
                for(int i=0;i<atual->numMissoesDrone;i++) if(atual->missaoDrone[i].cliente==x)
                    valor=cargaMinimaClienteCV(inst,x)/fmax(1,inst->numDrones);
            }
            if(valor>maior || (valor==maior && rand()%2)) {maior=valor;j=x;}
        }
        removidos[j]=1;lista[h]=j;
    }
    int nc=0,nd=0;
    for(int i=0;i<s->numMissoesCaminhao;i++) if(!removidos[s->missaoCaminhao[i].n]) s->missaoCaminhao[nc++]=s->missaoCaminhao[i];
    for(int i=0;i<s->numMissoesDrone;i++) if(!removidos[s->missaoDrone[i].cliente]) s->missaoDrone[nd++]=s->missaoDrone[i];
    s->numMissoesCaminhao=nc;s->numMissoesDrone=nd;
    for(int i=alvo-1;i>0;i--) {int j=rand()%(i+1),aux=lista[i];lista[i]=lista[j];lista[j]=aux;}
    if(!avaliarParcialCV(inst,s)) goto fim;
    for(int i=0;i<alvo;i++) if(!inserirReconstrucaoCV(inst,s,&teste,&melhor,lista[i],-1)) goto fim;
    polirRotaReconstrucaoCV(inst,s);
    ok=escalonarMissoesDrone(inst,s)&&calcularMakespan(inst,s);
fim:
    free(removidos);free(lista);liberarSolucao(&teste);liberarSolucao(&melhor);return ok;
}

/* Tempo da rota eliminando os marcados e, opcionalmente, uma coordenada. */
static double rotaSemGrupoCV(const Instancia *in,const Solucao *a,const bool *rem,
                            int ancora)
{
    int anterior=0;double total=0;
    for(int i=0;i<a->numMissoesCaminhao;i++) {
        int j=a->missaoCaminhao[i].n;
        if(rem[j] || (ancora>0 && in->clientes[j].x==in->clientes[ancora].x &&
                     in->clientes[j].y==in->clientes[ancora].y)) continue;
        total+=tempoTrecho(in,anterior,j);anterior=j;
    }
    return total+tempoTrecho(in,anterior,0);
}

/* Reinsercao exaustiva local, sempre pelo makespan do cronograma completo
 * da atribuicao parcial. -1 significa prazo, 0 erro, 1 cliente inserido. */
static int inserirDronePerturbacaoCV(const Instancia *in,Solucao *s,Solucao *teste,
                                    Solucao *melhor,int cliente,double prazo,
                                    ResultadoPerturbacaoRecursos *r)
{
    double valor=INFINITY,soma=INFINITY;int nd=s->numMissoesDrone;
    for(int pos=0;pos<=nd;pos++) for(int k=1;k<=in->numDrones;k++) {
        if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;return -1;}
        double t=in->tempoDrone[cliente][k];if(!isfinite(t) || t<0) continue;
        copiarDecisoesCV(s,teste);
        memmove(teste->missaoDrone+pos+1,teste->missaoDrone+pos,(size_t)(nd-pos)*sizeof(MissaoDrone));
        teste->missaoDrone[pos]=(MissaoDrone){cliente,k,0,0};teste->numMissoesDrone++;
        if(!avaliarParcialCV(in,teste)) return 0;
        r->avaliacoesInsercao++;
        double total=teste->tempoCaminhao+teste->tempoDrones;
        if(teste->makespan<valor-1e-9 || (fabs(teste->makespan-valor)<=1e-9 &&
           (total<soma-1e-9 || (fabs(total-soma)<=1e-9 && rand()%2)))) {
            copiarDecisoesCV(teste,melhor);valor=teste->makespan;soma=total;
        }
    }
    if(!isfinite(valor)) return 0;
    copiarDecisoesCV(melhor,s);return avaliarParcialCV(in,s);
}

static int perturbarRecursosInternoCV(const Instancia *in,const Solucao *a,Solucao *saida,double prazo,
                                     bool permitirRetorno,ResultadoPerturbacaoRecursos *resultado)
{
    ResultadoPerturbacaoRecursos local={0},*r=resultado?resultado:&local;*r=local;
    if(!isfinite(prazo) || prazo<0) return 0;
    Solucao teste={0},melhorInsercao={0},trabalho={0};bool *rem=NULL;
    int *lista=NULL,selecionados=0,ok=0;bool temFinal=false;
    if(!prepararMacroCV(in,a,saida,&teste,&melhorInsercao)) goto fim;
    if(!escalonarMissoesDrone(in,saida) || !calcularMakespan(in,saida)) goto fim;
    if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
    Instancia dimensoes={.n=in->n,.numDrones=in->numDrones};
    alocarSolucao(&dimensoes,&trabalho);
    rem=calloc((size_t)in->n,sizeof(bool));lista=malloc((size_t)in->n*sizeof(int));
    if(!rem || !lista || !trabalho.missaoCaminhao || !trabalho.missaoDrone || !trabalho.prefixosDrone) goto fim;
    int alvo=2+rand()%3;
    while(selecionados<alvo) {
        if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
        int escolhido=-1,total=0;double maior=-INFINITY;
        bool aleatorio=rand()%5==0;
        double antes=rotaSemGrupoCV(in,a,rem,-1);
        for(int i=0;i<a->numMissoesCaminhao;i++) {
            int j=a->missaoCaminhao[i].n;if(rem[j]) continue;
            bool primeiro=true,elegivel=true;
            for(int h=0;h<a->numMissoesCaminhao;h++) {
                int x=a->missaoCaminhao[h].n;
                if(in->clientes[x].x==in->clientes[j].x && in->clientes[x].y==in->clientes[j].y) {
                    if(h<i) primeiro=false;
                    if(!clientePodeUsarDrone(in,x)) elegivel=false;
                }
            }
            if(!primeiro || !elegivel) continue;
            double ganho=antes-rotaSemGrupoCV(in,a,rem,j);
            if(aleatorio) {if(rand()%++total==0) escolhido=j;}
            else if(ganho>maior+1e-9 || (fabs(ganho-maior)<=1e-9 && rand()%2)) {
                maior=ganho;escolhido=j;
            }
        }
        if(escolhido<0) break;
        for(int i=0;i<a->numMissoesCaminhao;i++) {
            int j=a->missaoCaminhao[i].n;
            if(!rem[j] && in->clientes[j].x==in->clientes[escolhido].x &&
               in->clientes[j].y==in->clientes[escolhido].y) {rem[j]=true;lista[selecionados++]=j;}
        }
    }
    r->selecionados=selecionados;
    if(selecionados<2) {ok=1;goto fim;}
    /* Ordem aleatoria de reinsercao; o mesmo grupo e usado nos dois cenarios. */
    for(int i=selecionados-1;i>0;i--) {int j=rand()%(i+1),t=lista[i];lista[i]=lista[j];lista[j]=t;}
    copiarDecisoesCV(a,&trabalho);int nc=0;
    for(int i=0;i<a->numMissoesCaminhao;i++) if(!rem[a->missaoCaminhao[i].n])
        trabalho.missaoCaminhao[nc++]=a->missaoCaminhao[i];
    trabalho.numMissoesCaminhao=nc;
    /* Um retorno candidato: maior carga efetiva liberada / custo de insercao.
     * E apenas um ranking; a escolha final compara makespans reais dos cenarios. */
    int retorno=-1;double escore=-INFINITY;
    for(int i=0;permitirRetorno && i<a->numMissoesDrone;i++) {
        MissaoDrone m=a->missaoDrone[i];double delta;
        melhorPosicaoCaminhaoCV(in,&trabalho,m.cliente,&delta);
        double valor=m.qtdDrones*(m.tempoFim-m.tempoInicio)/(1+fmax(0,delta));
        if(valor>escore) {escore=valor;retorno=i;}
    }
    for(int cenario=0;cenario<(retorno<0?1:2);cenario++) {
        if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;break;}
        copiarDecisoesCV(a,&trabalho);nc=0;
        for(int i=0;i<a->numMissoesCaminhao;i++) if(!rem[a->missaoCaminhao[i].n])
            trabalho.missaoCaminhao[nc++]=a->missaoCaminhao[i];
        trabalho.numMissoesCaminhao=nc;
        if(cenario) {
            int j=trabalho.missaoDrone[retorno].cliente;double delta;
            memmove(trabalho.missaoDrone+retorno,trabalho.missaoDrone+retorno+1,
                    (size_t)(trabalho.numMissoesDrone-retorno-1)*sizeof(MissaoDrone));
            trabalho.numMissoesDrone--;
            int pos=melhorPosicaoCaminhaoCV(in,&trabalho,j,&delta);inserirCaminhaoCV(&trabalho,j,pos);
        }
        if(!avaliarParcialCV(in,&trabalho)) goto fim;
        bool completo=true;
        for(int i=0;i<selecionados;i++) {
            int status=inserirDronePerturbacaoCV(in,&trabalho,&teste,&melhorInsercao,lista[i],prazo,r);
            if(status==0) goto fim;
            if(status<0) {completo=false;break;}
        }
        if(!completo) break;
        polirRotaReconstrucaoCV(in,&trabalho);
        if(!escalonarMissoesDrone(in,&trabalho) || !calcularMakespan(in,&trabalho)) goto fim;
        double soma=trabalho.tempoCaminhao+trabalho.tempoDrones;
        bool melhor=!temFinal || trabalho.makespan<saida->makespan-1e-9 ||
            (fabs(trabalho.makespan-saida->makespan)<=1e-9 &&
             soma<saida->tempoCaminhao+saida->tempoDrones-1e-9);
        if(melhor) {
            copiarDecisoesCV(&trabalho,saida);
            if(!escalonarMissoesDrone(in,saida) || !calcularMakespan(in,saida)) goto fim;
            temFinal=true;r->paraDrones=selecionados;r->paraCaminhao=cenario?1:0;r->mudou=true;
        }
    }
    ok=1;
fim:
    free(rem);free(lista);liberarSolucao(&trabalho);liberarSolucao(&teste);liberarSolucao(&melhorInsercao);
    return ok;
}

int perturbarRecursosCV(const Instancia *in,const Solucao *a,Solucao *saida,double prazo,
                       ResultadoPerturbacaoRecursos *resultado)
{
    return perturbarRecursosInternoCV(in,a,saida,prazo,true,resultado);
}

int perturbarCaminhaoParaDronesCV(const Instancia *in,const Solucao *a,Solucao *saida,double prazo,
                                 ResultadoPerturbacaoRecursos *resultado)
{
    return perturbarRecursosInternoCV(in,a,saida,prazo,false,resultado);
}

/* Duas classes de alternativa, para nao contar slots equivalentes como
 * segunda opcao: melhor caminhao e melhor configuracao/slot dos drones. */
static int opcoesRegretCV(const Instancia *in,const Solucao *s,int cliente,
                         Solucao *teste,Solucao *caminhao,Solucao *drone,
                         double *ct,double *cd,double prazo,bool todosSlots,
                         ResultadoRegretCV *r)
{
    if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;return -1;}
    double delta;int pos=melhorPosicaoCaminhaoCV(in,s,cliente,&delta);
    copiarDecisoesCV(s,caminhao);inserirCaminhaoCV(caminhao,cliente,pos);
    if(!avaliarParcialCV(in,caminhao)) return 0;
    r->avaliacoes++;*ct=caminhao->makespan;*cd=INFINITY;
    double soma=INFINITY;
    if(clientePodeUsarDrone(in,cliente)) {
        int nd=s->numMissoesDrone,posicoes[3]={0,nd,rand()%(nd+1)};
        int totalSlots=todosSlots?nd+1:3;
        for(int h=0;h<totalSlots;h++) {
            int p=todosSlots?h:posicoes[h];
            if(!todosSlots && ((h==1 && p==posicoes[0]) ||
               (h==2 && (p==posicoes[0] || p==posicoes[1])))) continue;
            for(int k=1;k<=in->numDrones;k++) {
                if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;return -1;}
                double duracao=in->tempoDrone[cliente][k];if(!isfinite(duracao) || duracao<0) continue;
                copiarDecisoesCV(s,teste);
                memmove(teste->missaoDrone+p+1,teste->missaoDrone+p,(size_t)(nd-p)*sizeof(MissaoDrone));
                teste->missaoDrone[p]=(MissaoDrone){cliente,k,0,0};teste->numMissoesDrone++;
                if(!avaliarParcialCV(in,teste)) return 0;
                r->avaliacoes++;double total=teste->tempoCaminhao+teste->tempoDrones;
                if(teste->makespan<*cd-1e-9 || (fabs(teste->makespan-*cd)<=1e-9 &&
                   (total<soma-1e-9 || (fabs(total-soma)<=1e-9 && rand()%2)))) {
                    copiarDecisoesCV(teste,drone);
                    /* A decisao copiada sera usada depois de recachear; preserva os custos. */
                    drone->makespan=teste->makespan;drone->tempoCaminhao=teste->tempoCaminhao;
                    drone->tempoDrones=teste->tempoDrones;
                    *cd=teste->makespan;soma=total;
                }
            }
        }
    }
    return 1;
}

int perturbarBlocoDroneCV(const Instancia *in,const Solucao *a,Solucao *saida,
                         double prazo,ResultadoRegretCV *resultado)
{
    ResultadoRegretCV local={0},*r=resultado?resultado:&local;*r=local;
    Solucao trabalho={0},teste={0},melhor={0};int ok=0;
    int lista[5],*rem=NULL;
    if(!isfinite(prazo) || prazo<0) return 0;
    if(!prepararMacroCV(in,a,saida,&teste,&melhor)) goto fim;
    if(!escalonarMissoesDrone(in,saida) || !calcularMakespan(in,saida)) goto fim;
    if(a->numMissoesDrone<2) {ok=1;goto fim;}
    if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
    Instancia dim={.n=in->n,.numDrones=in->numDrones};alocarSolucao(&dim,&trabalho);
    if(!trabalho.missaoCaminhao || !trabalho.missaoDrone || !trabalho.prefixosDrone) goto fim;
    rem=calloc((size_t)in->n,sizeof(int));if(!rem) goto fim;
    int alvo=2+rand()%4;if(alvo>a->numMissoesDrone) alvo=a->numMissoesDrone;
    /* A primeira missao determina Cmax. As seguintes combinam termino,
     * espera desde zero (todas liberadas no deposito) e pequeno ruido. */
    for(int h=0;h<alvo;h++) {
        int escolhido=-1;double valor=-INFINITY;
        for(int i=0;i<a->numMissoesDrone;i++) if(!rem[a->missaoDrone[i].cliente]) {
            MissaoDrone m=a->missaoDrone[i];
            double v=m.tempoFim;
            if(h) v+=m.tempoInicio+.25*a->tempoDrones*(double)rand()/((double)RAND_MAX+1);
            if(v>valor) {valor=v;escolhido=i;}
        }
        lista[h]=a->missaoDrone[escolhido].cliente;rem[lista[h]]=1;
    }
    r->removidos=r->removidosDrones=alvo;
    for(int i=alvo-1;i>0;i--) {int j=rand()%(i+1),t=lista[i];lista[i]=lista[j];lista[j]=t;}
    copiarDecisoesCV(a,&trabalho);trabalho.numMissoesDrone=0;
    for(int i=0;i<a->numMissoesDrone;i++) if(!rem[a->missaoDrone[i].cliente])
        trabalho.missaoDrone[trabalho.numMissoesDrone++]=a->missaoDrone[i];
    for(int h=0;h<alvo;h++) {
        int cliente=lista[h],empates=0;double valor=INFINITY,drone=INFINITY,carga=INFINITY;
        for(int p=0;p<=trabalho.numMissoesDrone;p++)
            for(int k=in->clientes[cliente].minDrones;k<=in->numDrones;k++) {
                if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
                double t=in->tempoDrone[cliente][k];if(!isfinite(t) || t<0) continue;
                copiarDecisoesCV(&trabalho,&teste);
                memmove(teste.missaoDrone+p+1,teste.missaoDrone+p,
                        (size_t)(teste.numMissoesDrone-p)*sizeof(MissaoDrone));
                teste.missaoDrone[p]=(MissaoDrone){.cliente=cliente,.qtdDrones=k};
                teste.numMissoesDrone++;r->avaliacoes++;
                if(!avaliarParcialCV(in,&teste)) goto fim;
                bool melhorou=teste.makespan<valor-1e-9 ||
                    (fabs(teste.makespan-valor)<=1e-9 && teste.tempoDrones<drone-1e-9) ||
                    (fabs(teste.makespan-valor)<=1e-9 && fabs(teste.tempoDrones-drone)<=1e-9 && k*t<carga-1e-9);
                bool igual=fabs(teste.makespan-valor)<=1e-9 && fabs(teste.tempoDrones-drone)<=1e-9 && fabs(k*t-carga)<=1e-9;
                if(melhorou) empates=1;
                if(melhorou || (igual && rand()%++empates==0)) {
                    valor=teste.makespan;drone=teste.tempoDrones;carga=k*t;
                    copiarDecisoesCV(&teste,&melhor);
                }
            }
        if(!isfinite(valor)) goto fim;
        copiarDecisoesCV(&melhor,&trabalho);r->inseridos++;
    }
    if(!escalonarMissoesDrone(in,&trabalho) || !calcularMakespan(in,&trabalho)) goto fim;
    for(int i=0;i<a->numMissoesDrone;i++)
        if(a->missaoDrone[i].cliente!=trabalho.missaoDrone[i].cliente ||
           a->missaoDrone[i].qtdDrones!=trabalho.missaoDrone[i].qtdDrones) r->mudou=true;
    copiarDecisoesCV(&trabalho,saida);
    ok=escalonarMissoesDrone(in,saida) && calcularMakespan(in,saida);
fim:
    free(rem);liberarSolucao(&trabalho);liberarSolucao(&teste);liberarSolucao(&melhor);return ok;
}

static int reconstruirParcialRegretInternoCV(const Instancia *in,const Solucao *a,Solucao *saida,
                              double minimo,double maximo,bool regret,double prazo,
                              bool todosSlots,int limiteRemocao,ResultadoRegretCV *resultado)
{
    ResultadoRegretCV local={0},*r=resultado?resultado:&local;*r=local;
    if(!isfinite(minimo) || !isfinite(maximo) || minimo<=0 || minimo>maximo || maximo>1 ||
       !isfinite(prazo) || prazo<0) return 0;
    Solucao teste={0},caminhao={0},drone={0},trabalho={0},escolhida={0};
    int *rem=NULL,*lista=NULL,ok=0;
    if(!prepararMacroCV(in,a,saida,&teste,&caminhao)) goto fim;
    if(!escalonarMissoesDrone(in,saida) || !calcularMakespan(in,saida)) goto fim;
    if(in->n<=1) {ok=1;goto fim;}
    if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
    Instancia dim={.n=in->n,.numDrones=in->numDrones};
    alocarSolucao(&dim,&drone);alocarSolucao(&dim,&trabalho);alocarSolucao(&dim,&escolhida);
    if(!drone.missaoCaminhao || !drone.missaoDrone || !drone.prefixosDrone ||
       !trabalho.missaoCaminhao || !trabalho.missaoDrone || !trabalho.prefixosDrone ||
       !escolhida.missaoCaminhao || !escolhida.missaoDrone || !escolhida.prefixosDrone) goto fim;
    rem=calloc((size_t)in->n,sizeof(int));lista=malloc((size_t)in->n*sizeof(int));
    if(!rem || !lista) goto fim;
    double fracao=minimo+(maximo-minimo)*(double)rand()/((double)RAND_MAX+1.0);
    int alvo=(int)ceil(fracao*(in->n-1));if(alvo<1) alvo=1;
    if(limiteRemocao>0 && alvo>limiteRemocao) alvo=limiteRemocao;
    int modo=rand()%3,ancora=1+rand()%(in->n-1);
    /* Mesma selecao aleatoria/proximidade/contribuicao da reconstrucao da base. */
    for(int h=0;h<alvo;h++) {
        if(prazo>0 && relogioSA()>=prazo) {r->interrompida=true;ok=1;goto fim;}
        int j=0,total=0;double maior=-INFINITY;
        for(int x=1;x<in->n;x++) if(!rem[x]) {
            if(!modo) {if(rand()%++total==0) j=x;continue;}
            double valor;
            if(modo==1) valor=-fabs(in->clientes[x].x-in->clientes[ancora].x)-fabs(in->clientes[x].y-in->clientes[ancora].y);
            else {
                valor=-1;
                for(int i=0;i<a->numMissoesCaminhao;i++) if(a->missaoCaminhao[i].n==x) {
                    int ant=i?a->missaoCaminhao[i-1].n:0;
                    int prox=i+1<a->numMissoesCaminhao?a->missaoCaminhao[i+1].n:0;
                    valor=tempoTrecho(in,ant,x)+tempoTrecho(in,x,prox)-tempoTrecho(in,ant,prox);
                }
                for(int i=0;i<a->numMissoesDrone;i++) if(a->missaoDrone[i].cliente==x)
                    valor=cargaMinimaClienteCV(in,x)/fmax(1,in->numDrones);
            }
            if(valor>maior || (valor==maior && rand()%2)) {maior=valor;j=x;}
        }
        rem[j]=1;lista[h]=j;
    }
    r->removidos=alvo;r->hashRemocao=14695981039346656037ULL;
    for(int j=1;j<in->n;j++) if(rem[j]) r->hashRemocao=(r->hashRemocao^(unsigned)j)*1099511628211ULL;
    copiarDecisoesCV(a,&trabalho);int nc=0,nd=0;
    for(int i=0;i<a->numMissoesCaminhao;i++) {
        if(rem[a->missaoCaminhao[i].n]) r->removidosCaminhao++;
        else trabalho.missaoCaminhao[nc++]=a->missaoCaminhao[i];
    }
    for(int i=0;i<a->numMissoesDrone;i++) {
        if(rem[a->missaoDrone[i].cliente]) r->removidosDrones++;
        else trabalho.missaoDrone[nd++]=a->missaoDrone[i];
    }
    trabalho.numMissoesCaminhao=nc;trabalho.numMissoesDrone=nd;
    for(int i=alvo-1;i>0;i--) {int j=rand()%(i+1),aux=lista[i];lista[i]=lista[j];lista[j]=aux;}
    if(!avaliarParcialCV(in,&trabalho)) goto fim;
    int pendentes=alvo;
    while(pendentes) {
        int escolhido=-1,melhoresOpcoes=3;double maiorRegret=-1,menor=INFINITY,menorSoma=INFINITY;
        for(int i=0;i<(regret?pendentes:1);i++) {
            int j=lista[i];double ct,cd;
            int status=opcoesRegretCV(in,&trabalho,j,&teste,&caminhao,&drone,&ct,&cd,prazo,todosSlots,r);
            if(status==0) goto fim;
            if(status<0) {ok=1;goto fim;}
            int opcoes=isfinite(cd)?2:1;bool usarDrone=false;
            double somaT=caminhao.tempoCaminhao+caminhao.tempoDrones;
            if(opcoes==2) {
                double somaD=drone.tempoCaminhao+drone.tempoDrones;
                usarDrone=cd<ct-1e-9 || (fabs(cd-ct)<=1e-9 &&
                    (somaD<somaT-1e-9 || (fabs(somaD-somaT)<=1e-9 && rand()%2)));
            }
            Solucao *melhor=usarDrone?&drone:&caminhao;
            double c1=fmin(ct,cd),rg=opcoes==2?fabs(cd-ct):0;
            double soma=melhor->tempoCaminhao+melhor->tempoDrones;
            bool preferir=escolhido<0 || opcoes<melhoresOpcoes ||
                (opcoes==melhoresOpcoes && (rg>maiorRegret+1e-9 ||
                 (fabs(rg-maiorRegret)<=1e-9 && (c1<menor-1e-9 ||
                  (fabs(c1-menor)<=1e-9 && (soma<menorSoma-1e-9 ||
                   (fabs(soma-menorSoma)<=1e-9 && rand()%2)))))));
            if(preferir) {
                escolhido=i;melhoresOpcoes=opcoes;maiorRegret=rg;menor=c1;menorSoma=soma;
                copiarDecisoesCV(melhor,&escolhida);
            }
        }
        if(r->inseridos==0) {
            r->primeiroCliente=lista[escolhido];r->primeirasOpcoes=melhoresOpcoes;r->primeiroRegret=maiorRegret;
        }
        copiarDecisoesCV(&escolhida,&trabalho);
        if(!avaliarParcialCV(in,&trabalho)) goto fim;
        memmove(lista+escolhido,lista+escolhido+1,(size_t)(pendentes-escolhido-1)*sizeof(int));
        pendentes--;r->inseridos++;
    }
    polirRotaReconstrucaoCV(in,&trabalho);
    if(!escalonarMissoesDrone(in,&trabalho) || !calcularMakespan(in,&trabalho)) goto fim;
    r->mudou=trabalho.numMissoesCaminhao!=a->numMissoesCaminhao || trabalho.numMissoesDrone!=a->numMissoesDrone;
    if(!r->mudou) {
        r->mudou=memcmp(trabalho.missaoCaminhao,a->missaoCaminhao,(size_t)a->numMissoesCaminhao*sizeof(Missao))!=0;
        for(int i=0;i<a->numMissoesDrone;i++)
            if(trabalho.missaoDrone[i].cliente!=a->missaoDrone[i].cliente ||
               trabalho.missaoDrone[i].qtdDrones!=a->missaoDrone[i].qtdDrones) r->mudou=true;
    }
    for(int i=0;i<trabalho.numMissoesDrone;i++) for(int j=0;j<a->numMissoesCaminhao;j++)
        if(trabalho.missaoDrone[i].cliente==a->missaoCaminhao[j].n) {r->paraDrones++;break;}
    for(int i=0;i<trabalho.numMissoesCaminhao;i++) for(int j=0;j<a->numMissoesDrone;j++)
        if(trabalho.missaoCaminhao[i].n==a->missaoDrone[j].cliente) {r->paraCaminhao++;break;}
    copiarDecisoesCV(&trabalho,saida);
    ok=escalonarMissoesDrone(in,saida) && calcularMakespan(in,saida);
fim:
    free(rem);free(lista);liberarSolucao(&teste);liberarSolucao(&caminhao);
    liberarSolucao(&drone);liberarSolucao(&trabalho);liberarSolucao(&escolhida);return ok;
}

int reconstruirParcialRegretCV(const Instancia *in,const Solucao *a,Solucao *saida,
                              double minimo,double maximo,bool regret,double prazo,
                              ResultadoRegretCV *resultado)
{
    return reconstruirParcialRegretInternoCV(in,a,saida,minimo,maximo,regret,prazo,
                                             false,0,resultado);
}

int reconstruirParcialRegretExpandidoCV(const Instancia *in,const Solucao *a,Solucao *saida,
                                        double minimo,double maximo,double prazo,
                                        ResultadoRegretCV *resultado)
{
    return reconstruirParcialRegretInternoCV(in,a,saida,minimo,maximo,true,prazo,
                                             true,5,resultado);
}

