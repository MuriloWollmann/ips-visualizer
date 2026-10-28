# ips-visualizer


## Busca via API (ClickPalm)

O aplicativo lê as credenciais de variáveis de ambiente ou de `.streamlit/secrets.toml` (arquivo ignorado pelo Git):

```toml
CLICKPALM_BASE_URL = "https://..."
CLICKPALM_CLIENT_ID = "..."
CLICKPALM_KID = "..."
CLICKPALM_PRIVATE_KEY_PATH = "caminho/para/chave-privada.pem"
```

A chave privada fica fora do repositório. Sem essas variáveis, a opção "Buscar via API" aparece desabilitada e a opção "Colar JSON" continua funcionando.
Dependências adicionais: `pyjwt` e `cryptography`.