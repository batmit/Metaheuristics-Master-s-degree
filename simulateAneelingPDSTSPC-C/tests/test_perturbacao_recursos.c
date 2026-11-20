#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"

static void preparar(Instancia *in,Solucao *a,Solucao *b,int agrupado) {
    *in=(Instancia){.n=agrupado?9:7,.numDrones=2,.truckSpeed=30};
    in->clientes=calloc((size_t)in->n,sizeof(Cliente));assert(in->clientes);
    int nc=in->n-3;
    for(int j=1;j<=nc;j++) in->clientes[j]=(Cliente){.x=agrupado?100:100*j,.elegivelDrone=true,.minDrones=1};
    for(int j=nc+1;j<in->n;j++) in->clientes[j]=(Cliente){.elegivelDrone=true,.minDrones=1};
    alocarInstancias(in);construirMatrizCaminhao(in);
    for(int j=1;j<=nc;j++) {in->tempoDrone[j][1]=20;in->tempoDrone[j][2]=10;}
    for(int k=1;k<=2;k++) {in->tempoDrone[nc+1][k]=100;in->tempoDrone[nc+2][k]=1;}
    *a=(Solucao){0};*b=(Solucao){0};alocarSolucao(in,a);alocarSolucao(in,b);
    a->numMissoesCaminhao=nc;a->numMissoesDrone=2;
    for(int j=1;j<=nc;j++) a->missaoCaminhao[j-1].n=j;
    a->missaoDrone[0]=(MissaoDrone){nc+1,1,0,100};a->missaoDrone[1]=(MissaoDrone){nc+2,1,0,1};
    assert(escalonarMissoesDrone(in,a) && calcularMakespan(in,a));
}
int main(void) {
    for(int agrupado=0;agrupado<=1;agrupado++) {
        Instancia in;Solucao a,b;preparar(&in,&a,&b,agrupado);
        Missao copia[6];memcpy(copia,a.missaoCaminhao,(size_t)a.numMissoesCaminhao*sizeof(Missao));
        int retornos=0;
        for(int seed=1;seed<=15;seed++) {
            ResultadoPerturbacaoRecursos r;srand((unsigned)seed);
            assert(perturbarRecursosCV(&in,&a,&b,0,&r));
            assert(r.mudou && !r.interrompida && r.avaliacoesInsercao>0);
            assert(agrupado?r.paraDrones==6:(r.paraDrones>=2 && r.paraDrones<=4));
            assert(calcularMakespan(&in,&b));
            int enviados=0,voltaram=0,nc=in.n-3;
            for(int i=0;i<b.numMissoesDrone;i++) enviados+=b.missaoDrone[i].cliente<=nc;
            for(int i=0;i<b.numMissoesCaminhao;i++) voltaram+=b.missaoCaminhao[i].n>nc;
            assert(enviados==r.paraDrones && voltaram==r.paraCaminhao && voltaram<=1);
            retornos+=voltaram;
            assert(memcmp(copia,a.missaoCaminhao,(size_t)a.numMissoesCaminhao*sizeof(Missao))==0);
            assert(a.numMissoesDrone==2 && a.missaoDrone[0].cliente==nc+1);
        }
        assert(retornos>0);
        ResultadoPerturbacaoRecursos r;
        for(int seed=1;seed<=8;seed++) {
            srand((unsigned)seed);
            assert(perturbarCaminhaoParaDronesCV(&in,&a,&b,0,&r));
            assert(r.mudou && r.paraDrones>=2 && r.paraCaminhao==0);
            assert(calcularMakespan(&in,&b));
            for(int i=0;i<a.numMissoesDrone;i++) {
                int encontrado=0;
                for(int j=0;j<b.numMissoesDrone;j++) encontrado+=b.missaoDrone[j].cliente==a.missaoDrone[i].cliente;
                assert(encontrado==1);
            }
            for(int i=0;i<b.numMissoesCaminhao;i++) assert(b.missaoCaminhao[i].n<=in.n-3);
        }
        if(agrupado) {
            /* BB ajusta quantidades de uma missao antiga sem devolver clientes. */
            int j=in.n-2;in.tempoDrone[j][2]=1;
            assert(perturbarCaminhaoParaDronesCV(&in,&a,&b,0,&r));
            double antes=b.makespan;ResultadoBB bb;
            assert(isfinite(escalonarMissoesDroneBBPrazo(&in,b.missaoDrone,b.numMissoesDrone,
                10000,b.tempoCaminhao,relogioSA()+1,&bb)));
            assert(escalonarMissoesDrone(&in,&b) && calcularMakespan(&in,&b));
            assert(b.makespan<antes && b.numMissoesCaminhao==0);
            in.tempoDrone[j][2]=100;
        }
        assert(perturbarRecursosCV(&in,&a,&b,relogioSA()-1,&r));
        assert(r.interrompida && !r.mudou && b.makespan==a.makespan);
        assert(!perturbarRecursosCV(&in,&a,&a,0,&r));
        assert(!perturbarRecursosCV(&in,&a,&b,-1,&r));
        if(agrupado) {
            /* Uma entrega inelegivel impede eliminar integralmente esse local. */
            in.clientes[1].elegivelDrone=false;
            assert(perturbarRecursosCV(&in,&a,&b,0,&r));assert(!r.mudou);
        }
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    /* Integracao do modo recursos e do combinado, observando transferencias. */
    for(int modo=3;modo<=6;modo++) {
        Instancia in;Solucao a,b;preparar(&in,&a,&b,1);
        ParametrosSA p=parametrosSARapido();EstatisticasSA e;
        p.estatisticas=&e;p.perturbacaoCaminhao=modo;p.tempInicial=10;p.tempFinal=.001;
        p.gatilhoFracaoT0=.99;p.reaquecimentoFracaoT0=1;p.niveisPerturbacao=1;p.saMax=1;p.alpha=.9;
        p.movimentosGrupo=false;
        p.trocasSimultaneas=false;p.reconstrucaoParcial=false;p.maxRetomadas=0;
        p.refinoFinalBB=false;p.limiteSegundos=0;p.niveisParada=0;srand(33);
        assert(simulatedAnnealing(&in,&a,&p));assert(calcularMakespan(&in,&a));
        assert(e.perturbacoesRecursos>0 && e.clientesParaDrones>=2 && e.reaquecimentosPerturbacao==0);
        assert(e.tentativasPerturbacao<=2);
        if(modo>=5) assert(e.clientesParaCaminhao==0);
        if(modo==6) assert(e.chamadasBBAposPerturbacao>0);
        else assert(e.chamadasBBAposPerturbacao==0);
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    return 0;
}
