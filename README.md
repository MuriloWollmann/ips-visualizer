# ips-visualizer


## Busca via API (ClickPalm)

O aplicativo lê as credenciais de variáveis de ambiente ou de `.streamlit/secrets.toml` (arquivo ignorado pelo Git):

```toml
CLICKPALM_BASE_URL = "https://..."
CLICKPALM_CLIENT_ID = "..."
CLICKPALM_PRIVATE_KEY_PATH = "caminho/para/chave-privada.pem"
```

A chave privada (PKCS8, RSA ou EC P-384) fica fora do repositório. O `kid` e o algoritmo são calculados a partir da chave; `CLICKPALM_KID` só é necessário para forçar outro valor. A busca por CPF envia o identificador no sistema `https://saude.gov.br/fhir/sid/cpf`; se a instância usar outro, defina `CLICKPALM_CPF_SYSTEM`. Sem essas variáveis, a opção "Buscar via API" aparece desabilitada e a opção "Colar JSON" continua funcionando.
Dependências adicionais: `pyjwt` e `cryptography`.