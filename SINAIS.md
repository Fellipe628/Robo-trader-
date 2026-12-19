# Como o robô seleciona oportunidades simuladas

A estratégia procura compras e monitora a saída de posições simuladas. A classificação é experimental. Não há probabilidade calibrada nem acerto projetado. Cada limite abaixo é uma hipótese de pesquisa.

## O que muda em dias de pouca oscilação

A amplitude verdadeira média de 14 dias (ATR) é dividida pelo preço e comparada ao histórico do próprio ativo. O cálculo usa os dias anteriores fornecidos pelo coletor. No grupo dos 30% inferiores, o sistema procura alta gradual ou compressão. Uma alta gradual pode passar sem um salto de volume se houver tendência horária positiva, avanço em 15 minutos e preço acima da referência intradiária. A operação ainda precisa cobrir os custos simulados.

O sistema usa os fechamentos de barras de 15 minutos, horas completas reconstruídas com quatro barras e dias anteriores. As médias curtas e longas são de 3 e 8 barras, 2 e 6 horas, 5 e 20 dias. Diferença de até 0,02% é neutra. Queda simultânea na hora e no diário suspende novas entradas. O sistema seleciona a primeira estratégia compatível na ordem abaixo.

| Estratégia | O que o robô procura |
|---|---|
| Rompimento | Fechamento acima das 12 máximas anteriores, avanço e confirmação por volume ou força relativa. Se faltar volume relativo, aceita tendência horária positiva como confirmação. |
| Alta gradual | Continuação com baixa volatilidade e confirmação em duas escalas de tempo. |
| Retomada | Aproximação recente da referência intradiária e recuperação em tendência horária positiva. |
| Continuação | Avanço acompanhado por tendência diária, volume ou força relativa. |
| Reversão | Recuperação junto ao suporte das 12 barras anteriores, com volume ou força relativa e sem tendência horária ou diária negativa. |

A referência intradiária é uma aproximação do VWAP pelo preço típico de cada barra ponderado pelo volume disponível. Com volume ausente na última barra de cripto usa a média dos últimos oito fechamentos da sessão, ou menos no início do dia. Em ações, volume zero na última barra bloqueia o plano. O volume relativo compara o mesmo horário com a mediana dos últimos 20 registros positivos disponíveis, exigindo pelo menos três observações. Abaixo de 45% o plano é bloqueado. A partir de 115% há confirmação de volume.

A força relativa mede a diferença dos retornos nas últimas três a cinco barras da sessão, com horários idênticos na referência. A vantagem mínima considerada é 0,1 ponto percentual. O índice é o Ibovespa para ações e BTC para ETH. BTC fica sem comparação. Uma referência incompleta não confirma força relativa.

## Proteções

- Exige 32 barras de 15 minutos, seis horas completas, 24 dias e três barras fechadas da sessão corrente. Em dia normal, o primeiro plano B3 só pode surgir após 10h45, mais a defasagem da fonte e do agendamento. Para cripto a sessão reinicia às 00h UTC. A proteção das posições abertas segue separada.
- Com o relógio do motor, rejeita barra da sessão anterior ou encerrada há mais de 35 minutos. Esse teto considera até 20 minutos de atraso da cotação mais um intervalo de 15 minutos. A idade da cotação é validada à parte. Rejeita lacunas nas últimas até cinco barras da sessão. Barras em formação e o dia atual são ignorados.
- Risco externo alto impede novo plano. Risco moderado, macro igual ou inferior a −0,6 ou regime de volatilidade alta exigem volume, força relativa ou rompimento confirmado em tendência de alta. O radar indisponível é registrado. A ação ainda pode ser avaliada pelos demais dados.
- O gatilho fica acima da máxima da última barra por pelo menos um incremento de preço ou 6% do ATR de 15 minutos. O stop fica abaixo da mínima de duas barras, com margem de 12% desse ATR e distância mínima de 1,5 ATR. Distância acima de 3% em ações ou 4,5% em cripto bloqueia o plano.
- O alvo fica a 2,6 vezes a distância até o stop, limitado a 85% do ATR diário. Na reversão o teto é a referência intradiária. O ganho líquido potencial dividido pela perda simulada no stop deve atingir 1,15 no gatilho. O motor limita o preço de confirmação. O custo padrão é 0,15% por lado. A saída observada pode ultrapassar o stop ou o alvo.
- A entrada ainda depende da cotação posterior, do prazo, da exposição permitida e do caixa. Não existe execução em corretora.

## Como interpretar o teste

A simulação unitária inclui um ativo em alta gradual, perda da referência, dados atrasados, custos, volume ausente e rejeição de informação futura. Esses testes verificam o funcionamento das regras. Para medir se elas agregam valor, separe resultados por mercado, estratégia e regime, considere custos, compare os mesmos horários e mantenha um período posterior reservado para avaliação. Um preço observado entre duas execuções pode escapar do registro. O motor não reconstrói negócios intrabar.
