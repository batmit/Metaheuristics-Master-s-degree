#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"

int main(void) {
    Instancia in={.n=5,.numDrones=2,.truckSpeed=30};
    in.clientes=calloc(5,sizeof(Cliente));assert(in.clientes);
    for(int i=1;i<=3;i++) in.clientes[i]=(Cliente){.elegivelDrone=true,.minDrones=1};
    in.clientes[4].x=.1;alocarInstancias(&in);construirMatrizCaminhao(&in);
    for(int i=1;i<=3;i++) {in.tempoDrone[i][1]=i==3?3:2;in.tempoDrone[i][2]=INFINITY;}
    Solucao a={0},b={0};alocarSolucao(&in,&a);alocarSolucao(&in,&b);
    a.numMissoesCaminhao=1;a.missaoCaminhao[0].n=4;a.numMissoesDrone=3;
    for(int i=0;i<3;i++) a.missaoDrone[i]=(MissaoDrone){.cliente=i+1,.qtdDrones=1};
    assert(escalonarMissoesDrone(&in,&a) && calcularMakespan(&in,&a));
    assert(a.tempoDrones==5);MissaoDrone original[3];memcpy(original,a.missaoDrone,sizeof original);
    double melhor=5;
    for(int seed=1;seed<=30;seed++) {
        ResultadoRegretCV r;srand((unsigned)seed);
        assert(perturbarBlocoDroneCV(&in,&a,&b,0,&r));assert(calcularMakespan(&in,&b));
        assert(r.removidos>=2 && r.removidos<=3 && r.inseridos==r.removidos);
        assert(!r.removidosCaminhao && !r.paraCaminhao && !r.paraDrones);
        assert(b.numMissoesCaminhao==1 && b.missaoCaminhao[0].n==4 && b.tempoCaminhao==a.tempoCaminhao);
        assert(b.tempoDrones>=4);if(b.tempoDrones<melhor) melhor=b.tempoDrones;
        assert(memcmp(original,a.missaoDrone,sizeof original)==0 && a.makespan==5);
    }
    /* Com tempos 2,2,3 em dois drones, a ordem original custa 5; 3,2,2 custa 4. */
    assert(melhor==4);
    ResultadoRegretCV r;
    assert(perturbarBlocoDroneCV(&in,&a,&b,relogioSA()-1,&r));
    assert(r.interrompida && !r.mudou && b.makespan==a.makespan);
    assert(!perturbarBlocoDroneCV(&in,&a,&a,0,&r));
    assert(!perturbarBlocoDroneCV(&in,&a,&b,-1,&r));
    ParametrosSA p=parametrosSARapido();EstatisticasSA e;
    p.perturbacaoCaminhao=9;p.estatisticas=&e;p.saMax=1;p.alpha=.8;
    p.tempInicial=10;p.tempFinal=.001;p.limiteSegundos=0;p.niveisParada=0;
    p.niveisPerturbacao=1;p.gatilhoFracaoT0=.99;p.reaquecimentoFracaoT0=1;p.refinoFinalBB=false;
    p.maxRetomadas=0;p.trocasSimultaneas=false;p.reconstrucaoParcial=false;srand(42);
    assert(simulatedAnnealing(&in,&a,&p));assert(calcularMakespan(&in,&a));
    assert(a.makespan<=5 && e.tentativasPerturbacao<=2 && e.reaquecimentosPerturbacao==0);
    /* Com k=2 muito mais rapido, remover todas permite sair das quantidades
     * originais. Remover so duas pode conservar uma missao lenta: nao se
     * exige melhoria de toda proposta, mas o melhor reparo deve custar 3. */
    a.numMissoesCaminhao=1;a.missaoCaminhao[0].n=4;a.numMissoesDrone=3;
    for(int i=1;i<=3;i++) {
        in.tempoDrone[i][1]=100;in.tempoDrone[i][2]=1;
        a.missaoDrone[i-1]=(MissaoDrone){.cliente=i,.qtdDrones=1};
    }
    assert(escalonarMissoesDrone(&in,&a) && calcularMakespan(&in,&a));melhor=a.makespan;
    for(int seed=1;seed<=30;seed++) {
        srand((unsigned)seed);assert(perturbarBlocoDroneCV(&in,&a,&b,0,&r));
        assert(calcularMakespan(&in,&b));if(b.makespan<melhor) melhor=b.makespan;
    }
    assert(melhor==3);
    liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);return 0;
}
