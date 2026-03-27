import urllib.request
import json
import sys
import os

API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

PROMPT = """Generate a complete, single-file Flutter application with the following requirements:

APP: A simple counter app with two screens.

SCREEN 1 - Home:
- Displays the current count (starts at 0)
- Has an increment button (+1) and decrement button (-1)
- Has a 'History' button that navigates to Screen 2

SCREEN 2 - History:
- Shows a list of all count changes (e.g., '+1', '-1') with timestamps
- Has a 'Back' button to return to Home

HARD CONSTRAINTS:
- State management: BLoC pattern ONLY (using flutter_bloc package)
- Navigation: go_router ONLY
- Must include: CounterBloc, CounterEvent, CounterState classes
- Events must be sealed classes or abstract with concrete subtypes
- The BLoC must emit new state objects (immutable)
- No setState(), no Provider, no Riverpod, no GetX

OUTPUT:
- A single main.dart file
- Include the pubspec.yaml dependencies section
- Code must compile with flutter build without errors"""

MISTRAL_MODEL = "mistralai/mistral-small-3.1-24b-instruct" # The correct IDs as per current OR APIs
GEMMA_MODEL = "google/gemma-3-12b-it"

def check_models():
    req = urllib.request.Request("https://openrouter.ai/api/v1/models", headers={"Authorization": f"Bearer {API_KEY}"})
    with urllib.request.urlopen(req) as response:
        data = json.loads(response.read().decode())
        ids = [m["id"] for m in data["data"]]
        print("mistral filter:", [i for i in ids if "mistral-small" in i])
        print("gemma filter:", [i for i in ids if "gemma-3-12b" in i])
        print("glm filter:", [i for i in ids if "glm" in i.lower()])

def call_model(model_id, outfile):
    print(f"Calling {model_id}...")
    payload = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": 4096
    }).encode('utf-8')
    
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=payload, headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://mobile-factory.local",
        "X-Title": "Mobile Factory Smoke Test"
    })
    
    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            content = data["choices"][0]["message"]["content"]
            with open(outfile, "w") as f:
                f.write(content)
            print(f"[{model_id}] Response written to {outfile}")
    except Exception as e:
        print(f"Error calling {model_id}: {e}")
        if hasattr(e, 'read'):
            print(e.read().decode())

GLM_MODEL = "z-ai/glm-4.5-air"

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        check_models()
        sys.exit(0)
    
    call_model(MISTRAL_MODEL, "/home/ubuntu/smoke_mistral.txt")
    call_model(GEMMA_MODEL, "/home/ubuntu/smoke_gemma.txt")
    call_model(GLM_MODEL, "/home/ubuntu/smoke_glm.txt")
