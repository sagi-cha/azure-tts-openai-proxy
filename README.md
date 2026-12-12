# azure-tts-openai-proxy

OpenAI-compatible Azure Speech TTS proxy for OvertChat. It accepts `POST /v1/audio/speech`, uses the incoming bearer token as the Azure Speech key, and sends SSML directly to the region configured by environment variable.

## OvertChat service

Replace the `unspeech` service with:

```yaml
  azure-tts:
    image: ghcr.io/sagi-cha/azure-tts-openai-proxy:latest
    platform: linux/arm64
    restart: unless-stopped
    environment:
      AZURE_SPEECH_REGION: westeurope # change to your Speech resource region
    networks:
      - default
```

Then in OvertChat Text-to-speech settings use:

- Provider: `OpenAI-compatible API`
- API base URL: `http://azure-tts:5933/v1`
- API key: your Azure Speech key (same key/region as `AZURE_SPEECH_REGION`)
- Model: `azure-tts` (any non-empty value works; the default in this proxy is ignored)
- Default voice: e.g. `en-US-AvaNeural`

No published host port is needed when OvertChat and this service share a Docker network.

## Direct test

```bash
curl http://localhost:5933/v1/audio/speech \
  -H "Authorization: Bearer $AZURE_SPEECH_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"azure-tts","voice":"en-US-AvaNeural","input":"Hello"}' \
  --output /tmp/t.mp3
```

Supported `response_format` values: `mp3`, `opus`, `wav`, `pcm`.
