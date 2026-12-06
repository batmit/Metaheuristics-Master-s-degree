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
    if(argc<5 || argc>8) return 2;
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
    if(p.perturbacaoCaminhao==10) {
        p.maxPerturbacoes=6;p.niveisPerturbacao=10;p.gatilhoFracaoT0=.30;
        p.reaquecimentoFracaoT0=.45;
        p.segundosTrocaRecursos=.50;
    }
    if(argc==6 && atoi(argv[5])) {
        p.trocasSimultaneas=false;p.reconstrucaoParcial=false;p.maxRetomadas=0;
    }
    /* Setimo argumento: ablacao isolada do B&B final dos drones.
     * O sexto conserva sua semantica historica nos experimentos anteriores. */
    if(argc==7) {
        if(atoi(argv[5])) {
            p.trocasSimultaneas=false;p.reconstrucaoParcial=false;p.maxRetomadas=0;
        }
        p.refinoFinalBB=atoi(argv[6])!=0;
        p.bbPeriodico=false; /* Preserva a ablacao historica do B&B final. */
    }
    /* Oitavo argumento: ablacao do B&B periodico da elite. */
    if(argc==8) {
        if(atoi(argv[5])) {
            p.trocasSimultaneas=false;p.reconstrucaoParcial=false;p.maxRetomadas=0;
        }
        p.refinoFinalBB=atoi(argv[6])!=0;
        p.bbPeriodico=atoi(argv[7])!=0;
    }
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
           "\"maior_grupo\":%d,\"bb_pos_chamadas\":%llu,\"bb_pos_nos\":%llu,"
           "\"bb_pos_melhorias_drone\":%llu,\"bb_pos_melhorias_makespan\":%llu,\"bb_pos_segundos\":%.9g,"
           "\"bb_final_chamadas\":%llu,\"bb_final_nos\":%llu,\"bb_final_melhorias\":%llu,"
           "\"bb_final_segundos\":%.9g,\"macro_trocas\":%llu,\"macro_reconstrucoes\":%llu,"
           "\"rr_chamadas\":%llu,\"rr_avaliacoes\":%llu,\"rr_kicks\":%llu,"
           "\"rr_removidos_c\":%llu,\"rr_removidos_d\":%llu,\"rr_interrompidos\":%llu,"
           "\"bloco_melhorias_drone\":%llu,\"bloco_melhorias_makespan\":%llu,"
           "\"escolhas_greedy\":%llu,\"escolhas_regret2\":%llu,"
           "\"escolhas_bloco_alternado\":%llu,\"escolhas_regret2_alternado\":%llu,"
           "\"recompensas_greedy\":%llu,\"recompensas_regret2\":%llu,"
           "\"bb_elite_gatilhos\":%llu,\"bb_elite_chamadas\":%llu,"
           "\"bb_elite_reutilizacoes\":%llu,\"bb_elite_nos\":%llu,"
           "\"bb_elite_melhorias\":%llu,\"bb_elite_globais\":%llu,"
           "\"bb_elite_segundos\":%.9g,\"rota\":[",
           s.makespan,s.tempoCaminhao,s.tempoDrones,tempo,e.avaliacoes,e.tentativasPerturbacao,
           e.perturbacoesCaminhao,e.reaquecimentosPerturbacao,e.segundosPerturbacao,
           temperatura,e.temperaturaFinal,e.terminouPorTempo?"true":"false",e.retomadas,
           e.perturbacoesRecursos,e.clientesParaDrones,e.clientesParaCaminhao,
           e.avaliacoesReparoRecursos,e.reparosInterrompidos,e.combinacoesDoubleBridge,e.maiorGrupoTransferido,
           e.chamadasBBAposPerturbacao,e.nosBBAposPerturbacao,e.melhoriasDroneBBAposPerturbacao,
           e.melhoriasMakespanBBAposPerturbacao,e.segundosBBAposPerturbacao,
           e.chamadasBBFinalDrone,e.nosBBFinalDrone,e.melhoriasBBFinalDrone,e.segundosBBFinalDrone,
           e.trocas,e.reconstrucoes,e.chamadasReparoRegret,e.avaliacoesReparoRegret,e.kicksReconstrucao,
           e.removidosRegretCaminhao,e.removidosRegretDrones,e.reparosRegretInterrompidos,
           e.melhoriasDiretasBlocoDrone,e.melhoriasMakespanBlocoDrone,
           e.escolhasReparoGreedy,e.escolhasReparoRegret2,
           e.escolhasBlocoCriticoAlternado,e.escolhasRegret2Alternado,
           e.recompensasReparoGreedy,e.recompensasReparoRegret2,
           e.gatilhosBBElite,e.chamadasBBElite,e.reutilizacoesBBElite,e.nosBBElite,
           e.melhoriasBBElite,e.melhoriasGlobaisBBElite,e.segundosBBElite);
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
