# Changelog

Formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]
### Adicionado
- Aba Apps como **matriz** (todos os apps visíveis, grid responsivo, toque abre direto) com ícones de até 96 px e glifo genérico de reserva (nunca uma letra).
- Apps abrem **maximizados e em primeiro plano**; app já aberto tem a janela existente restaurada, maximizada e ativada (sem 2ª instância); apps lentos são acompanhados por eventos/consulta com recuo, sem atraso fixo.
- **Ambientes do usuário**: criar (`POST /api/environments`), editar, excluir (`DELETE /api/environments/{id}`) e executar. Seção discreta e recolhível logo após a matriz.
- **Modo tela cheia** no celular (Fullscreen API com fallback), layout compacto, e opção de **manter a tela ligada** (Wake Lock, tratada quando indisponível).
- **Hora do notebook** ao lado do nome (`/api/status` passou a trazer `time`; sem requisição extra).
- `GET /api/apps/catalog/{key}/icon`; `/api/apps` e `/api/apps/catalog` trazem `kind` (glifo genérico); `POST /api/apps/{id}/launch` informa `action` (`launched`/`activated`).

### Alterado
- Novas instalações **não têm ambientes** (antes eram criados Estudo/Aula/Descanso). Ambientes já salvos são preservados, sem migração destrutiva.
- Cache de ícones em `icons-v2` (a pasta antiga `icons`, de 32 px, deixa de ser usada e pode ser apagada); extração em 1 por vez, com invalidação quando o executável é atualizado.
- Ambientes: app já aberto não é reaberto, mas a janela dele vem para a frente.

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
