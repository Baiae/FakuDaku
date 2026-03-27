import os
import json
import urllib.request
import anthropic

def generate_text(model, system_prompt, user_prompt, max_tokens=8192):
    if model.startswith("openrouter/"):
        real_model = model.replace("openrouter/", "")
        if real_model == "thudm/glm-4.5-air":
            real_model = "z-ai/glm-4.5-air"
            
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}",
                "Content-Type": "application/json"
            },
            data=json.dumps({
                "model": real_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "max_tokens": max_tokens
            }).encode('utf-8')
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                data = json.loads(response.read().decode())
                content = data.get("choices", [{}])[0].get("message", {}).get("content")
                if content is None:
                    raise ValueError(f"OpenRouter returned null content. Raw response: {data}")
                return content
        except Exception as e:
            if hasattr(e, 'read'):
                raise RuntimeError(f"OpenRouter API call failed: {e}\\n{e.read().decode()}")
            raise RuntimeError(f"OpenRouter API call failed: {e}")
    else:
        client = anthropic.Anthropic(api_key=os.environ.get('ANTHROPIC_API_KEY'))
        msg = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}]
        )
        return msg.content[0].text
