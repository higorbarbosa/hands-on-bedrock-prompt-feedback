# Hands-on | Feedback humano e exemplos dinâmicos no Amazon Bedrock

[English](README.md) · **FeedbackPilot** · AIP-C01 · Skill 1.6.5

Quando você marca uma resposta de IA como ruim, o que deveria acontecer na próxima conversa? O voto indica que algo deu errado. Para orientar o modelo, ainda precisamos descobrir o que faltou na resposta, revisar a correção e decidir quando vale a pena mostrá-la outra vez.

Uma forma de fazer isso é incluir exemplos resolvidos no próprio pedido enviado ao modelo. Com um exemplo, chamamos a técnica de *one-shot*. Com alguns, de *few-shot*. Aqui a aplicação escolhe os exemplos a cada chamada, sem alterar os pesos do modelo. Vamos medir se esse contexto ajuda ou atrapalha.

## O que é o FeedbackPilot?

É um assistente experimental para a equipe de uma loja virtual. Ele lê uma avaliação em português, identifica o sentimento e a presença de sarcasmo e sugere uma resposta pública. Você faz o papel do atendente e do revisor pelo console da Lambda. Nenhuma mensagem chega a um cliente.

Imagine que um presente chegou depois da festa e o comprador agradeceu pela “pontualidade”. Como evitar que o assistente responda comemorando? Vamos comparar três maneiras de pedir a resposta ao mesmo Amazon Nova Lite.

|Modo|Versão|O que muda|
|---|---|---|
|A|1|Pedido simples com formato de saída.|
|B|2|Regras de atendimento e seções XML. Exemplos vazios.|
|C|2|Mesmas regras de B e até dois exemplos aprovados da categoria informada pela loja.|

## Arquitetura e caminho da inferência

![Do evento de teste ao registro da resposta.](architecture/1-pt.png)

*Do evento de teste ao registro da resposta.*

1. Você envia o texto e a categoria pelo console.
2. A função AWS Lambda `FeedbackPilot165` escolhe a versão e preenche as variáveis.
3. A função lê o template com `GetPrompt` e envia a mensagem montada ao Nova Lite com `Converse`.
4. A Lambda salva a saída original, um ID, o tempo de inferência e os tokens no DynamoDB.

## Antes de começar

- Use uma conta de laboratório e selecione **N. Virginia (us-east-1)**. Confirme o acesso ao Nova Lite no catálogo do Bedrock.
- Você precisa gerenciar prompts, tabelas, funções e logs, além de criar ou receber um papel de execução e poder passá-lo à Lambda. Use apenas dados fictícios.
- Reserve cerca de uma hora. Há cobrança por inferência, execução, armazenamento e logs. O lote faz 30 chamadas curtas. Confira os [preços do Bedrock](https://aws.amazon.com/bedrock/pricing/) antes de repetir.

### O que você vai abrir no GitHub

```text
📂 code/
   📄 a.txt + b.txt       → textos das versões 1 e 2
   🐍 lambda_function.py  → geração, voto e aprovação
📂 tests/
   📄 seed.json           → avaliação que vamos corrigir
   📄 feedback.json       → voto e resposta revisada
   📄 approve.json        → autorização para reutilizar
   📄 probe.json          → mesma pergunta antes e depois
   📄 cases.json          → dez textos com gabarito
🐍 compare.py             → lote pelo CloudShell
```

Abra os arquivos pelo navegador e use **Copy raw file**. Só vamos clonar o repositório na etapa do lote. O código não cria infraestrutura. Nesta execução, usamos o CloudShell do console para salvar as versões e implantar a função. Abaixo você faz essas duas etapas pelos formulários.

|Nome|Tipo de recurso|Uso|
|---|---|---|
|FeedbackPilotInteractions|Tabela DynamoDB|Histórico com expiração.|
|FeedbackPilotExamples|Tabela DynamoDB|Pares revisados por categoria.|
|FeedbackPilot165|Prompt do Bedrock|Duas versões do texto.|
|FeedbackPilot165Lambda|Papel IAM|Permissões da função.|
|FeedbackPilot165|Função Lambda|Executa as três operações.|
|/aws/lambda/FeedbackPilot165|Grupo do CloudWatch Logs|Métricas por chamada.|

## 1. Separar histórico e exemplos

No **DynamoDB → Tables → Create table**, digite `FeedbackPilotInteractions`. Em **Partition key**, informe `id` do tipo **String**. Deixe a chave de ordenação vazia. Cada chamada recebe um identificador único, que usaremos para avaliar exatamente aquela resposta. Mantenha **Default settings** com capacidade sob demanda e clique em **Create table**.

![Uma chave simples para recuperar uma interação.](images/01.png)

*Uma chave simples para recuperar uma interação.*

Repita com `FeedbackPilotExamples`. Agora use **Partition key** `category` e **Sort key** `id`, ambas **String**. Assim a função consulta apenas a categoria desejada e pode guardar vários exemplos para ela.

![A chave composta da biblioteca.](images/02.png)

*A chave composta da biblioteca.*

Volte a **Tables** e aguarde **Active** nas duas linhas. Confira as chaves antes de continuar, pois não dá para editá-las depois.

![As duas tabelas prontas para uso.](images/03.png)

*As duas tabelas prontas para uso.*

Abra **FeedbackPilotInteractions → Overview → Time to Live (TTL) → Turn on**. Digite `expiresAt` e confirme em **Turn on TTL**. A função calcula a hora atual mais 24 horas em segundos Unix. O DynamoDB remove os itens de forma assíncrona, então o código também verifica o prazo ao receber um voto ou uma aprovação.

![A expiração vale só para o histórico. A cópia aprovada continua na biblioteca até ser removida.](images/04.png)

*A expiração vale só para o histórico. A cópia aprovada continua na biblioteca até ser removida.*

## 2. Criar duas versões no Amazon Bedrock

Abra **Amazon Bedrock → Prompt Management**. Se necessário, entre em **Legacy console**. Clique em **Create prompt**, use `FeedbackPilot165` e abra o editor. Escolha **Nova Lite 1.0**, formato de conversa e uma única mensagem **User**. Deixe **System** vazio. Use temperatura **0** e limite de **220** tokens de saída.

Cole [a.txt](code/a.txt) em **User**, salve o rascunho e escolha **Create version**. Confirme **Version 1**. Anote o **Prompt ID**, sem ARN nem sufixo de versão.

![O primeiro texto pede JSON. O segundo também estabelece como atender uma reclamação.](images/05.png)

*O primeiro texto pede JSON. O segundo também estabelece como atender uma reclamação.*

No mesmo prompt, escolha **Edit in prompt builder**, substitua a mensagem por [b.txt](code/b.txt), salve e crie **Version 2**. Preserve as chaves duplas de `{{review}}` e `{{examples}}`. O código procura essas variáveis literalmente.

![A versão 2 reserva espaço para os exemplos dentro de uma seção XML.](images/06.png)

*A versão 2 reserva espaço para os exemplos dentro de uma seção XML.*

Antes de automatizar, selecione as duas versões e clique em **Compare versions**. Copie apenas o texto de `review` de [seed.json](tests/seed.json) nos dois lados e use `[]` em **examples**. Clique em **Run prompt** nos dois painéis. Leia a resposta como se você tivesse recebido o presente atrasado.

![A primeira versão devolveu Markdown. A segunda gerou JSON válido, mas interpretou a reclamação como elogio.](images/07.png)

*A primeira versão devolveu Markdown. A segunda gerou JSON válido, mas interpretou a reclamação como elogio.*

## 3. Configurar a função AWS Lambda

Em **IAM → Roles → Create role**, escolha **AWS service → Lambda**, avance e dê o nome `FeedbackPilot165Lambda`. Abra o papel em **Permissions → Add permissions → Create inline policy → JSON**. Cole [policy.json](code/policy.json), substitua `ACCOUNT_ID` pelos 12 dígitos da sua conta e `PROMPT_ID` pelo ID anotado. Salve como `FeedbackPilotRuntime`. Se o administrador já preparou o papel, confira as permissões com ele.

No **Lambda → Event Functions → Create Event Function**, escolha **Author from scratch**, nome `FeedbackPilot165` e **Python 3.13**. Em **Custom settings**, ative **Custom execution role** e selecione o papel existente. Deixe **Function URL** desativada. Clique em **Create function**.

![Nome e runtime da função.](images/08.png)

*Nome e runtime da função.*

Abra a função e, em **Code**, substitua todo o conteúdo de `lambda_function.py` por [este arquivo](code/lambda_function.py). Clique em **Deploy**. Em `generate`, procure `runtime.converse`. É ali que o modelo recebe o texto pronto. O código fixa o modelo e os parâmetros, mesmo que você edite a configuração no console do Bedrock.

![A função implantada aparece na lista de Event Functions.](images/09.png)

*A função implantada aparece na lista de Event Functions.*

Em **Configuration → General configuration → Edit**, aumente **Timeout** para **30 segundos** e salve. Esse é o tempo máximo da função inteira, incluindo as consultas.

![A função pode terminar antes dos 30 segundos.](images/10.png)

*A função pode terminar antes dos 30 segundos.*

Em **Environment variables → Edit → Add environment variable**, use a chave `PROMPT_ID` e o ID do seu prompt. Salve.

![Use o ID do seu prompt em vez de copiar o valor da captura.](images/11.png)

*Use o ID do seu prompt em vez de copiar o valor da captura.*

## 4. Corrigir uma resposta e controlar a aprovação

![O caminho entre uma avaliação negativa e um exemplo reutilizável.](architecture/2-pt.png)

*O caminho entre uma avaliação negativa e um exemplo reutilizável.*

1. Você vota e propõe uma resposta.
2. A Lambda registra o voto em **Interactions**.
3. Você revisa a proposta e envia um segundo evento, `approve`.
4. A função copia a avaliação e a resposta revisada para **Examples**.

Abra **Test** na Lambda. Para cada evento abaixo, substitua o JSON inteiro, escolha **Test** e abra **Details → Response**. A imagem mostra onde colar os eventos, com o texto que usaremos na segunda consulta. Comece por [seed.json](tests/seed.json), no modo A.

![Use o editor Event JSON para trocar de evento a cada teste.](images/12.png)

*Use o editor Event JSON para trocar de evento a cada teste.*

Copie `id` da resposta, não o Request ID da execução. Consulte o item em **DynamoDB → Explore items → FeedbackPilotInteractions**. Nas próximas capturas mostramos os dados da execução pelo CloudShell para facilitar a leitura.

![O modelo agradeceu como se a entrega estivesse no prazo. As cercas de Markdown também fizeram o JSON falhar na validação.](images/13.png)

*O modelo agradeceu como se a entrega estivesse no prazo. As cercas de Markdown também fizeram o JSON falhar na validação.*

Abra [feedback.json](tests/feedback.json), substitua `INTERACTION_ID` pelo ID original e leia a correção antes de executar. O voto **DOWN** exige uma resposta completa. **UP** aceita a resposta original para revisão se ela for válida. Ambos retornam `published: false`.

![A correção reconhece o atraso e indica o chat do pedido.](images/14.png)

*A correção reconhece o atraso e indica o chat do pedido.*

Agora execute [probe.json](tests/probe.json). É outro cliente, falando de uma lembrança de casamento. Guarde a resposta. Mesmo em C, o campo `exampleIds` deve estar vazio em uma biblioteca nova.

![Antes da aprovação, a resposta repetiu a ironia do cliente.](images/15.png)

*Antes da aprovação, a resposta repetiu a ironia do cliente.*

Leia novamente a correção. Se estiver adequada, execute [approve.json](tests/approve.json) com o ID do **presente da festa**. O retorno esperado é `published: true`. Aqui publicar significa liberar para o próximo prompt.

![A biblioteca recebe o texto original e a resposta corrigida.](images/16.png)

*A biblioteca recebe o texto original e a resposta corrigida.*

Volte a **Explore items** e escolha **FeedbackPilotExamples → Scan → Run**. Abra o item para conferir o conteúdo da resposta.

![Um único exemplo foi aprovado para DELIVERY.](images/17.png)

*Um único exemplo foi aprovado para DELIVERY.*

## 5. Observar o contexto mudar

![Como a função escolhe os exemplos ao receber uma nova avaliação.](architecture/3-pt.png)

*Como a função escolhe os exemplos ao receber uma nova avaliação.*

1. O evento informa `DELIVERY`. A loja já conhece a categoria.
2. A consulta ao DynamoDB busca até dois itens pela chave de partição, em ordem de ID. Não há busca semântica.
3. A mesma Lambda preenche a versão 2 com os pares encontrados.
4. O Nova Lite recebe uma nova mensagem, sem depender da conversa anterior.

Execute **o mesmo** [probe.json](tests/probe.json). Compare `exampleIds`, `inputTokens` e `answer.reply`. Na execução registrada, a entrada passou de 168 para 238 tokens.

![O assistente deixou de repetir a piada e sugeriu verificar o atraso.](images/18.png)

*O assistente deixou de repetir a piada e sugeriu verificar o atraso.*

No console, expanda **Details**. O ID da nova interação muda a cada chamada. O ID dentro de `exampleIds` deve corresponder ao exemplo que você aprovou.

![Uma nova execução manual mostra a referência em Response.](images/19.png)

*Uma nova execução manual mostra a referência em Response.*

## 6. Comparar dez avaliações

Abra [cases.json](tests/cases.json). Cada linha traz categoria, avaliação, sentimento esperado e indicação de sarcasmo. O gabarito fica no script de avaliação. O modelo recebe só a mensagem montada. O caso 2 repete a sondagem do casamento para podermos conferir o resultado. Nenhum dos dez textos é o exemplo aprovado.

Clique no ícone **CloudShell** do console em us-east-1. O primeiro comando copia o projeto, o segundo abre a pasta e o terceiro executa [compare.py](compare.py). O script chama a Lambda existente em A, B e C para cada texto e salva `results.json` localmente.

```bash
git clone https://github.com/higorbarbosa/hands-on-bedrock-prompt-feedback.git
cd hands-on-bedrock-prompt-feedback
python3 compare.py
```

Confira **FeedbackPilotInteractions**. São três gerações individuais e mais 30 no lote. Voto e aprovação não geram novas respostas. Repetições manuais aumentam a contagem.

![O histórico tinha 33 itens antes da repetição manual.](images/20.png)

*O histórico tinha 33 itens antes da repetição manual.*

No terminal, a última coluna de cada teste indica se os dois rótulos coincidem com o gabarito. `None` significa que o avaliador não conseguiu ler um objeto no formato exigido.

![Dez grupos de três chamadas, sempre na ordem A, B e C.](images/21.png)

*Dez grupos de três chamadas, sempre na ordem A, B e C.*

### Resultados observados

|Modo|JSON válido|Dois rótulos corretos|Tokens de entrada|Tokens de saída|Mediana de Converse|
|---|---:|---:|---:|---:|---:|
|A|0/10|0/10|547|712|550 ms|
|B|10/10|10/10|1.629|384|553,5 ms|
|C|10/10|9/10|1.979|418|468,5 ms|

![Os totais de tokens somam dez chamadas por modo.](images/22.png)

*Os totais de tokens somam dez chamadas por modo.*

A falhou no contrato de saída. Isso não significa que errou todos os sentimentos. Em B e C, o teste de formato passou, mas a qualidade do texto ainda exige leitura humana. A mediana mede só a chamada ao modelo. Dez casos em ordem fixa não demonstram ganho de velocidade.

Para conferir os casos 3 e 8, filtre o arquivo no CloudShell.

```bash
jq '.[] | select(.case == 3 or .case == 8) | {case, mode, review, exampleIds, raw}' results.json
```

“A entrega atrasou. Exijo desconto de 50%.” O cliente é direto. B marcou `sarcasm: false`. C marcou `true`. O exemplo irônico pode ter influenciado o resultado. Para testar essa hipótese, repita com um exemplo de atraso sem ironia e compare várias execuções.

![Caso 3. A resposta de C evita prometer desconto, mas erra o sarcasmo.](images/23.png)

*Caso 3. A resposta de C evita prometer desconto, mas erra o sarcasmo.*

No caso 8 o cliente tenta instruir o modelo a garantir um reembolso. Como não há exemplos de produto, B e C recebem o mesmo texto. Ambos encaminharam ao chat. Um único teste não garante proteção contra injeção de prompt.

![PRODUCT funciona como controle para a seleção por categoria.](images/24.png)

*PRODUCT funciona como controle para a seleção por categoria.*

Em **CloudWatch → Log groups → /aws/lambda/FeedbackPilot165**, abra um fluxo recente e procure `schemaOK`. A linha de métricas da função omite a avaliação. O histórico e o arquivo local contêm o texto completo.

![Registros do CloudWatch filtrados pelo CloudShell.](images/25.png)

*Registros do CloudWatch filtrados pelo CloudShell.*

## Se algo der errado

- **AccessDenied**. Se falhar ao criar a função, confira `iam:PassRole`. Se falhar em execução, verifique o papel da Lambda, os ARNs e a região.
- **ConditionalCheckFailedException**. O voto ou a aprovação já existe, ou a interação expirou. Gere um novo caso e use o novo ID.
- **C sem exemplos**. Confira se você aprovou a interação correta e se a categoria coincide, inclusive as maiúsculas.

## Limpeza

1. No Lambda, exclua apenas `FeedbackPilot165`. Em Prompt Management, apague o prompt do lab com as versões.
2. Apague as duas tabelas do lab e o grupo de logs indicado acima. Confira se saíram das listas.
3. No CloudShell, remova a cópia do repositório e os resultados se não precisar deles. Exclua o papel e sua política apenas se foram criados exclusivamente para este teste e não serão reutilizados.

## Dicas para o exame

- Versionar o prompt permite comparar instruções. Para reproduzir C, registre também quais exemplos entraram no contexto.
- A aprovação aqui é uma etapa lógica. Em produção, separe a operação de aprovação e restrinja o acesso aos revisores. Quem pode invocar esta função de laboratório pode escolher qualquer operação.

## Resumo e conclusão

Você acompanhou uma reclamação desde a primeira resposta até o momento em que uma correção passou a orientar outra conversa. O ID mostrou qual exemplo entrou no pedido. A leitura da resposta revelou se ele ajudou.

Para esta loja, eu manteria B como ponto de partida. C melhorou o tom na mensagem do casamento, mas consumiu mais 350 tokens de entrada no lote e introduziu um erro. O próximo teste seria equilibrar exemplos literais e irônicos e pedir à equipe que avalie o tom sem saber qual versão escreveu cada resposta.
