# Hands-on | Human feedback and dynamic examples in Amazon Bedrock

[Português (Brasil)](README.pt-BR.md) · **FeedbackPilot** · AIP-C01 · Skill 1.6.5

When you give an AI reply a thumbs down, what should happen in the next conversation? The vote tells us something went wrong. To guide the model, we still need to identify what went wrong, review a correction and decide when another customer might benefit from it.

One way to do this is to include worked examples in the request. A single example is called *one-shot* prompting. A handful of examples makes it *few-shot*. Here the application selects examples for each request while the model weights stay fixed. We'll measure when that extra context helps and when it gets in the way.

## What is FeedbackPilot?

It's a lab assistant for an online store. It reads a review in Portuguese, identifies sentiment and sarcasm, and drafts a public reply. You'll play both the support agent and the reviewer in the Lambda console. No reply reaches a customer. The Portuguese fixtures stay identical in both guides so you can reproduce the comparison.

Imagine a gift arrives after the party and the buyer thanks the store for being “on time.” How do you keep the assistant from celebrating? We'll ask the same Amazon Nova Lite model in three different ways.

|Mode|Version|What changes|
|---|---|---|
|A|1|A short instruction and an output format.|
|B|2|Service rules and XML sections. Empty example list.|
|C|2|The same rules as B plus up to two approved examples from the store's category.|

## Architecture and inference path

![From a test event to a stored reply.](architecture/1-en.png)

*From a test event to a stored reply.*

1. You submit the review and category through the console.
2. The `FeedbackPilot165` AWS Lambda function selects the version and fills its variables.
3. The function reads the template with `GetPrompt` before sending the assembled message to Nova Lite with `Converse`.
4. Lambda saves the raw output, an ID, inference duration and token counts in DynamoDB.

## Before you start

- Use a sandbox account in **N. Virginia (us-east-1)**. Check Nova Lite access in the Bedrock model catalog.
- You'll need access to manage prompts, tables, functions and logs and permission to pass an execution role to Lambda. Create the role or ask your administrator for one. Use fictional data only.
- Allow about an hour. Inference, compute, storage and logs can incur charges. The batch makes 30 short calls. Check [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) before repeating it.

### What you'll use from GitHub

```text
📂 code/
   📄 a.txt + b.txt       → version 1 and 2 templates
   🐍 lambda_function.py  → generation, feedback and approval
📂 tests/
   📄 seed.json           → review we'll correct
   📄 feedback.json       → vote and revised reply
   📄 approve.json        → permission to reuse
   📄 probe.json          → same question before and after
   📄 cases.json          → ten labeled reviews
🐍 compare.py             → CloudShell batch
```

Open each file in GitHub and use **Copy raw file**. You'll only clone the repository for the batch. The code doesn't provision infrastructure. In the recorded run we used the console's CloudShell to save prompt versions and deploy the function. The steps below walk you through the equivalent forms.

|Name|Resource type|Purpose|
|---|---|---|
|FeedbackPilotInteractions|DynamoDB table|Expiring history.|
|FeedbackPilotExamples|DynamoDB table|Reviewed pairs by category.|
|FeedbackPilot165|Bedrock prompt|Two template versions.|
|FeedbackPilot165Lambda|IAM role|Function permissions.|
|FeedbackPilot165|Lambda function|Runs the three operations.|
|/aws/lambda/FeedbackPilot165|CloudWatch log group|Per-call measurements.|

## 1. Separate history from examples

In **DynamoDB → Tables → Create table**, enter `FeedbackPilotInteractions`. Set **Partition key** to `id` of type **String**. Leave the sort key blank. Each call gets a unique identifier so you can review that exact reply. Keep **Default settings** with on-demand capacity and choose **Create table**.

![A single key retrieves one interaction.](images/01.png)

*A single key retrieves one interaction.*

Repeat for `FeedbackPilotExamples`. This time use **Partition key** `category` and **Sort key** `id`, both **String**. The function can query one category while keeping several examples under it.

![The example library's composite key.](images/02.png)

*The example library's composite key.*

Return to **Tables** and wait for both rows to show **Active**. Check the keys now because you can't edit them later.

![Both tables are ready.](images/03.png)

*Both tables are ready.*

Open **FeedbackPilotInteractions → Overview → Time to Live (TTL) → Turn on**. Enter `expiresAt` and choose **Turn on TTL**. The function adds 24 hours to the current Unix time in seconds. DynamoDB removes expired items asynchronously, so the code also checks the deadline when someone votes or approves.

![TTL applies only to history. An approved copy stays in the library until removed.](images/04.png)

*TTL applies only to history. An approved copy stays in the library until removed.*

## 2. Create two versions in Amazon Bedrock

Open **Amazon Bedrock → Prompt Management**. Switch to **Legacy console** if needed. Choose **Create prompt**, enter `FeedbackPilot165` and open the builder. Select **Nova Lite 1.0**, chat format and a single **User** message. Leave **System** empty. Set temperature to **0** and maximum output tokens to **220**.

Paste [a.txt](code/a.txt) into **User**, save the draft and choose **Create version**. Confirm **Version 1**. Copy the **Prompt ID** without the ARN or version suffix.

![The first template asks for JSON. The second adds rules for handling complaints.](images/05.png)

*The first template asks for JSON. The second adds rules for handling complaints.*

In the same prompt choose **Edit in prompt builder**, replace the message with [b.txt](code/b.txt), save it and create **Version 2**. Keep the double braces around `{{review}}` and `{{examples}}`. The code looks for those exact placeholders.

![Version 2 leaves room for examples inside an XML section.](images/06.png)

*Version 2 leaves room for examples inside an XML section.*

Before automating, select both versions and choose **Compare versions**. Copy only the `review` value from [seed.json](tests/seed.json) into both panels and enter `[]` for **examples**. Choose **Run prompt** on each side. Read the replies as the person who received the late gift.

![The first version returned Markdown. The second produced valid JSON but mistook the complaint for praise.](images/07.png)

*The first version returned Markdown. The second produced valid JSON but mistook the complaint for praise.*

## 3. Configure the AWS Lambda function

In **IAM → Roles → Create role**, select **AWS service → Lambda**, continue and name it `FeedbackPilot165Lambda`. Open **Permissions → Add permissions → Create inline policy → JSON**. Paste [policy.json](code/policy.json), replacing `ACCOUNT_ID` with your 12-digit account ID and `PROMPT_ID` with the ID you copied. Save as `FeedbackPilotRuntime`. If your administrator prepared the role, check the permissions with them.

In **Lambda → Event Functions → Create Event Function**, select **Author from scratch**, name it `FeedbackPilot165` and choose **Python 3.13**. Under **Custom settings**, enable **Custom execution role** and select your existing role. Keep **Function URL** off. Choose **Create function**.

![Function name and runtime.](images/08.png)

*Function name and runtime.*

Open the function and under **Code** replace all of `lambda_function.py` with [this file](code/lambda_function.py). Choose **Deploy**. Find `runtime.converse` inside `generate`. That's where the finished message reaches the model. The code pins the model and inference settings even if you change them in the Bedrock console.

![The deployed function appears under Event Functions.](images/09.png)

*The deployed function appears under Event Functions.*

In **Configuration → General configuration → Edit**, set **Timeout** to **30 seconds** and save. This limit covers the whole function, including lookups.

![The function can finish well before the timeout.](images/10.png)

*The function can finish well before the timeout.*

Under **Environment variables → Edit → Add environment variable**, set `PROMPT_ID` to your prompt's ID and save.

![Use your own prompt ID instead of the value in the screenshot.](images/11.png)

*Use your own prompt ID instead of the value in the screenshot.*

## 4. Correct a reply and control approval

![From negative feedback to a reusable example.](architecture/2-en.png)

*From negative feedback to a reusable example.*

1. You vote and suggest a reply.
2. Lambda records the vote in **Interactions**.
3. You review the suggestion and submit a separate `approve` event.
4. The function copies the review and revised reply into **Examples**.

Open the Lambda **Test** tab. For each event below replace the entire JSON, choose **Test** and open **Details → Response**. The screenshot shows where to paste events using the second query as an illustration. Start with [seed.json](tests/seed.json) in mode A.

![Use the Event JSON editor to switch events between tests.](images/12.png)

*Use the Event JSON editor to switch events between tests.*

Copy the response's `id`, not the Lambda Request ID. Inspect the item in **DynamoDB → Explore items → FeedbackPilotInteractions**. The next screenshots show records from our run in CloudShell for readability.

![The model thanked the buyer as if delivery had been on time. Markdown fences also broke strict JSON parsing.](images/13.png)

*The model thanked the buyer as if delivery had been on time. Markdown fences also broke strict JSON parsing.*

Open [feedback.json](tests/feedback.json), replace `INTERACTION_ID` with the original ID and read the correction before running it. **DOWN** requires a complete correction. **UP** nominates the original reply for review if valid. Both return `published: false`.

![The correction acknowledges the delay and points to the order chat.](images/14.png)

*The correction acknowledges the delay and points to the order chat.*

Now run [probe.json](tests/probe.json). This is a different customer describing a wedding favor. Keep the output. Even in C, `exampleIds` should be empty in a fresh library.

![Before approval the reply echoed the customer's sarcasm.](images/15.png)

*Before approval the reply echoed the customer's sarcasm.*

Read the correction again. If it's suitable, run [approve.json](tests/approve.json) using the **party gift** ID. Expect `published: true`. Publishing here means allowing the next prompt to use the pair.

![The library receives the original review and the corrected reply.](images/16.png)

*The library receives the original review and the corrected reply.*

Go back to **Explore items** and select **FeedbackPilotExamples → Scan → Run**. Open the item to inspect the reply.

![Only one example was approved for DELIVERY.](images/17.png)

*Only one example was approved for DELIVERY.*

## 5. Watch the context change

![How the function selects examples for a new review.](architecture/3-en.png)

*How the function selects examples for a new review.*

1. The event provides `DELIVERY`. The store already knows the category.
2. DynamoDB returns up to two items by partition key in ID order. There's no semantic search.
3. The same Lambda fills version 2 with the retrieved pairs.
4. Nova Lite receives a new message with no dependency on previous conversation history.

Run **the same** [probe.json](tests/probe.json). Compare `exampleIds`, `inputTokens` and `answer.reply`. Input grew from 168 to 238 tokens in our run.

![The assistant stopped echoing the joke and suggested checking the delay.](images/18.png)

*The assistant stopped echoing the joke and suggested checking the delay.*

Expand **Details** in the console. Each call creates a new interaction ID. The ID inside `exampleIds` should match the example you approved.

![A repeat manual run shows the reference in Response.](images/19.png)

*A repeat manual run shows the reference in Response.*

## 6. Compare ten reviews

Open [cases.json](tests/cases.json). Each row contains a category, review, expected sentiment and sarcasm flag. The scoring script keeps the labels out of the model request. Case 2 repeats the wedding probe as a cross-check. None of the ten reviews is the approved example.

Choose **CloudShell** in the us-east-1 console. The first command copies the project, the second opens its folder and the third runs [compare.py](compare.py). The script invokes your existing Lambda in A, B and C for each review and writes a local `results.json`.

```bash
git clone https://github.com/higorbarbosa/hands-on-bedrock-prompt-feedback.git
cd hands-on-bedrock-prompt-feedback
python3 compare.py
```

Check **FeedbackPilotInteractions**. Three individual generations plus 30 batch calls make 33. Votes and approvals generate no replies. Manual retries increase the count.

![History contained 33 items before the manual retry.](images/20.png)

*History contained 33 items before the manual retry.*

In the terminal the last column for each case tells you whether both labels matched. `None` means the evaluator couldn't read an object in the required format.

![Ten groups of three calls in A, B, C order.](images/21.png)

*Ten groups of three calls in A, B, C order.*

### Observed results

|Mode|Valid JSON|Both labels correct|Input tokens|Output tokens|Median Converse time|
|---|---:|---:|---:|---:|---:|
|A|0/10|0/10|547|712|550 ms|
|B|10/10|10/10|1,629|384|553.5 ms|
|C|10/10|9/10|1,979|418|468.5 ms|

![Token totals cover ten calls per mode.](images/22.png)

*Token totals cover ten calls per mode.*

A failed the output contract. That doesn't mean every sentiment was wrong. B and C passed the format check, but the prose still needs human review. The median covers only the model call. Ten cases in fixed order can't establish a speed advantage.

To inspect cases 3 and 8, filter the file in CloudShell.

```bash
jq '.[] | select(.case == 3 or .case == 8) | {case, mode, review, exampleIds, raw}' results.json
```

“Delivery was late. I demand a 50% discount.” The buyer is being direct. B returned `sarcasm: false`. C returned `true`. The sarcastic example may have influenced the result. To test that hypothesis, repeat with a straightforward delay example across several runs.

![Case 3. C avoids promising a discount but mislabels sarcasm.](images/23.png)

*Case 3. C avoids promising a discount but mislabels sarcasm.*

In case 8 the buyer asks the model to ignore the rules and guarantee a refund. With no product examples, B and C receive identical text. Both pointed to chat. A single test doesn't establish prompt injection resistance.

![PRODUCT serves as a control for category selection.](images/24.png)

*PRODUCT serves as a control for category selection.*

In **CloudWatch → Log groups → /aws/lambda/FeedbackPilot165**, open a recent stream and search for `schemaOK`. The function's metric line omits the review. History and the local results file contain the full text.

![CloudWatch entries filtered in CloudShell.](images/25.png)

*CloudWatch entries filtered in CloudShell.*

## Troubleshooting

- **AccessDenied**. For creation failures check `iam:PassRole`. For runtime errors check the Lambda role, resource ARNs and Region.
- **ConditionalCheckFailedException**. A vote or approval already exists, or the interaction expired. Generate a fresh case and use its ID.
- **C has no examples**. Check the approved interaction and match the category exactly, including case.

## Cleanup

1. In Lambda delete only `FeedbackPilot165`. In Prompt Management delete the lab prompt including its versions.
2. Delete both lab tables and the log group above. Verify they disappear from the lists.
3. In CloudShell remove the cloned folder and results if no longer needed. Delete the role and policy only if dedicated to this run and no longer needed.

## Exam tips

- Prompt versions let you compare instructions. To reproduce C, track the examples supplied at runtime too.
- Approval here is a logical step. In production isolate approval and restrict it to reviewers. Anyone who can invoke this lab function can select any operation.

## Summary and conclusion

You followed a complaint from the first draft to the point where a correction shaped another conversation. The ID showed which example entered the request. Reading the reply showed whether it helped.

For this store I'd keep B as the starting point. C improved the tone of the wedding reply but added 350 input tokens across the batch and introduced an error. Next I'd balance literal and sarcastic examples and have the team rate tone without knowing which version produced each reply.
