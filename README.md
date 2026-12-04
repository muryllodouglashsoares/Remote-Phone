# Phone Remote

![CI](../../actions/workflows/ci.yml/badge.svg)

Transforme um celular Android antigo numa **micro Alexa de mesa** para o seu notebook Windows: volume,
brilho, música (com a capa do álbum), atalhos fixos, aplicativos, slides e um relógio/Pomodoro — tudo por Wi-Fi local,
sem instalar nada no celular (o painel é uma página web) e sem nuvem.

> **Status:** todas as etapas do roadmap foram implementadas e testadas com `pytest`/`node --test`.
> As integrações que dependem de Windows real, Android físico, roteador e instalador **ainda precisam ser
> validadas por você** — veja [`docs/VALIDACAO-MANUAL.md`](docs/VALIDACAO-MANUAL.md) e
> [`RELATORIO-IMPLEMENTACAO.md`](RELATORIO-IMPLEMENTACAO.md). As capturas abaixo usam **serviços simulados**.

## O problema

Eu tinha um celular velho parado e um notebook que, durante o estudo, exige largar o teclado só para mudar
o volume, pular uma música ou abrir o conjunto de apps da aula. A pergunta que guiou o projeto:
**qual é a maneira mais rápida de executar esta ação?** Se um toque resolve, não existe navegação de três etapas.

## Objetivo

Uma central de controle objetiva — não um dashboard administrativo — que reaproveita o celular como painel fixo
na mesa, usando o notebook como único servidor.

## Funcionalidades

| Área | O que faz |
|------|-----------|
| **Controle** | Volume, mudo, brilho (só se o hardware permitir), play/pause, faixa anterior/próxima e **faixa atual** (**capa grande**, título, artista, app com logo e **barra de progresso** com busca por toque/arraste, quando o player permite) via sessão de mídia do Windows — sem Spotify Web API, sem login. No fim da tela, **atalhos fixos** centralizados: VS Code, GitHub, Firefox, Git Bash, Figma e Spotify (o notebook acha cada um; se não estiver instalado, o painel avisa) |
| **Apps** | **Todos os apps do notebook de uma vez** (menu Iniciar + ferramentas básicas), com **"Mais utilizados"** no topo (ordenados pelo uso no celular); um toque abre o app **maximizado e em primeiro plano**, ou ativa a janela que já existe; **logos/ícones reais** dos executáveis (ou logos oficiais locais em `static/brands/`), com glifo genérico quando não há. Nada a cadastrar: a lista acompanha o que está instalado |
| **Celular como painel** | Botão de **tela cheia** (modo painel compacto, com *safe areas*, retrato e paisagem) e opção de **manter a tela ligada** (Wake Lock, só onde o navegador permite). A **hora do notebook** aparece ao lado do nome na tela Controle |
| **Mesa** | Relógio, estado e bateria do notebook, **Pomodoro** (foco/pausa, presets, aviso sonoro/vibração) — roda inteiro no celular |
| **Sistema** | Bloquear, suspender, capturar tela (a imagem só passa pelo seu Wi-Fi); desligar/reiniciar exigem confirmação **validada no servidor** e têm 10 s para cancelar |
| **Slides** | Dois botões enormes (anterior/próximo) para apresentações |
| **Conexão** | Pareamento por **QR Code**, nome fixo `notebook.local` (mDNS) com fallback por IP, reconexão automática, troca de token |
| **Bandeja do Windows** | Ícone com menu (QR, painel, apps, pasta de configuração, início automático, status, sair), logs com rotação, instância única |

<p>
  <img src="docs/media/controle-retrato.png" width="190" alt="Controle em retrato">
  <img src="docs/media/apps-retrato.png" width="190" alt="Apps em retrato">
  <img src="docs/media/mesa-retrato.png" width="190" alt="Modo mesa em retrato">
</p>
<p>
  <img src="docs/media/controle-paisagem.png" width="400" alt="Controle em paisagem">
  <img src="docs/media/mesa-paisagem.png" width="400" alt="Mesa em paisagem">
</p>

| Demonstração dos controles | Demonstração do pareamento |
|---|---|
| ![controles](docs/media/demo-controles.gif) | ![pareamento](docs/media/demo-pareamento.gif) |

*Capturas geradas por `tools/make_media.py` com serviços simulados, token e IP fictícios. Substitua por gravações
reais do seu aparelho quando validar o produto.*

## Arquitetura

```mermaid
flowchart LR
  subgraph Android["Celular Android (Chrome)"]
    P["Painel web<br/>Controle · Apps · Mesa"]
  end
  subgraph Win["Notebook Windows"]
    API["FastAPI :8765<br/>token + só rede local"]
    SVC["agent/services<br/>pycaw · screen_brightness_control<br/>teclas · winrt · Shell API"]
    T["Bandeja (pystray)<br/>logs · autostart · instância única"]
    M["mDNS (zeroconf)<br/>notebook.local"]
  end
  P -- "HTTP/Wi-Fi · X-Token" --> API
  API --> SVC
  T --- API
  M -. "resolve nome" .- P
```

| Pasta / arquivo | Responsabilidade |
|---|---|
| `agent/api.py` | Rotas autenticadas (`/api`); toda rota exige token, exceto `/api/ping` |
| `agent/local.py` | Pareamento e gestão (`/local`), **somente no próprio notebook** |
| `agent/security.py` | Rede local, token em tempo constante, dispositivos, confirmações de uso único |
| `agent/config.py` | `config.json`: porta, token, apps extras (em `%APPDATA%\PhoneRemote`) |
| `agent/services/windows.py` | Janelas do Windows: iniciar (ShellExecuteEx), localizar, maximizar e trazer à frente |
| `agent/services/` | Uma classe por integração com o Windows (substituíveis em testes) |
| `agent/mdns.py`, `pairing.py` | `notebook.local`, QR Code, endereços |
| `agent/tray.py`, `autostart.py`, `singleton.py`, `log.py`, `server.py` | Aplicativo de bandeja |
| `static/` | Painel (HTML/CSS/JS puro, sem bibliotecas; Inter e Lucide embutidos) |
| `packaging/` | PyInstaller, Inno Setup, `build.ps1` |
| `tests/` | `pytest` (backend) e `node --test` (painel) |
| `docs/` | Decisões, estudo de caso, pareamento, distribuição, validação |

## Tecnologias

Python 3.10+, FastAPI/Uvicorn, pycaw, screen_brightness_control, winrt (pywinrt), zeroconf, pystray, Pillow, qrcode,
psutil · HTML/CSS/JS sem framework · pytest, Ruff, GitHub Actions · PyInstaller, Inno Setup.

## Instalação

**Usuário final (Windows):** baixe `PhoneRemote-Setup.exe` da página de *Releases* e execute.
O instalador cria o atalho, as regras de Firewall (somente rede privada) e oferece início automático.
Depois: bandeja → **Abrir ou visualizar QR Code** → aponte a câmera do Android.

**Desenvolvimento:**

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m agent --diagnose     :: testa cada integração
.venv\Scripts\python -m agent --console      :: sem bandeja; logs no terminal
.venv\Scripts\python -m agent                :: com ícone na bandeja
```

Gerar executável e instalador: [`docs/DISTRIBUICAO.md`](docs/DISTRIBUICAO.md).
Desenvolver o painel sem Windows: `python tools/dev_server.py` (serviços **simulados**).

## Configuração

`%APPDATA%\PhoneRemote\config.json` (modelo em `config.example.json`; **nunca versione o seu**):

| Campo | Significado |
|---|---|
| `port` | Porta HTTP (padrão 8765; se mudar, ajuste a regra de Firewall) |
| `token` | Gerado na primeira execução. Trocar pela bandeja desconecta todos os celulares |
| `hostname` | Nome mDNS base (`notebook` → `notebook.local`) |
| `apps` | Opcional: extras que o menu Iniciar não lista (sites, pastas), no formato `{"name": "Google", "target": "https://www.google.com"}`; aparecem junto com os demais apps |

Logs: `%APPDATA%\PhoneRemote\logs\` (rotação 3 × 512 KB; sem tokens).

## Segurança

- Token aleatório (256 bits) em **todas** as rotas, comparado em tempo constante; o teste `test_every_api_route_requires_token` falha se uma rota nova esquecer a proteção.
- Só IPs da rede local (privado, loopback, link-local); IPv4 mapeado em IPv6 não burla o filtro.
- O celular **nunca** envia caminhos ou comandos: só ids e escolhas de um catálogo calculado no notebook. Campos extras são rejeitados.
- Desligar/reiniciar: código de confirmação de uso único (15 s) exigido **pelo servidor**; contagem cancelável.
- Pareamento e gestão (`/local`) só no próprio notebook (loopback + `Host` + `Origin`), contra DNS rebinding e CSRF.
- O token viaja no fragmento da URL (`#t=`), é guardado no celular e apagado da barra; logs mascaram tokens.
- Riscos conhecidos: o tráfego é HTTP (sem TLS) — qualquer um na mesma rede que veja o tráfego pode ler o token; use uma rede doméstica confiável. Veja [`docs/DECISOES-ARQUITETURAIS.md`](docs/DECISOES-ARQUITETURAIS.md).

## Roadmap

- [x] 0 Validar a base (revisão, correções, diagnóstico, roteiro) — *execução física pendente*
- [x] 1 Repositório e qualidade (módulos, pytest, Ruff, CI)
- [x] 2 Aplicativo de bandeja
- [x] 3 Pareamento por QR, mDNS e reconexão
- [x] 4 Executável e instalador — *teste em Windows limpo pendente*
- [x] 5 Painel final
- [x] 6 Faixa atual (com capa), atalhos fixos, ações do sistema, slides, modo mesa
- [x] 7 Documentação e release — *publicar a v1.0 só após a validação manual*
- Fora do escopo: HTTPS/PWA completa/Wake Lock, atualização automática, Linux/macOS, Spotify Web API, app nativo.

## Licença

MIT — veja [`LICENSE`](LICENSE).
