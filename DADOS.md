# Como conferir os preços

O monitor usa o endpoint de gráficos do Yahoo Finance. O provedor pode atrasar ou suspender o acesso, inclusive no GitHub Actions. Esta fonte não assegura tempo real, disponibilidade, licença para redistribuição ou simulação de preço executável. Confira as condições do fornecedor antes de ativar a coleta. Não há garantia de cobertura de leilões individuais, suspensões, alterações excepcionais ou eventos societários. O módulo não envia mensagens.

- Para ações, consulta os símbolos com sufixo .SA apenas em sessão. Para cripto, consulta BTC-BRL e ETH-BRL diretamente, inclusive nos fins de semana. Se a moeda declarada não for BRL, rejeita a resposta.
- O preço vem de regularMarketPrice, com hora de regularMarketTime. Atraso aceito de 0 a 20 minutos é um limite de pesquisa. Sem preço confiável, o módulo devolve preço ausente. Não se deve interpretar um alerta como cotação ao vivo ou garantia de execução. O tempo total de reação inclui o atraso da fonte, do agendamento e da transmissão.
- A série de 15 minutos contém apenas intervalos completos até o horário da cotação. Descarta a última fração antes do leilão. Fora da sessão contínua não há barras B3. Durante os primeiros 15 minutos pode haver preço para acompanhar uma posição sem haver barra nova para planejar uma entrada.
- O histórico diário tem até 200 observações fechadas. A chave do cache é o último pregão previsto para ações ou o dia anterior em UTC para cripto. Se a série estiver incompleta no fim, não serve para novos planos. A renovação ocorre no próximo dia de mercado. Uma correção do provedor após gravar o cache só aparecerá na renovação.
- O comparativo das ações usa o Ibovespa e o de ETH usa BTC. O indicador macro é um experimento simplificado. Usa o retorno do S&P 500 em relação ao fechamento anterior, dividido por 2%, com limite de ±1. Nas ações, subtrai metade da mesma medida para USD/BRL e limita o resultado a ±1. Valores ausentes ou fora do intervalo de tempo da cotação contribuem com zero e geram aviso interno. Não é previsão calibrada, análise completa de juros ou ajuste setorial.
- Até cinco chamadas simultâneas. Para 10 ações e dois criptoativos, são até 27 consultas na primeira execução do dia e 15 quando o histórico está em cache. Fora do pregão, com dois criptoativos, são cinco e três, respectivamente. Sem repetição imediata. Ao detectar HTTP 429, grava pausa por 30 minutos. O serviço pode impor outros limites. A espera do lote é de até 18 segundos com timeout de 3 segundos por operação de rede. Uma conexão em andamento pode continuar até o timeout. Verifique no log se os preços estão de fato chegando.

## Calendário usado

O relógio é America/Sao_Paulo. Abertura às 10h ou 13h nas quartas-feiras de Cinzas. Encerramento exclusivo às 17h55 ou 16h55 entre 09/03 e 02/11/2026. De março de 2027 em diante, o código corta às 16h55 por prudência até revisar as novas circulares. Isso pode omitir parte da sessão. Anos após 2027 ficam bloqueados para ações até atualizar FERIADOS e os horários em dados18.py. Verificar mudanças antes de cada transição. O calendário é local e não se atualiza sozinho.

- [Feriados de 2026, B3](https://www.b3.com.br/pt_br/noticias/calendario-de-negociacao-da-b3-confira-o-funcionamento-da-bolsa-em-2026.htm)
- [Feriados de 2027 e sessão de Cinzas, circular 057/2026-VNC](https://www.b3.com.br/data/files/30/44/54/98/ECAE1A108E6A2C1AAC094EA8/OC%20057-2026-VNC%20CALENDARIO%20DE%20FERIADOS%20EM%202027%20E%20FUNCIONAMENTO%20DA%20B3%20EM%2010022027%20QUARTAFEIRA%20DE%20CINZAS_PT.pdf#page=1)
- [Mudança de março de 2026, B3](https://www.b3.com.br/pt_br/noticias/operacoes-8AA8D0CD9C709633019CC38376552862.htm)
- [Mudança de novembro de 2026, B3](https://b3.com.br/pt_br/noticias/b3-ajusta-horarios-de-negociacao-de-acoes-e-derivativos-acompanhando-fim-do-horario-de-verao-nos-eua.htm)

## Validação local

Na raiz do projeto, executar `python -m unittest discover -s tests -p test_dados18.py`. Os testes usam respostas simuladas e não consomem requisições. A disponibilidade do serviço, o carimbo de hora, o atraso e a integridade dos volumes devem ser conferidos em uma execução real do monitor em simulação.
