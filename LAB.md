# Auditoria local dos sinais

Abra a pasta do projeto que contenha os registros atualizados, clique na barra de endereço do Explorador, digite `powershell` e pressione Enter. Em Windows com Python 3.11 e dados de fuso horário instalados, rode os comandos abaixo. No Linux, use `python3` no lugar de `py -3.11`. Em Windows sem base de fusos, instale-a uma vez com `py -3.11 -m pip install tzdata`.

```powershell
py -3.11 lab18.py
py -3.11 lab18.py --json | Out-File -Encoding utf8 auditoria-local.json
py -3.11 lab18.py --custo-lado 0.003 --tolerancia 30
```

O primeiro comando mostra o resumo. O segundo salva o detalhamento local em JSON. O terceiro testa maior custo e uma janela de preços mais estreita. A auditoria só lê os arquivos. Não envia mensagens, não altera a carteira e não treina o robô. Mantenha o relatório local fora dos commits. Arquivos ausentes ou sem pares suficientes deixam campos vazios ou contagens em zero.

## O que comparar

1. Confira quantos sinais têm preço futuro disponível e quantos instantes distintos os originaram. Dez ações simultâneas podem refletir um único evento de mercado.
2. Em `v18 → analise → B3 → 4h → status`, compare `ENTRADA`, `PLANO`, `BLOQUEADO`, `CANCELADO` e `AGUARDAR`. Repita para 24h e para Cripto. A referência `todos` inclui todos os preços registrados, mesmo de posições abertas.
3. Em `detalhe_BLOQUEADO → motivo` investigue filtros. Um bloqueio por dados inválidos indica problema operacional. Uma compra hipotética em um plano sem confirmação pode ser inexequível. O campo `AGUARDAR` pode incluir planos que ainda esperam o gatilho. As amostras de entradas e bloqueios têm composições diferentes. Sua comparação sugere hipóteses, sem medir efeito causal do filtro.
4. Compare retornos médios e quantos foram positivos após custo. A estimativa considera comprar ao preço observado e vender no horizonte escolhido. O custo padrão é 0,15% de cada lado. A razão líquida é o preço futuro vezes 0,9985 dividido pelo preço inicial vezes 1,0015, subtraindo 1 do quociente. O percentual para uma indicação de venda também mostra a compra hipotética, útil para saber o que se evitou. Não há posição vendida neste cálculo.
5. Compare o grupo completo com `sem_sobreposicao`, que escolhe por ativo e status a primeira janela disponível, depois a primeira que começa no fim da anterior ou mais tarde. A seleção não corrige correlação entre empresas ou viés dos períodos sem dados.

## Regras de tempo e cobertura

- A v18 usa `dados18/observacoes-AAAA-MM.jsonl`. Para cada observação, procura o primeiro registro futuro do mesmo ativo no intervalo de 4h a 5h ou de 24h a 25h corridas. A cotação de saída deve ter ocorrido ao menos 4h ou 24h após a observação inicial. A tolerância padrão de 60 minutos pode ser reduzida até zero. Nenhum preço é interpolado.
- Cotações futuras em relação à coleta, com idade acima de 20 minutos e observações B3 fora da sessão são descartadas. O calendário segue DADOS.md. A auditoria elimina duplicatas idênticas por ativo e hora e remove todos os registros conflitantes daquela chave.
- `sem_par` inclui horizontes ainda não vencidos, fechamentos da bolsa e falhas de coleta. O retorno estimado não reproduz o caminho do preço, stops intermediários, dividendos, desdobramentos, impostos, spread ou disponibilidade de caixa. Para o resultado da simulação use as saídas efetivas do relatório.
- O CSV legado `historico_sinais_v12.csv` é avaliado separadamente. Pode-se indicar outro caminho com `--legado`. A auditoria presume UTC para datas sem fuso e utiliza a hora registrada, sem confirmação de quando a cotação foi atualizada. O bloco bruto reproduz a metodologia antiga. O segundo bloco B3 filtra horários antes do pareamento. LSTM avalia apenas previsões numéricas diferentes de zero. Empate de preço não conta como acerto direcional. Compare com sempre alta e sempre queda nos mesmos pares.

## Teste progressivo experimental

No JSON, `progressivo` testa uma regra fixa nas entradas simuladas sem sobreposição por ativo. Após pelo menos 20 resultados anteriores daquele ativo, estratégia e regime, já encerrados antes do próximo sinal, compara aceitar todas as entradas elegíveis com aceitar somente grupos de média líquida anterior positiva. A regra usa exclusivamente resultados anteriores ao teste. As recusas contam como retorno zero em `media_com_zero_nas_recusas_pct`, para comparar no mesmo denominador. A seleção pode ficar vazia por meses. O mínimo de 20 é um parâmetro experimental, sem garantia de significância. A regra não modifica decisões do sistema e não substitui um teste histórico com preços independentes.

## Verificação realizada na cópia de 16/12/2026

Nas 838 linhas históricas, a auditoria bruta encontrou 38 acertos direcionais B3 entre 53 sinais de 4h. Todos eram vendas em seis instantes. Prever queda em todos os casos também daria 38 acertos. Não houve previsão LSTM de ações avaliável. Após o filtro da sessão, restaram duas compras B3 avaliáveis em 24h, ambas do mesmo instante e sem alta. Isto é insuficiente para estimar a precisão de compras. Os resultados mudarão com outros arquivos.
