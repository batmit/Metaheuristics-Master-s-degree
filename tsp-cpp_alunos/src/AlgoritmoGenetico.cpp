#include "AlgoritmoGenetico.h"
#include "OperadoresGeneticos.h"
#include "GRASP.h"
#include "Utilitarios.h"
#include "Aleatorio.h"

#include <iostream>
#include <limits>
#include <cmath>
#include <algorithm>
#include <numeric>
#include <stdexcept>
#include <utility>

double algoritmoGenetico(const Instancia &inst, std::vector<int> &s, int nind, double maxDesvio, double probCrossover, double probMutacao, int tipoOperador){
    
    int tamanhoPop = 2 * nind;

    std::vector<std::vector<int>> pop(tamanhoPop);
    std::vector<double> foPop(tamanhoPop);

    std::vector<std::vector<int>> novaPop(tamanhoPop);
    std::vector<double> novaFoPop(tamanhoPop);

    std::vector<int> indices(tamanhoPop);

    std::vector<int> sEstrela;
    double foEstrela = std::numeric_limits<double>::max();

    int nGeracoes = 0;
    int maxGeracoes = 1000;

    double desvio;

    for (int i = 0; i < nind; i++){
        foPop[i] = grasp(inst, pop[i], 0.30, 1, 1);

        if (foPop[i] < foEstrela)
        {
            foEstrela = foPop[i];
            sEstrela = pop[i];
        }
    }


    auto calculaDesvio = [&](){

        double media = 0.0;
        double variancia = 0.0;

        for (int i = 0; i < nind; i++)
            media += foPop[i];

        media /= nind;

        for (int i = 0; i < nind; i++){

            double diferenca = foPop[i] - media;
            variancia += diferenca * diferenca;
        }

        return std::sqrt(variancia / nind);
    };

    desvio = calculaDesvio();


    
    while (desvio > maxDesvio && nGeracoes < maxGeracoes){
        

        for (int i = nind; i < tamanhoPop; i += 2){
        
        

            int pai1 = inteiroAleatorio(0, nind - 1);
            int pai2 = inteiroAleatorio(0, nind - 2);

            if (pai2 >= pai1)
                pai2++;

            std::vector<int> filho1;
            std::vector<int> filho2;


            if (realAleatorio(0.0, 1.0) < probCrossover){

                if (tipoOperador == 1){

                    crossoverOX(pop[pai1], pop[pai2],filho1, filho2);
                }
                else{
                    crossoverERX(pop[pai1], pop[pai2], filho1, filho2);
                }
            }else{
                
                filho1 = pop[pai1];
                filho2 = pop[pai2];
            }

        

            if (realAleatorio(0.0, 1.0) < probMutacao)
                mutacao(filho1);

            pop[i] = std::move(filho1);
            foPop[i] = custo(inst, pop[i]);


            if (i + 1 < tamanhoPop){

                if (realAleatorio(0.0, 1.0) < probMutacao)
                    mutacao(filho2);

                pop[i + 1] = std::move(filho2);
                foPop[i + 1] = custo(inst, pop[i + 1]);
            }
        }


        std::iota(indices.begin(), indices.end(), 0);

        std::partial_sort(indices.begin(), indices.begin() + nind, indices.end(), [&](int a, int b){return foPop[a] < foPop[b];});


        if (foPop[indices[0]] < foEstrela){

            foEstrela = foPop[indices[0]];
            sEstrela = pop[indices[0]];
        
        }

        
        for (int i = 0; i < nind; i++){

            novaPop[i] = std::move(pop[indices[i]]);
            novaFoPop[i] = foPop[indices[i]];
        
        }

        pop.swap(novaPop);
        foPop.swap(novaFoPop);


        desvio = calculaDesvio();

        nGeracoes++;
    }

    s = sEstrela;


    return foEstrela;
}