#include "../SA.h"
#include "../lerInstancias.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static void gatilhoPadrao(void)
{
    Instancia in={.n=3,.numCaminhoes=2,.numDrones=1,.truckSpeed=30};
    Solucao s={0};
    in.clientes=calloc(3,sizeof *in.clientes);assert(in.clientes);
    assert(construirMatrizCaminhao(&in) && alocarTempoDrone(&in));
    assert(alocarSolucao(&in,&s) && construirSolucaoInicial(&in,&s));
    int tentativas[]={499,500,1000};
    for (int i=0;i<3;++i) {
        ParametrosSA p=parametrosSAPadrao();EstatisticasSA e={0};
        p.saMax=tentativas[i];p.alpha=.1;p.tempInicial=10;p.tempFinal=2;p.estatisticas=&e;
        srand(42);assert(simulatedAnnealing(&in,&s,&p));
        assert(e.reparos==(unsigned)(tentativas[i]/500));
        assert(calcularMakespan(&in,&s) && s.makespan==0);
    }
    liberarSolucao(&s);liberarInstancia(&in);
}

static void sintetico(void)
{
    Instancia in={.n=4,.numCaminhoes=2,.numDrones=1,.truckSpeed=30};
    Solucao a={0},b={0};
    in.clientes=calloc(4,sizeof *in.clientes);assert(in.clientes);
    in.clientes[1].x=25;in.clientes[2].x=2;in.clientes[3].x=1;
    assert(construirMatrizCaminhao(&in) && alocarTempoDrone(&in));
    in.tempoDrone[2][1]=6;in.tempoDrone[3][1]=3;
    assert(alocarSolucao(&in,&a) && alocarSolucao(&in,&b));
    assert(construirSolucaoInicial(&in,&a));
    ResultadoRegret r;
    /* Regret por recurso prioriza o inelegivel; por rota, dois caminhoes sao alternativas. */
    srand(42);assert(reconstruirParcialLNS(&in,&a,&b,1,1,REMOCAO_ALEATORIA,REPARO_REGRET_RECURSOS,&r));
    assert(r.primeiroCliente==1 && r.primeirasOpcoes==1);
    srand(42);assert(reconstruirParcialLNS(&in,&a,&b,1,1,REMOCAO_ALEATORIA,REPARO_REGRET_ROTAS2,&r));
    assert(r.primeiroCliente==2 && r.primeirasOpcoes==2 && fabs(r.primeiroRegret-2)<1e-8);
    srand(42);assert(reconstruirParcialLNS(&in,&a,&b,1,1,REMOCAO_ALEATORIA,REPARO_REGRET_ROTAS3,&r));
    assert(r.primeiroCliente==1 && r.primeirasOpcoes==2 && fabs(r.primeiroRegret)<1e-8);
    for (int rm=0;rm<=4;++rm) {
        unsigned long long hash=0;
        for (int rp=0;rp<=5;++rp) {
            srand(42);assert(reconstruirParcialLNS(&in,&a,&b,.5,.5,(RemocaoLNS)rm,(ReparoLNS)rp,&r));
            assert(calcularMakespan(&in,&b));
            assert(r.removidos==2 && r.inseridos==2);
            if (!rp) hash=r.hashRemocao;
            assert(hash==r.hashRemocao);
        }
    }
    assert(!reconstruirParcialLNS(&in,&a,&b,.1,.2,(RemocaoLNS)20,REPARO_ORDEM_ALEATORIA,&r));
    assert(!reconstruirParcialLNS(&in,&a,&b,.1,.2,REMOCAO_CRITICA,(ReparoLNS)20,&r));
    liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    /* Deposito apenas: nao sortear modulo zero. */
    in=(Instancia){.n=1,.numCaminhoes=2,.numDrones=1,.truckSpeed=30};
    in.clientes=calloc(1,sizeof *in.clientes);assert(in.clientes);
    assert(construirMatrizCaminhao(&in) && alocarTempoDrone(&in));
    assert(alocarSolucao(&in,&a) && alocarSolucao(&in,&b) && construirSolucaoInicial(&in,&a));
    assert(reconstruirParcialLNS(&in,&a,&b,1,1,REMOCAO_SEGMENTO,REPARO_REGRET_ROTAS3,&r));
    assert(calcularMakespan(&in,&b) && b.makespan==0 && r.removidos==0);
    liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
}
int main(int argc,char **argv)
{
    sintetico();
    gatilhoPadrao();
    if (argc==1) {puts("LNS sintetico: OK");return 0;}
    assert(argc==3);
    for (int frota=2;frota<=5;++frota) {
        Instancia in={0};Solucao a={0},b={0};
        assert(carregarInstancia(argv[1],argv[2],frota,&in));
        if (in.n<=31 && frota>3) {liberarInstancia(&in);break;}
        assert(alocarSolucao(&in,&a) && alocarSolucao(&in,&b) && construirSolucaoInicial(&in,&a));
        srand(42);
        /* Inclui atribuicoes drone e rotas vazias criadas por movimentos locais. */
        for (int i=0;i<80;++i) {
            int status=gerarVizinhoAvaliado(&in,&a,&b,NULL);assert(status>=0);
            if (status) assert(copiarSolucao(&in,&b,&a));
        }
        for (int rm=0;rm<=4;++rm) {
            unsigned long long hash=0;
            for (int rp=0;rp<=5;++rp) {
                ResultadoRegret r;double antes=a.makespan;
                srand(1234);assert(reconstruirParcialLNS(&in,&a,&b,.05,.15,(RemocaoLNS)rm,(ReparoLNS)rp,&r));
                assert(calcularMakespan(&in,&b) && calcularMakespan(&in,&a));
                assert(fabs(a.makespan-antes)<1e-8 && r.inseridos==r.removidos);
                assert(r.removidosCaminhao+r.removidosDrones==r.removidos);
                if (!rp) hash=r.hashRemocao;
                assert(hash==r.hashRemocao);
            }
        }
        liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);
    }
    puts("LNS oficial: OK");return 0;
}
