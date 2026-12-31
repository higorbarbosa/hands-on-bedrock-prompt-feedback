import html
import json
import os
import time
import uuid
import boto3
from boto3.dynamodb.conditions import Key

db = boto3.resource("dynamodb")
history = db.Table("FeedbackPilotInteractions")
library = db.Table("FeedbackPilotExamples")
prompts = boto3.client("bedrock-agent")
runtime = boto3.client("bedrock-runtime")


def valid(obj):
    return (isinstance(obj, dict) and set(obj) == {"sentiment", "sarcasm", "reply"}
            and obj["sentiment"] in ["POSITIVE", "NEGATIVE", "NEUTRAL"]
            and type(obj["sarcasm"]) is bool and isinstance(obj["reply"], str)
            and 0 < len(obj["reply"].strip()) <= 600)


def generate(event):
    mode, review, category = event["mode"], event["review"], event["category"]
    if category not in ["DELIVERY", "PRODUCT"] or not 0 < len(review) <= 500:
        raise ValueError("Check category and review")
    version = {"A": "1", "B": "2", "C": "2"}[mode]
    examples = []
    if mode == "C":
        examples = library.query(KeyConditionExpression=Key("category").eq(category),
                                 ConsistentRead=True, Limit=2)["Items"]
    pairs = [{"review": x["review"], "answer": x["answer"]} for x in examples]
    variant = prompts.get_prompt(promptIdentifier=os.environ["PROMPT_ID"],
                                 promptVersion=version)["variants"][0]
    template = variant["templateConfiguration"]["chat"]["messages"][0]["content"][0]["text"]
    if "{{review}}" not in template or (mode != "A" and "{{examples}}" not in template):
        raise ValueError("Check prompt variables")
    # Split before inserting data to prevent substitution within an example.
    left, right = template.split("{{review}}")
    context = html.escape(json.dumps(pairs, ensure_ascii=False), quote=False)
    text = left.replace("{{examples}}", context) + html.escape(review, quote=False) + right
    start = time.monotonic()
    result = runtime.converse(modelId="amazon.nova-lite-v1:0",
        messages=[{"role": "user", "content": [{"text": text}]}],
        inferenceConfig={"temperature": 0.0, "maxTokens": 220})
    ms = round((time.monotonic() - start) * 1000)
    raw = result["output"]["message"]["content"][0]["text"]
    try:
        obj = json.loads(raw)
    except ValueError:
        obj = None
    row = dict(id=str(uuid.uuid4()), mode=mode, version=version, category=category,
               review=review, exampleIds=[x["id"] for x in examples],
               inputTokens=result["usage"]["inputTokens"], outputTokens=result["usage"]["outputTokens"],
               latencyMs=ms, expiresAt=int(time.time())+86400, schemaOK=valid(obj), raw=raw)
    if valid(obj):
        row["answer"] = obj
    history.put_item(Item=row, ConditionExpression="attribute_not_exists(id)")
    print(json.dumps({k: row[k] for k in ("id","mode","inputTokens","outputTokens","latencyMs","schemaOK")}))
    return row


def lambda_handler(event, context):
    op = event["op"]
    if op == "generate":
        return generate(event)
    key = {"id": event["id"]}
    now = int(time.time())
    if op == "feedback":
        vote = event["vote"]
        if vote not in ["UP", "DOWN"]:
            raise ValueError("Use UP or DOWN")
        answer = event.get("correction")
        if vote == "DOWN" and not valid(answer):
            raise ValueError("Include a complete correction")
        history.update_item(Key=key, UpdateExpression="SET vote=:v, correction=:c",
            ConditionExpression="expiresAt > :t AND attribute_not_exists(vote)",
            ExpressionAttributeValues={":v": vote, ":c": answer, ":t": now})
        return dict(key, vote=vote, published=False)
    if op == "approve":
        row = history.get_item(Key=key, ConsistentRead=True).get("Item", {})
        if row.get("expiresAt", 0) <= now or "vote" not in row:
            raise ValueError("Review a live interaction first")
        answer = row["correction"] if row["vote"] == "DOWN" else row.get("answer")
        if not valid(answer):
            raise ValueError("Invalid example")
        library.put_item(Item=dict(key, category=row["category"], review=row["review"], answer=answer),
                         ConditionExpression="attribute_not_exists(id)")
        return dict(key, category=row["category"], published=True)
    raise ValueError("Unknown operation")
