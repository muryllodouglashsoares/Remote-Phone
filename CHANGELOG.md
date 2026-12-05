# Changelog

Formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]
### Corrigido
- **Ícone do Spotify genérico** (atalho da aba Controle e logo do player): na versão da Microsoft Store o Spotify só tinha o atalho `WindowsApps\Spotify.exe`, cujo ícone é o do Windows. O ícone agora vem do item do shell do app (`shell:AppsFolder\<AUMID>`, logo real do pacote); a instalação clássica (`%APPDATA%\Spotify`) continua tendo prioridade. Cache em `icons-v4` (o `icons-v3` guardava o ícone genérico e deixa de ser usado).
- **Ícones sem símbolo** (botões só com o fundo): o sprite `static/icons.svg`, referenciado por todo `<use href="/icons.svg#i-…">`, não estava no projeto (é gerado por `tools/build_sprite.py`). Sprite regenerado com os 56 ícones usados; novos testes garantem que o arquivo existe, é servido como `image/svg+xml` e que todo id citado no HTML/JS (e os glifos genéricos de `app_kind` e dos atalhos fixos) existe nele.

### Alterado
- **Aba Controle sem rolagem**: capa → barra de progresso (logo abaixo) → título/artista/app → reprodução → volume → brilho → atalhos fixos (logo abaixo do brilho, em uma linha). A capa recebe a altura que sobra (container query sobre a área real, sem `vh`); retrato empilha, paisagem usa duas colunas; em altura curta volume e brilho viram uma linha. Navegadores sem container queries mantêm o layout simples (que rola). `tools/e2e_controle.py` valida 13 viewports.
### Adicionado
- **Barra de progresso da música** (aba Controle): duração e posição reais da sessão de mídia do Windows (`GetTimelineProperties`), com toque/arraste para mudar a posição (`TryChangePlaybackPositionAsync`). `/api/nowplaying` passou a trazer `timeline {duration_ms, position_ms, seekable}` **somente quando o player informa** (sem ela, a barra fica indisponível com `--:--`: nada é inventado); novo `POST /api/nowplaying/seek` (`409` se o player não permite buscar). O painel avança a barra com o relógio local entre as consultas e só corrige desvios > 1,5 s.
- **Capa grande** na aba Controle (quadrada, `object-fit: cover`), com título, artista e o app que toca **com o logo dele** (`/api/nowplaying` traz `app_id` quando o player é um app do catálogo).
- **"Mais utilizados"** na aba Apps: histórico de uso por id do app (`localStorage`, `pr_app_usage`), contado só quando o notebook confirma a abertura; lista ordenada por frequência (empate: A-Z). Nenhum app é removido por nunca ter sido usado.
- **Logos locais opcionais**: `static/brands/` (ou `%APPDATA%\PhoneRemote\brands`) com `nome-do-app.png` tem prioridade sobre o ícone extraído do executável; ícones de apps abertos por protocolo (`spotify:`, `ms-settings:`) passam a vir do executável conhecido.
- **Novo favicon** (celular + notebook + Wi-Fi vermelho) em `favicon.ico`, `favicon.png` (32), `icon-192.png`, `icon-512.png` e `icon-maskable-512.png`, aplicado a `index.html`, `pair.html` (a página que a bandeja abre) e ao manifesto, com `?v=2` para vencer o cache do navegador. Gerado por `packaging/make_favicon.py` a partir de `packaging/favicon-source.png`.
- **Capa do álbum** no card da faixa atual (aba Controle): lida da sessão de mídia do Windows, reduzida a 512 px (JPEG) e servida por `GET /api/nowplaying/cover`; `/api/nowplaying` passou a trazer `cover` (id) só quando há capa, e o painel baixa a imagem apenas quando o id muda. Nova dependência no Windows: `winrt-Windows.Storage.Streams`.
- **Atalhos fixos** na aba Controle, centralizados: VS Code, GitHub, Firefox, Git Bash, Figma e Spotify (`GET /api/shortcuts`, `POST /api/shortcuts/{id}/launch`, `GET /api/shortcuts/{id}/icon`). O notebook resolve o alvo (instalação conhecida → menu Iniciar → site/protocolo); o celular só envia o id.
- **Busca** na aba Apps (sem diferenciar caixa nem acentos) com título e campo fixos ao rolar.
- Nova **logo** (celular + notebook) em todos os lugares: painel (favicon, tela inicial do celular, manifest), bandeja, `icon.ico` do executável e do instalador. Gerada por `packaging/make_icon.py` a partir de `packaging/logo-source.jpg`.

### Corrigido
- **Relógio do modo mesa** mostrava só `--:--`: o cabeçalho e o modo mesa usavam o mesmo `id="clock"`. Agora o da mesa é `desk-clock`, e um teste impede ids repetidos.

### Removido
- **Busca** da aba Apps (campo, estilos e filtro): a lista agora é ordenada pelo uso.
- `static/icon-64.png` (favicon antigo) e a geração de `icon-64/192/512` em `packaging/make_icon.py`; a bandeja (`icon-256.png`) e o executável (`icon.ico`) seguem em `make_icon.py`.
- **Ambientes** (`/api/environments*`, tela, `config.json`). A chave `environments` de configurações antigas é descartada ao salvar.
- **Editar/Adicionar app**: a aba Apps agora lista **todos** os apps do notebook de uma vez. Saíram `POST/PATCH/DELETE /api/apps`, `PUT /api/apps/order` e `/api/apps/catalog*`; `GET /api/apps` devolve o catálogo inteiro. O `apps` do `config.json` virou lista opcional de extras (sites, pastas).

### Adicionado (versões anteriores deste ciclo)
- Aba Apps como **matriz** (todos os apps visíveis, grid responsivo, toque abre direto) com ícones de até 96 px e glifo genérico de reserva (nunca uma letra).
- Apps abrem **maximizados e em primeiro plano**; app já aberto tem a janela existente restaurada, maximizada e ativada (sem 2ª instância); apps lentos são acompanhados por eventos/consulta com recuo, sem atraso fixo.
- **Modo tela cheia** no celular (Fullscreen API com fallback), layout compacto, e opção de **manter a tela ligada** (Wake Lock, tratada quando indisponível).
- **Hora do notebook** ao lado do nome (`/api/status` passou a trazer `time`; sem requisição extra).
- `GET /api/apps/{id}/icon`; `/api/apps` traz `kind` (glifo genérico); `POST /api/apps/{id}/launch` informa `action` (`launched`/`activated`).

### Alterado
- **Interface mais compacta** em todas as abas e modos (retrato, paisagem, kiosk): botões, cartões, abas, ícones e espaçamentos menores, preservando áreas de toque de 48 px. **Mesa**: o conjunto relógio + Pomodoro é centralizado na vertical (flex/grid, sem margem fixa; rola sem cortar em telas baixas).
- Ícones de apps com até **128 px** (telas 3x) e cache em `icons-v3` (a pasta `icons-v2` deixa de ser usada e pode ser apagada).
- Cache de ícones em `icons-v2` (a pasta antiga `icons`, de 32 px, deixa de ser usada e pode ser apagada); extração em 1 por vez, com invalidação quando o executável é atualizado.

## [1.0.0] — preparada, ainda não publicada
Publicar somente após o roteiro `docs/VALIDACAO-MANUAL.md` (Windows real + Android físico + instalação limpa).

### Adicionado
- Painel final: áreas Controle, Apps e Mesa; retrato e paisagem; tema preto/vermelho; Inter e Lucide embutidos.
- Faixa atual (título, artista, app), ambientes, ações do sistema, controle de slides, modo mesa com Pomodoro.
- Gerenciamento de apps pelo painel (catálogo, renomear, reordenar, remover) e ícones dos executáveis.
- Aplicativo de bandeja, início automático, instância única, logs com rotação, configuração em `%APPDATA%\PhoneRemote`.
- Pareamento por QR Code, `notebook.local` (mDNS), reconexão automática, troca de token.
- Executável (PyInstaller), instalador (Inno Setup) e release por tag.
- Testes (`pytest`, `node --test`), Ruff, GitHub Actions.

### Alterado
- Código reorganizado em `agent/` (antes um único `agent.py`); ids de apps agora são strings estáveis.
- `/api/mute` aceita `{"muted": bool}` (sem corpo continua alternando).

### Corrigido
- Liberação de objetos COM, `/api/status` resiliente a hardware ausente, cache de brilho, erros sem caminhos, filtro de IP com IPv4 mapeado.

### Removido
- `run.bat`, `run_hidden.vbs`, `LEIA-ME.txt` (substituídos pela bandeja, instalador e README).
