# Revisão independente da versão 18

**Parecer de 19/12/2026** • Liberada para validação em simulação. A instalação, a disponibilidade dos dados e o desempenho ainda dependem de medições no GitHub.

## O que a segunda análise mudou

| Questão | Decisão adotada e evidência |
|---|---|
| O cenário macro impedia todas as compras? | Nos dados anteriores há 290 observações negativas em 29 instantes, sem compras. A primeira revisão contava 270. A associação não mede causa. Um teste na v18 permite alta gradual com macro negativo se houver confirmação. |
| As 38 execuções provam falha no GitHub? | Há 38 ciclos registrados na pesquisa v16. Só o histórico do Actions pode distinguir falha de agenda, execução, coleta ou persistência. A v18 conta separadamente ciclos em sessão e os que obtiveram alguma ação válida. |
| Os 66,7% de acerto validavam compras? | Reprocessadas 838 linhas. Na B3, em 4h, os 53 sinais direcionais avaliáveis eram todos de venda, 38 corretos em seis instantes. Em 24h após filtro de pregão sobraram duas compras do mesmo instante. Veja LAB.md. |
| A v17 usava só o score anterior? | Não. A carteira legada já não abria entradas e a pesquisa combinada tinha outra regra. O histórico de vereditos não avalia o lucro das seis carteiras. A v18 começa uma série independente. |
| Como tratar o aprendizado? | Não atribuir peso de compra a uma rede sem previsões de ações avaliáveis. O laboratório testa uma regra progressiva contra as entradas observadas sem mudar decisões. Não há rede neural ativa, recalibração automática ou probabilidade anunciada. |
| O que acontece se o preço continuar atrasado? | O revisor reproduziu a perda indevida do plano com preço de 15 minutos atrás. A correção espera uma cotação posterior à criação, mantendo a validade original. O teste reproduz plano, espera e entrada. |
| A abertura gerava alarme toda manhã? | A pausa noturna normal deixou de contar como lacuna na B3. A métrica de lacunas considera apenas intervalos entre ciclos observados, não todas as ausências esperadas. |
| O código B3SA3 aparecia no alerta? | O filtro antigo da primeira implementação ocultava o símbolo por conter dígito. Corrigido e testado. |
| Como evitar recomendações vencidas? | O fluxo salva antes do envio. A fila remove planos vencidos e compras de posições já fechadas. Uma falha entre a entrega e a confirmação em Git ainda pode duplicar mensagens. Compare a referência. |
| Como conter as notícias? | O módulo de envio usa categorias e textos permitidos. Nem títulos nem URLs do radar aparecem. A política de risco pode vetar novos planos e cancelar os existentes. Uma piora moderada exige nova confirmação. Saídas continuam independentes. |

## Parâmetros escolhidos para teste

- Capital inicial simulado de R$ 500, até três posições e teto por posição de 30% do capital contábil a custo. Criptos em frações e ações em unidades inteiras. O preço de R$ 50 não é mais uma barreira fixa. Limites de capital ainda podem excluir uma ação inteira.
- Risco ao stop estimado até 1% por nova posição e 2,5% agregado, com custo ilustrativo de 0,15% de cada lado. Um salto de preço pode exceder essas estimativas. A migração opcional do legado preserva os níveis anteriores. O motor avalia ativos na ordem da lista após saídas e planos existentes, sem ranking otimizado.
- Compra apenas após confirmação dentro da faixa. Plano de até 60 minutos para ações e quatro horas para cripto. Stop móvel após avançar uma distância inicial de risco. Encerramento por stop, alvo ou prazo de sete dias corridos no próximo preço aceito. Espera de seis horas após a saída. Sem venda a descoberto.
- Preço observado com até 20 minutos de atraso. As barras fechadas e o horário da cotação são informações diferentes. A B3 exige três barras da sessão para novos planos. A primeira checagem do dia pode não obter preço recente. O monitor é periódico, sem garantia no stop ou reconstrução do preço entre ciclos.
- O cadastro considera dez ações, BTC e ETH. Não há expansão automática da lista. Regras de calendário cobrem 2026 e 2027 com horário conservador a partir de março de 2027. A manutenção deve conferir novas circulares.

## Verificações

1. O revisor independente examinou o desenho, tentou reproduzir falhas e voltou ao código corrigido. Ele confirmou 50 testes. Depois acrescentei duas verificações de cobertura e balanço. A suíte final tem 52 testes locais em Python 3.12. Execute com python -m unittest discover -s tests -p 'test_*18.py' -v no Linux.
2. O fluxo YAML foi lido, seus comandos Bash verificados e as etapas de Git testadas em repositório local descartável com o CSV de 16/12 e coleta simulada indisponível. ABEV3 e WEGE3 foram reconhecidas na importação opcional. Os CSVs foram preservados. Não houve envio externo.
3. O modo replay busca um mês de barras de 15 minutos e até um ano de dados diários para aquecimento. Compara amostragens a cada 15 e 30 minutos no fechamento das barras, com R$ 500 separados por mercado em cada cenário. Usa somente os dados anteriores ou disponíveis na decisão, sem notícias e macro históricos. Não reproduz o caixa compartilhado, a agenda reduzida da cripto, latência, execução intrabar, proventos, impostos ou liquidez. Posições abertas são excluídas do saldo encerrado. O histórico curto pode deixar poucas oportunidades. O teste sintético verifica a fronteira temporal, o gatilho e a saída. Não houve download real de preços para o replay nesta entrega.
4. Ainda falta medir a disponibilidade do Yahoo e dos feeds, atraso efetivo, permissões de gravação, consumo mensal e entrega ao Telegram. O repositório não foi atualizado remotamente. Em caso de indisponibilidade do radar a análise técnica pode continuar, identificada no histórico. O classificador de títulos não interpreta artigos completos nem cobre todos os acontecimentos.

## Critério de continuidade

Primeiro confirme que existem observações de B3 em dias distintos, que compras, saídas e custos fecham com o caixa e que o Telegram não distribui notícias. Depois compare média líquida, amostras, perdas, oportunidades bloqueadas, alertas atrasados e retorno por regime em períodos diferentes. Não aumente o risco por causa de uma semana favorável. A v18 não comprova aumento de assertividade e não oferece ordens reais.
