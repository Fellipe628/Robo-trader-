# Como interpretar o Telegram

Todos os valores são simulados, em reais. O horário segue São Paulo. O robô não envia ordens à corretora. Notícias, links e manchetes ficam fora das mensagens. Os valores mostrados são arredondados para leitura. O motor compara os preços com a precisão original.

| Mensagem | Como interpretar |
|---|---|
| 🟡 Aguarde a confirmação | Existe um plano temporário. Aguarde o aviso de compra. O gatilho é o mínimo e o teto é o máximo aceito. O preço precisa ser observado de novo dentro da faixa, com o plano válido e os controles de risco satisfeitos. |
| 🟢 Compra simulada | A simulação registrou o preço e a quantidade. Confira o stop, o alvo e o horário efetivo da cotação. As distâncias percentuais são brutas. |
| 🛡 Novo stop | O robô subiu o nível de proteção. Vale o stop mais recente da posição. |
| 🏁 Venda simulada | A posição foi encerrada por stop, alvo ou prazo. A mensagem mostra o resultado líquido estimado, já descontada a hipótese de custo de 0,15% por lado. |
| ⚪ Plano cancelado | Descarte o plano, inclusive o gatilho, o alvo e o stop associados a ele. |
| ⚠ Posição sem monitoramento confiável | Há posição simulada aberta e a cotação não passou na verificação. Confira a cotação diretamente na corretora. Se o robô estiver totalmente parado, ele não conseguirá enviar esse aviso. |

O stop é uma referência de proteção monitorada em ciclos. A saída usa o preço que o robô observa quando detecta a condição. O preço pode atravessar o nível entre duas observações ou voltar antes de ser visto. Uma lacuna não revela o caminho percorrido pelo preço.

## Como ler os balanços

No resumo semanal ou mensal, confira ações e cripto separadamente. Entradas e saídas são contadas pela data de cada evento. Uma compra no fim do mês pode aparecer como encerramento somente no próximo relatório. A quantidade de posições abertas é a atual na geração do balanço.

- A taxa de acerto divide as saídas com lucro líquido pelas saídas avaliáveis, incluindo empates no denominador. Sem saídas válidas, o relatório informa que faltam dados.
- Maior ganho e maior perda identificam o ativo e o motivo de saída. O resumo das estratégias mostra o maior saldo positivo e o menor negativo, quando existem, com os respectivos tamanhos de amostra. Esses dados não estabelecem a causa do resultado.
- O saldo é a soma dos resultados encerrados. Não inclui valorização de posições abertas. Custos reais, impostos e diferenças entre preço observado e preço disponível na corretora podem mudar o resultado.
- Os bloqueios representam decisões barradas no processamento. Um ativo pode contribuir em vários ciclos. Falhas podem envolver mais de um ativo no mesmo ciclo.
- Se houver poucos casos, falhas ou longos intervalos sem cotação, evite concluir que uma estratégia é superior.

## Exemplo fictício

> 🏁 VENDA SIMULADA • ABEV3  
> SIMULAÇÃO • 21/12 10:06 BRT  
> Encerrada por stop.  
> Entrada R$ 16,10 → Saída R$ 15,65  
> Líquido estimado −R$ 1,49 (-3,09%)  
> Saída R$ 0,15 por unidade abaixo do stop de R$ 15,80.  
> Posição encerrada. Desconsidere o stop anterior.  
> Continuação • Regime de mercado tendência  
> Cotação de 21/12 10:05 BRT  
