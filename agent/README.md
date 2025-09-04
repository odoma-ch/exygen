## Triggering the LLM on LiteLLM

```
curl -X POST https://llm.graphia-ssh.eu/api/chat/completions \
-H "Authorization: Bearer sk-b2RvbWE" \
-H "Content-Type: application/json" \
-d '{"model": "DeepSeek-R1-GGUF/DeepSeek-R1-UD-IQ1_S/DeepSeek-R1-UD-IQ1_S-00001-of-00003.gguf","messages": [{"role": "user", "content": "Why is the sky blue?"}]}'
```

```
curl -X POST https://llm.graphia-ssh.eu/api/chat/completions \
-H "Authorization: Bearer sk-b2RvbWE" \
-H "Content-Type: application/json" \
-d '{"model": "DeepSeek-R1-GGUF/DeepSeek-R1-UD-IQ1_S/DeepSeek-R1-UD-IQ1_S-00001-of-00003.gguf","messages": [{"role": "user", "content": "Why is the sky blue?"}]}'
```

## Triggering the LLM on OKD
```
curl https://quagga-llm-route-graphia-app1-staging.apps.bst2.paas.psnc.pl/v1/chat/completions -H "Content-Type: application/json"   -d '{
    "model": "Qwen3-Coder-30B-A3B-Instruct-Q8_0.gguf",
    "messages": [
      {
        "role": "system",
        "content": "You are a coding assistant, skilled in programming."
      },
      {
        "role": "user",
        "content": "Write a hello world program in C++."
      }
    ]
  }' 2>/dev/null | jq -C
```