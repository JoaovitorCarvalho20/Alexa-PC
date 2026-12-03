# Alexa-PC: ligar e desligar o PC por voz

Diga **"Alexa, abrir meu computador"** e depois **"ligar"** ou **"desligar"**.
O projeto liga o PC com Wake-on-LAN e desliga com um pequeno agente instalado nele.
Desligar sempre pede confirmação por voz.

> **Roda localmente.** Nenhum serviço de terceiros guarda seus dados: a skill fica em modo
> desenvolvimento na sua conta da Amazon (não precisa publicar nem certificar) e a lógica roda
> em uma máquina sua que fica sempre ligada (Raspberry Pi, mini PC, servidor caseiro...).

## Como funciona

```
Alexa -> skill custom --HTTPS (Tailscale Funnel)--> ponte (server-bridge/bridge.py)
                                                       |-> ligar:    magic packet Wake-on-LAN na LAN
                                                       '-> desligar: POST no agente do PC (via Tailscale)
```

| Pasta | Onde roda | O que faz |
|---|---|---|
| `server-bridge/` | máquina sempre ligada | recebe a Alexa, valida, manda o magic packet ou chama o agente |
| `pc-agent/` | o PC que será controlado | recebe `/off` na rede Tailscale e executa `systemctl poweroff` |
| `lambda/interaction_model.json` | Alexa Developer Console | frases e intents da skill |
| `lambda/lambda_function.py` | AWS Lambda (**opcional**) | alternativa ao endpoint HTTPS direto |

## Requisitos

- Um PC **Linux** com cabo de rede (Wake-on-LAN quase nunca funciona por Wi-Fi), placa/BIOS com WoL.
- Uma máquina Linux sempre ligada na mesma rede (a "ponte"), com Python 3 e systemd.
- [Tailscale](https://tailscale.com) (grátis) no PC e na ponte, com **Funnel** habilitado.
- Conta gratuita no [Alexa Developer Console](https://developer.amazon.com/alexa/console/ask)
  (a mesma da Alexa do dispositivo, para testar no Echo).

## Guia passo a passo

### 1. PC: Wake-on-LAN e agente de desligar

1. Na BIOS, ative **Wake on LAN / PCI-E wake** e desative **ErP/EuP**.
2. Descubra o nome da placa (`ip link`) e o MAC (`ip link show <placa>`).
3. Ative o WoL de forma persistente (NetworkManager):
   ```bash
   sudo apt install ethtool
   ./pc-agent/setup-wol.sh <placa>        # ex.: enp4s0
   ```
4. Instale o Tailscale (`tailscale up`) e anote o IP: `tailscale ip -4`.
5. Configure e instale o agente:
   ```bash
   cp pc-agent/env.example pc-agent/.env
   openssl rand -hex 32                    # use como AGENT_TOKEN
   nano pc-agent/.env                      # AGENT_TOKEN e BIND=<IP tailscale do PC>
   ./pc-agent/install.sh
   ```

### 2. Ponte (máquina sempre ligada)

1. Instale o Tailscale e copie os arquivos:
   ```bash
   sudo mkdir -p /opt/alexa-pc && sudo cp server-bridge/bridge.py /opt/alexa-pc/
   sudo cp server-bridge/env.example /etc/alexa-pc-bridge.env
   sudo chmod 600 /etc/alexa-pc-bridge.env
   sudo cp server-bridge/alexa-pc-bridge.service /etc/systemd/system/
   ```
2. Edite `/etc/alexa-pc-bridge.env`: MAC do PC, `WOL_BROADCAST` (ex.: `192.168.0.255`),
   `PC_AGENT_URL=http://<IP tailscale do PC>:8765/off`, `PC_AGENT_TOKEN` (igual ao `AGENT_TOKEN`
   do PC) e gere `BRIDGE_TOKEN` e `ALEXA_SECRET` novos (`openssl rand -hex 32` / `-hex 16`).
   O `ALEXA_SKILL_ID` você preenche no passo 4.
3. Suba o serviço:
   ```bash
   sudo systemctl daemon-reload && sudo systemctl enable --now alexa-pc-bridge
   ```
4. Exponha **só** o caminho necessário com o Funnel (a ponte escuta em `127.0.0.1:8787`).
   Confira antes com `tailscale funnel status` para não sobrescrever o que já existe:
   ```bash
   sudo tailscale funnel --bg --set-path /alexa http://127.0.0.1:8787/alexa
   ```
   Sua URL será `https://<maquina>.<tailnet>.ts.net/alexa/<ALEXA_SECRET>`.

### 3. Criar a skill na Alexa

1. No [Developer Console](https://developer.amazon.com/alexa/console/ask) clique em **Create Skill**:
   nome "Meu Computador", idioma **Portuguese (BR)**, tipo **Custom**, hospedagem **Provision your own**.
2. Em **Build > JSON Editor**, arraste o arquivo `lambda/interaction_model.json`
   (ou cole o conteúdo) e clique em **Save**. Mude `invocationName` se quiser outra palavra de ativação.
3. Em **Endpoint** escolha **HTTPS**, cole a URL do passo 2.4 em *Default Region* e selecione
   *"My development endpoint has a certificate from a trusted certificate authority"*
   (o certificado do Tailscale Funnel é válido).
4. Copie o **Skill ID** (lista de skills > *Copy Skill ID*), coloque em `ALEXA_SKILL_ID` no
   `/etc/alexa-pc-bridge.env` e reinicie: `sudo systemctl restart alexa-pc-bridge`.
5. Clique em **Build skill** e espere terminar.

### 4. Testar

Na aba **Test** (habilite *Development*), digite `abrir meu computador`, depois `ligar` e `desligar`.
Em um Echo da mesma conta, a skill já fica disponível em desenvolvimento: *"Alexa, abrir meu computador"*.

## Alternativa: usar AWS Lambda

Em vez do endpoint HTTPS direto, você pode usar um Lambda Python 3.12 (sem dependências) com
`lambda/lambda_function.py` e as variáveis de `lambda/env.example`; nesse caso o Funnel expõe
`/pc/cmd` (repassado como `/cmd` na ponte) e o endpoint da skill é o ARN do Lambda.

## Segurança

- Só o caminho necessário é exposto na internet; o agente do PC escuta apenas na rede Tailscale.
- O endpoint direto exige um segredo na URL, confere o **Skill ID** e rejeita requisições com mais de 150 s (replay).
- No caminho Lambda: tokens separados (Lambda -> ponte e ponte -> PC) e timestamp de 30 s.
- Desligar exige confirmação por voz.
- Nunca commite os arquivos `.env`: eles já estão no `.gitignore`. Gere tokens novos para a sua instalação.

## Solução de problemas

- **"Não sei como posso ajudar"** no simulador: a skill não abriu. Confira o `invocationName`
  no JSON Editor (não pode ficar "change me") e se o **Build skill** terminou.
- **PC não liga:** confira `ethtool <placa> | grep Wake-on` (deve mostrar `g`), a BIOS e se
  `WOL_BROADCAST` bate com a sua rede. O PC precisa estar desligado normalmente (não na tomada).
- **"Não consegui executar o comando":** veja `journalctl -u alexa-pc-bridge` na ponte e se o
  agente responde (`systemctl status alexa-pc-agent` no PC).

## Licença

Escolha uma licença antes de publicar (sugestão: MIT).
