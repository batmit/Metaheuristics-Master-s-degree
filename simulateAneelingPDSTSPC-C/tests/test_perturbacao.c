#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"

typedef struct Checagem {double melhor,temperatura;int aumentos,registros;} Checagem;
static void observar(const RegistroNivelSA *r,void *contexto) {
    Checagem *c=contexto;
    if(c->registros) {
        assert(r->melhor<=c->melhor+1e-8);
        c->aumentos+=r->temperatura>c->temperatura+1e-9;
    }
    c->melhor=r->melhor;c->temperatura=r->temperatura;c->registros++;
}
int main(void) {
    Instancia in={.n=13,.numDrones=2,.truckSpeed=30};
    in.clientes=calloc(13,sizeof(Cliente));assert(in.clientes);srand(77);
    for(int i=1;i<=10;i++) {in.clientes[i].x=rand()%100;in.clientes[i].y=rand()%100;}
    for(int i=11;i<=12;i++) in.clientes[i]=(Cliente){.elegivelDrone=true,.minDrones=1};
    alocarInstancias(&in);construirMatrizCaminhao(&in);
    for(int i=11;i<=12;i++) for(int k=1;k<=2;k++) in.tempoDrone[i][k]=1;
    Solucao a={0},b={0};alocarSolucao(&in,&a);alocarSolucao(&in,&b);
    a.numMissoesCaminhao=10;a.numMissoesDrone=2;
    for(int i=0;i<10;i++) a.missaoCaminhao[i].n=i+1;
    a.missaoDrone[0]=(MissaoDrone){11,1,0,1};a.missaoDrone[1]=(MissaoDrone){12,1,0,1};
    assert(escalonarMissoesDrone(&in,&a) && calcularMakespan(&in,&a));
    Missao copia[10];memcpy(copia,a.missaoCaminhao,sizeof copia);
    for(int tentativa=0;tentativa<100;tentativa++) {
        assert(perturbarDoubleBridgeCV(&in,&a,&b));
        assert(calcularMakespan(&in,&b));
        int visto[13]={0};
        for(int i=0;i<10;i++) visto[b.missaoCaminhao[i].n]++;
        for(int i=1;i<=10;i++) assert(visto[i]==1);
        for(int i=0;i<2;i++) {
            assert(b.missaoDrone[i].cliente==a.missaoDrone[i].cliente);
            assert(b.missaoDrone[i].qtdDrones==a.missaoDrone[i].qtdDrones);
            assert(b.missaoDrone[i].tempoInicio==a.missaoDrone[i].tempoInicio);
            assert(b.missaoDrone[i].tempoFim==a.missaoDrone[i].tempoFim);
        }
        assert(memcmp(copia,a.missaoCaminhao,sizeof copia)==0);
    }
    assert(!perturbarDoubleBridgeCV(&in,&a,&a));
    int antigo=a.numMissoesCaminhao;a.numMissoesCaminhao=7;
    assert(!perturbarDoubleBridgeCV(&in,&a,&b));a.numMissoesCaminhao=antigo;
    double inicial=a.makespan;
    for(int modo=1;modo<=2;modo++) {
        /* Restaura a mesma entrada e semente em cada teste. */
        memcpy(a.missaoCaminhao,copia,sizeof copia);
        a.numMissoesCaminhao=10;a.numMissoesDrone=2;
        a.missaoDrone[0]=(MissaoDrone){11,1,0,1};a.missaoDrone[1]=(MissaoDrone){12,1,0,1};
        assert(escalonarMissoesDrone(&in,&a) && calcularMakespan(&in,&a));
        ParametrosSA p=parametrosSARapido();EstatisticasSA e;Checagem c={0};
        p.perturbacaoCaminhao=modo;p.estatisticas=&e;p.saMax=10;p.alpha=.95;
        p.tempInicial=10;p.tempFinal=.001;p.limiteSegundos=0;p.niveisParada=0;
        p.refinoFinalBB=false;p.maxRetomadas=0;p.trocasSimultaneas=false;p.reconstrucaoParcial=false;
        p.observarNivel=observar;p.contextoObservador=&c;srand(42);
        assert(simulatedAnnealing(&in,&a,&p));
        assert(a.makespan<=inicial && e.tentativasPerturbacao<=2);
        assert(e.perturbacoesCaminhao>0 && e.perturbacoesCaminhao<=2);
        assert(c.aumentos==(int)e.reaquecimentosPerturbacao);
        assert((modo==1 && c.aumentos==0) || (modo==2 && c.aumentos>0 && c.aumentos<=2));
        assert(e.temperaturaFinal<=p.tempFinal && c.registros>20);
        assert(fabs(c.melhor-a.makespan)<1e-8);
    }
    liberarSolucao(&a);liberarSolucao(&b);liberarInstancia(&in);return 0;
}
