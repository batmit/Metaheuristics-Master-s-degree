/* SA uma vez; dois refinamentos independentes da mesma melhor solucao final. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "SA.h"
#include "lerInstancias.h"

static void emitir(const char *tratamento,const Solucao *s,double segundos,
                   const ResultadoBB *r) {
    printf("{\"tratamento\":\"%s\",\"makespan\":%.12g,\"caminhao\":%.12g,"
           "\"drone\":%.12g,\"segundos\":%.9g,\"nos\":%llu,\"motivo\":%d,"
           "\"lb_raiz\":%.12g,\"rota\":[",tratamento,s->makespan,s->tempoCaminhao,
           s->tempoDrones,segundos,r?r->nos:0,r?(int)r->motivo:0,r?r->limiteInferior:0);
    for(int j=0;j<s->numMissoesCaminhao;j++) printf("%s%d",j?",":"",s->missaoCaminhao[j].n);
    printf("],\"missoes\":[");
    for(int j=0;j<s->numMissoesDrone;j++) {
        MissaoDrone m=s->missaoDrone[j];
        printf("%s[%d,%d,%.12g,%.12g]",j?",":"",m.cliente,m.qtdDrones,m.tempoInicio,m.tempoFim);
    }
    printf("]}\n");fflush(stdout);
}

int main(int argc,char **argv) {
    if(argc!=5) return 2;
    char path[512];Instancia in={0};Solucao base={0},refinada={0};
    snprintf(path,sizeof path,"instances/pdstsp-c/%s/%s.txt",argv[1],argv[2]);
    if(!lerInstancia(path,&in)) return 3;
    alocarInstancias(&in);construirMatrizCaminhao(&in);
    snprintf(path,sizeof path,"instances/pdstsp-c/%s/tau_kj_%s.txt",argv[1],argv[2]);
    if(!lerTemposDrone(path,&in)) return 4;
    alocarSolucao(&in,&base);alocarSolucao(&in,&refinada);
    if(!base.missaoCaminhao || !base.missaoDrone || !base.prefixosDrone ||
       !refinada.missaoCaminhao || !refinada.missaoDrone || !refinada.prefixosDrone ||
       !construirSolucaoInicial(&in,&base)) return 5;
    ParametrosSA p=parametrosSARapido();EstatisticasSA e;
    p.perturbacaoCaminhao=0; /* Preserva a base do experimento historico. */
    p.estatisticas=&e;p.estagnacaoRecursoBB=0;p.limiteSegundos=atof(argv[4]);
    srand((unsigned)strtoul(argv[3],NULL,10));
    double inicio=relogioSA(),temperatura;
    if(!resolverComCalibracaoSA(&in,&base,&p,&temperatura) || !calcularMakespan(&in,&base)) return 6;
    double tempoSA=relogioSA()-inicio;
    emitir("base",&base,tempoSA,NULL);
    printf("{\"estatisticas_sa\":true,\"avaliacoes\":%llu,\"temperatura_final\":%.12g,"
           "\"terminou_por_tempo\":%s}\n",e.avaliacoes,e.temperaturaFinal,e.terminouPorTempo?"true":"false");
    unsigned long long limites[]={10000,100000};double prazos[]={.02,1};
    for(int variante=0;variante<2;variante++) {
        /* Os dois tratamentos comecam da base, nunca do resultado do outro. */
        refinada.numMissoesCaminhao=base.numMissoesCaminhao;
        refinada.numMissoesDrone=base.numMissoesDrone;
        memcpy(refinada.missaoCaminhao,base.missaoCaminhao,(size_t)base.numMissoesCaminhao*sizeof(Missao));
        memcpy(refinada.missaoDrone,base.missaoDrone,(size_t)base.numMissoesDrone*sizeof(MissaoDrone));
        if(!escalonarMissoesDrone(&in,&refinada) || !calcularMakespan(&in,&refinada)) return 7;
        if(fabs(refinada.makespan-base.makespan)>1e-7) return 8;
        ResultadoBB r;inicio=relogioSA();
        if(!otimizarCaminhaoBB(&in,&refinada,limites[variante],inicio+prazos[variante],&r)) return 9;
        double tempo=relogioSA()-inicio;
        if(!calcularMakespan(&in,&refinada) || refinada.tempoCaminhao>base.tempoCaminhao+1e-7 ||
           refinada.makespan>base.makespan+1e-7 || refinada.tempoDrones!=base.tempoDrones) return 10;
        emitir(variante?"bb_final_1s":"bb_final_20ms",&refinada,tempo,&r);
    }
    liberarSolucao(&base);liberarSolucao(&refinada);liberarInstancia(&in);return 0;
}
