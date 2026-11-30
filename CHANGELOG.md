# Changelog

Formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento [SemVer](https://semver.org/lang/pt-BR/).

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
