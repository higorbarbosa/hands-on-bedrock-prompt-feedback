"""Run from the repository root in AWS CloudShell after approval."""
import json
from statistics import median
import boto3

client = boto3.client("lambda", region_name="us-east-1")
def invoke(event):
    r = client.invoke(FunctionName="FeedbackPilot165", Payload=json.dumps(event).encode())
    data = json.load(r["Payload"])
    if "FunctionError" in r:
        raise RuntimeError(data)
    return data

if __name__ == "__main__":
    cases = json.load(open("tests/cases.json"))
    rows = []
    for i, (category, review, sentiment, sarcasm) in enumerate(cases, 1):
        for mode in "ABC":
            row = invoke(dict(op="generate", mode=mode, category=category, review=review))
            answer = row.get("answer", {})
            row.update(case=i, match=answer.get("sentiment")==sentiment and answer.get("sarcasm")==sarcasm)
            rows.append(row)
            print(i, mode, answer.get("sentiment"), answer.get("sarcasm"), row["match"], flush=True)
    json.dump(rows, open("results.json","w"), indent=2, ensure_ascii=False)
    print("Mode   JSON   Both labels   Input   Output   Median ms")
    for mode in "ABC":
        group = [r for r in rows if r["mode"]==mode]
        print(mode, *(str(sum(r[k] for r in group)).rjust(8) for k in ("schemaOK","match","inputTokens","outputTokens")), median(r["latencyMs"] for r in group))
