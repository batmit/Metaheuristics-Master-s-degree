#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
/* Adaptador de uma execucao do PDSTSP-C para o protocolo padrao do irace.
 * Uso: target_runner config_id instance_id seed instance bound [opcoes]. */
#define main mainLoteOriginal
#include "../main.c"
#undef main

#include <errno.h>

#ifndef IRACE_RUN_SECONDS
#define IRACE_RUN_SECONDS 30.0
#endif

static int entrarNaRaizProjeto(void)
{
#ifdef _WIN32
    char bruto[MAX_PATH],caminho[MAX_PATH];
    DWORD n=GetModuleFileNameA(NULL,bruto,(DWORD)sizeof bruto);
    if(!n || n>=sizeof bruto || !GetFullPathNameA(bruto,(DWORD)sizeof caminho,caminho,NULL)) return 0;
    char *separador=strrchr(caminho,'\\');
    if(!separador) return 0;
    *separador='\0'; /* diretorio tuning */
    separador=strrchr(caminho,'\\');
    if(!separador) return 0;
    *separador='\0'; /* raiz do projeto */
    return SetCurrentDirectoryA(caminho)!=0;
#else
    char caminho[4096];
    ssize_t n=readlink("/proc/self/exe",caminho,sizeof caminho-1);
    if(n<=0 || (size_t)n>=sizeof caminho-1) return 0;
    caminho[n]='\0';
    char *separador=strrchr(caminho,'/');
    if(!separador) return 0;
    *separador='\0'; /* diretorio tuning */
    separador=strrchr(caminho,'/');
    if(!separador) return 0;
    *separador='\0'; /* raiz do projeto */
    return chdir(caminho)==0;
#endif
}

static int lerDouble(const char *texto,double *valor)
{
    char *fim=NULL;errno=0;double x=strtod(texto,&fim);
    if(errno || fim==texto || *fim || !isfinite(x)) return 0;
    *valor=x;return 1;
}

static int lerInt(const char *texto,int *valor)
{
    char *fim=NULL;errno=0;long x=strtol(texto,&fim,10);
    if(errno || fim==texto || *fim || x<INT_MIN || x>INT_MAX) return 0;
    *valor=(int)x;return 1;
}

static int aplicarOpcao(ParametrosSA *p,const char *nome,const char *texto)
{
    if(!strcmp(nome,"--alpha")) return lerDouble(texto,&p->alpha);
    if(!strcmp(nome,"--gamma")) return lerDouble(texto,&p->gamma);
    if(!strcmp(nome,"--saMax")) return lerInt(texto,&p->saMax);
    if(!strcmp(nome,"--fracaoMinima")) return lerDouble(texto,&p->fracaoMinima);
    if(!strcmp(nome,"--fracaoMaxima")) return lerDouble(texto,&p->fracaoMaxima);
    if(!strcmp(nome,"--niveisPerturbacao")) return lerInt(texto,&p->niveisPerturbacao);
    if(!strcmp(nome,"--maxPerturbacoes")) return lerInt(texto,&p->maxPerturbacoes);
    if(!strcmp(nome,"--gatilhoFracaoT0")) return lerDouble(texto,&p->gatilhoFracaoT0);
    fprintf(stderr,"Opcao irace desconhecida: %s\n",nome);return 0;
}

static const CasoBenchmark *encontrarCaso(const char *nome)
{
    for(size_t i=0;i<TOTAL_CASOS;i++)
        if(!strcmp(casos[i].nome,nome)) return &casos[i];
    return NULL;
}

int main(int argc,char **argv)
{
    if(argc<6) {
        fprintf(stderr,"Uso: %s config_id instance_id seed instancia bound [parametros]\n",argv[0]);
        return 2;
    }
    if(!entrarNaRaizProjeto()) {fprintf(stderr,"Nao consegui localizar a raiz do projeto.\n");return 2;}
    char *fim=NULL;errno=0;unsigned long semente=strtoul(argv[3],&fim,10);
    if(errno || fim==argv[3] || *fim || semente>UINT_MAX) {
        fprintf(stderr,"Semente invalida: %s\n",argv[3]);return 2;
    }
    const CasoBenchmark *caso=encontrarCaso(argv[4]);
    if(!caso) {fprintf(stderr,"Instancia desconhecida: %s\n",argv[4]);return 2;}

    ParametrosSA p=parametrosSARapido();
    p.limiteSegundos=IRACE_RUN_SECONDS;
    p.perturbacaoCaminhao=8; /* primeira etapa: tune somente o perfil regret-2 */
    for(int i=6;i<argc;) {
        const char *nome=argv[i++];
        if(i>=argc || !aplicarOpcao(&p,nome,argv[i++])) {
            fprintf(stderr,"Parametro irace invalido: %s\n",nome);return 2;
        }
    }
    if(!validarParametrosSA(&p)) {
        fprintf(stderr,"Configuracao fora das faixas aceitas pelo SA.\n");return 2;
    }

    srand((unsigned int)semente);
    Instancia inst={0};double resultado=INFINITY,inicio=segundosAgora();
    int ok=carregarCaso(caso,&inst) && resolverCaso(&inst,&p,&resultado) && isfinite(resultado);
    double tempo=segundosAgora()-inicio;
    liberarInstancia(&inst);
    if(!ok) {
        fprintf(stderr,"Falha ao executar %s com semente %lu.\n",caso->nome,semente);
        printf("1e12 %.9g\n",tempo);return 0;
    }
    /* Custo normalizado, positivo e comparavel entre instancias. */
    printf("%.12g %.9g\n",resultado/caso->literatura2025,tempo);
    return 0;
}
