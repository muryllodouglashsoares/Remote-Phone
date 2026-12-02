# Changelog

Formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]
### Adicionado
- **Capa do álbum** no card da faixa atual (aba Controle): lida da sessão de mídia do Windows, reduzida a 512 px (JPEG) e servida por `GET /api/nowplaying/cover`; `/api/nowplaying` passou a trazer `cover` (id) só quando há capa, e o painel baixa a imagem apenas quando o id muda. Nova dependência no Windows: `winrt-Windows.Storage.Streams`.
- **Atalhos fixos** na aba Controle, centralizados: VS Code, GitHub, Firefox, Git Bash, Figma e Spotify (`GET /api/shortcuts`, `POST /api/shortcuts/{id}/launch`, `GET /api/shortcuts/{id}/icon`). O notebook resolve o alvo (instalação conhecida → menu Iniciar → site/protocolo); o celular só envia o id.
- **Busca** na aba Apps (sem diferenciar caixa nem acentos) com título e campo fixos ao rolar.
- Nova **logo** (celular + notebook) em todos os lugares: painel (favicon, tela inicial do celular, manifest), bandeja, `icon.ico` do executável e do instalador. Gerada por `packaging/make_icon.py` a partir de `packaging/logo-source.jpg`.

### Corrigido
- **Relógio do modo mesa** mostrava só `--:--`: o cabeçalho e o modo mesa usavam o mesmo `id="clock"`. Agora o da mesa é `desk-clock`, e um teste impede ids repetidos.

### Removido
- **Ambientes** (`/api/environments*`, tela, `config.json`). A chave `environments` de configurações antigas é descartada ao salvar.
- **Editar/Adicionar app**: a aba Apps agora lista **todos** os apps do notebook de uma vez. Saíram `POST/PATCH/DELETE /api/apps`, `PUT /api/apps/order` e `/api/apps/catalog*`; `GET /api/apps` devolve o catálogo inteiro. O `apps` do `config.json` virou lista opcional de extras (sites, pastas).

### Adicionado (versões anteriores deste ciclo)
- Aba Apps como **matriz** (todos os apps visíveis, grid responsivo, toque abre direto) com ícones de até 96 px e glifo genérico de reserva (nunca uma letra).
- Apps abrem **maximizados e em primeiro plano**; app já aberto tem a janela existente restaurada, maximizada e ativada (sem 2ª instância); apps lentos são acompanhados por eventos/consulta com recuo, sem atraso fixo.
- **Modo tela cheia** no celular (Fullscreen API com fallback), layout compacto, e opção de **manter a tela ligada** (Wake Lock, tratada quando indisponível).
- **Hora do notebook** ao lado do nome (`/api/status` passou a trazer `time`; sem requisição extra).
- `GET /api/apps/{id}/icon`; `/api/apps` traz `kind` (glifo genérico); `POST /api/apps/{id}/launch` informa `action` (`launched`/`activated`).

### Alterado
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
