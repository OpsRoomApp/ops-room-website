import os, json, time, urllib.request, urllib.error
key=os.getenv("FO_LLM_API_KEY","")
base=os.getenv("FO_LLM_BASE_URL","http://opsroom-freellmapi:3001/v1").rstrip("/")
sysp="You are the OPS ROOM First Officer: calm, concise airline first officer. Reply in at most two short sentences."
prompts=["Say hello in one short sentence.","What is the weather like today?","Give me a short ops tip for departure.","Are you ready for pushback?","Tell me a short aviation joke.","Say goodbye in one sentence.","What should I check before takeoff?","How is the ride at cruise?","Remind me of the cabin secure phrase.","One short line about staying ahead of the aircraft."]
ok=0
for p in prompts:
    body=json.dumps({"model":"phonellm-mini-alpha-2","messages":[{"role":"system","content":sysp},{"role":"user","content":p}],"max_tokens":96,"temperature":0.5}).encode()
    req=urllib.request.Request(base+"/chat/completions", data=body, headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
    t=time.time()
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            b=json.loads(r.read()); c=b["choices"][0]["message"]["content"]; ok+=1
            print("OK", round(time.time()-t,2), b.get("model"), repr(c[:50]))
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, round(time.time()-t,2), e.read()[:160])
    except Exception as e:
        print("ERR", type(e).__name__, round(time.time()-t,2))
    time.sleep(1.2)
print("DIRECT_OK", ok, "of", len(prompts))
