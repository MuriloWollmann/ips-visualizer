"""Testa o login na API ClickPalm sem abrir o app.

Como usar (na pasta do ips-visualizer, com o ambiente virtual ativo):
    python testar_api.py

Lê as credenciais de .streamlit/secrets.toml. Não imprime a chave nem o token.
"""
import tomllib
from pathlib import Path

import requests

from extraction import ClickPalmClient, ErroApi, carregar_configuracao

segredos = Path(".streamlit/secrets.toml")
if not segredos.exists():
    raise SystemExit("Não achei .streamlit/secrets.toml. Rode este script na pasta do ips-visualizer.")

configuracao, faltando = carregar_configuracao(tomllib.loads(segredos.read_text(encoding="utf-8")))
if configuracao is None:
    raise SystemExit(f"Faltam no secrets.toml: {', '.join(faltando)}")

cliente = ClickPalmClient(configuracao)
print("1) Descoberta SMART e login...")
try:
    token = cliente._token()
except ErroApi as erro:
    print("   FALHOU:", erro.mensagem, "|", erro.detalhes)
    raise SystemExit(1)
print("   OK: token recebido (não exibido)")

print("2) Quem sou eu? (GET /api/v1/organization/me)")
resposta = requests.get(
    f"{configuracao.base_url}/api/v1/organization/me",
    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    timeout=15,
)
print("   status:", resposta.status_code)
print("   ", resposta.text[:800])