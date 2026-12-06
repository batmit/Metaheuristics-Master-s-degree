#include "../cv.h"
#include "../lerInstancias.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static void sintetico(void)
{
    for (int inelegivel=0;inelegivel<2;++inelegivel) {
        Instancia in={.n=4,.numCaminhoes=2,.numDrones=1,.truckSpeed=30};
        Solucao a={0},b={0};
        in.clientes=calloc(4,sizeof *in.clientes);assert(in.clientes);
        in.clientes[1].x=25;in.clientes[2].x=2;in.clientes[3].x=1;
        assert(construirMatrizCaminhao(&in) && alocarTempoDrone(&in));
        in.tempoDrone[1][1]=inelegivel?INFINITY:1;
        in.tempoDrone[2][1]=6;in.tempoDrone[3][1]=3;
        assert(alocarSolucao(&in,&a) && alocarSolucao(&in,&b));
        a.rotasCaminhao[0].rota[0]=1;a.rotasCaminhao[0].tamanho=1;
        a.rotasCaminhao[1].rota[0]=2;a.rotasCaminhao[1].tamanho=1;
        a.missaoDrone[0]=(MissaoDrone){3,1,0,0};a.numMissoesDrone=1;
        assert(escalonarMissoesDrone(&in,&a) && calcularMakespan(&in,&a));
        for (unsigned seed=1;seed<=30;++seed) {
            ResultadoRegret g,r;
            srand(seed);assert(reconstruirParcialRegret(&in,&a,&b,1,1,false,&g));
            assert(calcularMakespan(&in,&b));
            srand(seed);assert(reconstruirParcialRegret(&in,&a,&b,1,1,true,&r));
            assert(calcularMakespan(&in,&b));
            assert(g.hashRemocao==r.hashRemocao && r.removidos==3 && r.inseridos==3);
            assert(r.removidosCaminhao==2 && r.removidosDrones==1 && r.primeiroCliente==1);
            assert(r.primeirasOpcoes==(inelegivel?1:2));
            assert(fabs(r.primeiroRegret-(inelegivel?0:99))<1e-8);
            assert(a.rotasCaminhao[0].rota[0]==1 && a.rotasCaminhao[1].rota[0]==2);
            assert(a.numMissoesDrone==1 && a.missaoDrone[0].cliente==3);
        }
        assert(!reconstruirParcialRegret(&in,&a,&a,.05,.15,true,NULL));
        assert(!reconstruirParcialRegret(&in,&a,&b,0,.15,true,NULL));
        assert(!reconstruirParcialRegret(&in,&a,&b,.2,.1,true,NULL));
        assert(!reconstruirParcialRegret(&in,&a,&b,NAN,1,true,NULL));
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
}
int main(int argc,char **argv)
{
    sintetico();
    if (argc==1) {puts("Regret sintetico: OK");return 0;}
    assert(argc==3);
    for (int frota=2;frota<=5;++frota) {
        Instancia in={0};Solucao a={0},b={0};
        assert(carregarInstancia(argv[1],argv[2],frota,&in));
        if (in.n<=31 && frota>3) {liberarInstancia(&in);break;}
        assert(alocarSolucao(&in,&a) && alocarSolucao(&in,&b));
        assert(construirSolucaoInicial(&in,&a));
        for (unsigned seed=1;seed<=5;++seed) {
            ResultadoRegret g,r;double anterior=a.makespan;
            srand(seed);assert(reconstruirParcialRegret(&in,&a,&b,.05,.15,false,&g));
            assert(calcularMakespan(&in,&b));
            srand(seed);assert(reconstruirParcialRegret(&in,&a,&b,.05,.15,true,&r));
            assert(calcularMakespan(&in,&b));
            assert(g.hashRemocao==r.hashRemocao && g.removidos==r.removidos);
            assert(r.inseridos==r.removidos && a.makespan==anterior);
            assert(copiarSolucao(&in,&b,&a));
        }
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    puts("Regret oficial: OK");return 0;
}
