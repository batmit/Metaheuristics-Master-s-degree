#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"

static void preparar(Instancia *in,Solucao *a,Solucao *b,int inelegivel) {
    *in=(Instancia){.n=4,.numDrones=1,.truckSpeed=30};
    in->clientes=calloc(4,sizeof(Cliente));assert(in->clientes);
    in->clientes[1]=(Cliente){.x=25,.elegivelDrone=!inelegivel,.minDrones=inelegivel?0:1};
    in->clientes[2]=(Cliente){.x=2,.elegivelDrone=true,.minDrones=1};
    in->clientes[3]=(Cliente){.x=1,.elegivelDrone=true,.minDrones=1};
    alocarInstancias(in);construirMatrizCaminhao(in);
    in->tempoDrone[1][1]=inelegivel?INFINITY:1;in->tempoDrone[2][1]=6;in->tempoDrone[3][1]=3;
    *a=(Solucao){0};*b=(Solucao){0};alocarSolucao(in,a);alocarSolucao(in,b);
    a->numMissoesCaminhao=2;a->missaoCaminhao[0].n=1;a->missaoCaminhao[1].n=2;
    a->numMissoesDrone=1;a->missaoDrone[0]=(MissaoDrone){3,1,0,3};
    assert(escalonarMissoesDrone(in,a) && calcularMakespan(in,a));
}
int main(void) {
    for(int inelegivel=0;inelegivel<=1;inelegivel++) {
        Instancia in;Solucao a,b;preparar(&in,&a,&b,inelegivel);
        double inicial=a.makespan;Missao copia[2];memcpy(copia,a.missaoCaminhao,sizeof copia);
        for(int seed=1;seed<=20;seed++) {
            ResultadoRegretCV g,r;srand((unsigned)seed);
            assert(reconstruirParcialRegretCV(&in,&a,&b,1,1,false,0,&g));
            assert(calcularMakespan(&in,&b));srand((unsigned)seed);
            assert(reconstruirParcialRegretCV(&in,&a,&b,1,1,true,0,&r));
            assert(calcularMakespan(&in,&b));
            assert(g.hashRemocao==r.hashRemocao && g.removidos==r.removidos);
            assert(r.removidos==3 && r.removidosCaminhao==2 && r.removidosDrones==1 && r.inseridos==3);
            assert(r.primeiroCliente==1);
            if(inelegivel) assert(r.primeirasOpcoes==1 && r.primeiroRegret==0);
            else {
                /* Na atribuicao vazia: cliente 1 custa 100 no caminhao e 1 nos
                 * drones; os outros regrets sao 8-6=2 e 4-3=1. */
                assert(r.primeirasOpcoes==2 && fabs(r.primeiroRegret-99)<1e-8);
            }
            assert(memcmp(copia,a.missaoCaminhao,sizeof copia)==0 && a.makespan==inicial);
        }
        ResultadoRegretCV r;
        assert(reconstruirParcialRegretCV(&in,&a,&b,1,1,true,relogioSA()-1,&r));
        assert(r.interrompida && !r.mudou && b.makespan==a.makespan);
        assert(!reconstruirParcialRegretCV(&in,&a,&a,1,1,true,0,&r));
        assert(!reconstruirParcialRegretCV(&in,&a,&b,0,1,true,0,&r));
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    for(int modo=7;modo<=8;modo++) {
        Instancia in;Solucao a,b;preparar(&in,&a,&b,0);double inicial=a.makespan;
        ParametrosSA p=parametrosSARapido();EstatisticasSA e;
        p.estatisticas=&e;p.perturbacaoCaminhao=modo;p.tempInicial=10;p.tempFinal=.001;
        p.gatilhoFracaoT0=.99;p.reaquecimentoFracaoT0=1;p.niveisPerturbacao=1;
        p.fracaoMinima=p.fracaoMaxima=1;p.saMax=5;p.alpha=.8;
        p.trocasSimultaneas=false;p.reconstrucaoParcial=false;p.maxRetomadas=0;
        p.refinoFinalBB=false;p.limiteSegundos=0;p.niveisParada=0;srand(42);
        assert(simulatedAnnealing(&in,&a,&p));assert(calcularMakespan(&in,&a));
        assert(a.makespan<=inicial && e.tentativasPerturbacao<=2);
        assert(e.chamadasReparoRegret>0 && e.avaliacoesReparoRegret>0 && e.reaquecimentosPerturbacao==0);
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    return 0;
}
