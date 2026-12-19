# Radar interno da v18

O radar não tem acesso ao envio de mensagens. Ele analisa títulos em português e inglês e devolve um nível de cautela por ativo. Os cálculos de tendência de preço estão em `sinais18.py`. Uma notícia favorável também pode trazer volatilidade. Por isso, o classificador não tenta adivinhar se a cotação vai subir ou cair.

## Como afeta a pesquisa

| Nível | Exemplo | Uso na avaliação |
|---|---|---|
| 0 | Sem evento classificado ou evento macro antigo | Regras técnicas usuais. Confira também a disponibilidade. |
| 1 | Petróleo em forte queda para PRIO3 e PETR4 ou decisão do Copom para a B3 | Exige confirmação adicional de volume, força relativa ou rompimento. |
| 2 | Ataque cibernético recente associado diretamente à empresa em um dos feeds RSS | Suspende a criação de novos planos no ativo enquanto a classificação persistir. |

O radar procura combinações de empresa, setor e evento. Cobre exemplos como risco fiscal, eleições presidenciais brasileiras, política monetária, crédito, mineração, energia, sanções, criptoativos, acidentes e desastres ligados à produção ou aos mercados globais. Títulos ambíguos, velhos ou sem contexto podem ficar de fora. Nenhum texto recebido é tratado como instrução ou transmitido ao Telegram.

O nível 2 exige menção direta, fonte RSS, termos de gravidade e publicação há menos de quatro horas. Há filtros simples para perguntas e incerteza. Eventos macro amplos deixam de exigir confirmação adicional após quatro horas. Eventos específicos podem permanecer no nível 1 por até 24 horas desde a publicação. A contagem de títulos nas últimas seis horas e nas seis anteriores ajuda na auditoria. Ela não representa confirmação independente.

## Coleta e limites

- Até uma rodada a cada 30 minutos quando o robô executa. Consulta [economia](https://agenciabrasil.ebc.com.br/rss/economia/feed.xml), [política](https://agenciabrasil.ebc.com.br/rss/politica/feed.xml) e [internacional](https://agenciabrasil.ebc.com.br/rss/internacional/feed.xml) da Agência Brasil e [CoinDesk](https://www.coindesk.com/arc/outboundfeeds/rss/).
- Com o segredo opcional `APITUBE_KEY`, consulta até dois tópicos por metade do dia UTC, quatro requisições diárias com estado persistido e execução serializada. Uma falha de persistência ou restauração de backup pode repetir chamadas. A APITube gratuita tem [atraso de 12 horas](https://support.apitube.io/en/articles/billing/plans/free-plan-limits). Seus resultados nunca geram nível 2.
- Prazo de espera coletivo de sete segundos. Não segue redirecionamentos, não repete automaticamente erros e ignora datas sem fuso, futuras ou antigas. A cobertura depende dos provedores e dos horários das execuções. A disponibilidade ao vivo desses feeds precisa ser conferida na primeira execução.
- Não há leitura integral de artigos, verificação de fatos, modelo de linguagem nem garantia de cobertura de todos os eventos. A classificação por termos pode confundir empresas, perder negações e classificar textos duplicados com títulos diferentes. Os parâmetros são hipóteses para simulação.

## Como conferir

No estado JSON, abra `radar18`. Em `ultimos`, cada fonte tem o número de itens com data válida na última consulta. O valor -1 indica falha, 0 indica ausência de itens válidos. Em `ok` consta a última consulta com itens válidos em segundos UTC. `janelas` mostra as janelas da APITube consumidas no dia UTC, 0 e 1. `eventos` armazena até 180 identificadores de títulos, as fontes, horários e categorias por ativo. Não guarda a chave nem os títulos. `volume` compara contagens por ativo.

O campo `disponivel` indica que ao menos uma fonte do mercado correspondente forneceu itens recentes. Pode haver cobertura parcial, inclusive apenas da APITube atrasada. Sem fontes disponíveis, o radar ainda considera registros válidos em cache. O nível zero não comprova que o mercado está seguro.
