import json
from fhir.resources.R4B.bundle import Bundle

def remove_narrativa(obj):
    if isinstance(obj, dict):
        texto = obj.get("text")
        if isinstance(texto, dict) and "status" in texto:
            del obj["text"]
        for valor in obj.values():
            remove_narrativa(valor)
    elif isinstance(obj, list):
        for item in obj:
            remove_narrativa(item)

with open("resultado-victor.json", encoding="utf-8") as f:
    data = json.load(f)

remove_narrativa(data)

bundle = Bundle.model_validate(data)

print(f"Tipo de Bundle: {bundle.type}")
print(f"Número de entradas: {len(bundle.entry)}")
print()
for entry in bundle.entry:
    print(f"- {type(entry.resource).__name__}")