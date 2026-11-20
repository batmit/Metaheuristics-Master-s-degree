#include <stdio.h>
#include <stdlib.h>
#include "SA.h"
#include "lerInstancias.h"

static RegistroNivelSA trilha[4096];
static int quantidade,excedeu;
static void registrar(const RegistroNivelSA *r,void *ctx) {
    (void)ctx;
    if(quantidade<4096) trilha[quantidade++]=*r;else excedeu=1;
}
int main(int argc,char **argv) {
    if(argc!=5) return 2;
    char path[512];Instancia in={0};Solucao s={0};
    snprintf(path,sizeof path,"instances/pdstsp-c/%s/%s.txt",argv[1],argv[2]);
    if(!lerInstancia(path,&in)) return 3;
    alocarInstancias(&in);construirMatrizCaminhao(&in);
    snprintf(path,sizeof path,"instances/pdstsp-c/%s/tau_kj_%s.txt",argv[1],argv[2]);
    if(!lerTemposDrone(path,&in)) return 4;
    alocarSolucao(&in,&s);if(!construirSolucaoInicial(&in,&s)) return 5;
    double inicial=s.makespan;ParametrosSA p=parametrosSARapido();EstatisticasSA e;
    p.estatisticas=&e;p.perturbacaoCaminhao=atoi(argv[4]);p.estagnacaoRecursoBB=0;
    p.limiteSegundos=30;p.observarNivel=registrar;
    srand((unsigned)strtoul(argv[3],NULL,10));
    double temperatura,inicio=relogioSA();
    if(!resolverComCalibracaoSA(&in,&s,&p,&temperatura)) return 6;
    double tempo=relogioSA()-inicio;
    if(excedeu || !calcularMakespan(&in,&s) || s.makespan>inicial+1e-7) return 7;
    printf("{\"makespan\":%.12g,\"caminhao\":%.12g,\"drone\":%.12g,\"segundos\":%.9g,"
           "\"avaliacoes\":%llu,\"tentativas\":%llu,\"perturbacoes\":%llu,\"reaquecimentos\":%llu,"
           "\"segundos_perturbacao\":%.9g,\"temperatura_inicial\":%.12g,\"temperatura_final\":%.12g,"
           "\"terminou_por_tempo\":%s,\"retomadas_originais\":%llu,"
           "\"perturbacoes_recursos\":%llu,\"clientes_para_drones\":%llu,\"clientes_para_caminhao\":%llu,"
           "\"avaliacoes_reparo\":%llu,\"reparos_interrompidos\":%llu,\"combinacoes_bridge\":%llu,"
           "\"maior_grupo\":%d,\"rota\":[",
           s.makespan,s.tempoCaminhao,s.tempoDrones,tempo,e.avaliacoes,e.tentativasPerturbacao,
           e.perturbacoesCaminhao,e.reaquecimentosPerturbacao,e.segundosPerturbacao,
           temperatura,e.temperaturaFinal,e.terminouPorTempo?"true":"false",e.retomadas,
           e.perturbacoesRecursos,e.clientesParaDrones,e.clientesParaCaminhao,
           e.avaliacoesReparoRecursos,e.reparosInterrompidos,e.combinacoesDoubleBridge,e.maiorGrupoTransferido);
    for(int i=0;i<s.numMissoesCaminhao;i++) printf("%s%d",i?",":"",s.missaoCaminhao[i].n);
    printf("],\"missoes\":[");
    for(int i=0;i<s.numMissoesDrone;i++) {
        MissaoDrone m=s.missaoDrone[i];
        printf("%s[%d,%d,%.12g,%.12g]",i?",":"",m.cliente,m.qtdDrones,m.tempoInicio,m.tempoFim);
    }
    printf("],\"trilha\":[");
    for(int i=0;i<quantidade;i++) {
        RegistroNivelSA r=trilha[i];
        printf("%s[%d,%.12g,%.12g,%.12g,%llu,%llu]",i?",":"",r.nivel,r.temperatura,
               r.melhor,r.atual,r.avaliacoes,r.perturbacoes);
    }
    printf("]}\n");liberarSolucao(&s);liberarInstancia(&in);return 0;
}
