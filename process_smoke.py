import re

for model in ['mistral', 'gemma', 'glm']:
    with open(f'smoke_{model}.txt', 'r') as f:
        content = f.read()

    # Extract dart code
    match = re.search(r'```dart(.*?)```', content, re.DOTALL)
    if match:
        code = match.group(1).strip()
        with open(f'{model}_main.dart', 'w') as f:
            f.write(code)
