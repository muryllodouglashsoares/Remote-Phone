# Decisões arquiteturais

Formato: contexto → decisão → consequências.

## 1. Wi-Fi em vez de Bluetooth
Bluetooth exigiria pareamento e um protocolo próprio; como teclado HID só cobriria volume e mídia (nem brilho nem
abrir apps) e o estado não voltaria para a tela. No Wi-Fi a latência é imperceptível e o notebook pode devolver estado.
**Consequência:** celular e notebook precisam estar na mesma rede.

## 2. FastAPI no notebook
Python tem as melhores bibliotecas para Windows (pycaw, winrt, pystray) e o FastAPI dá validação (Pydantic) e
testes simples. Uvicorn roda em thread, convivendo com a bandeja. **Consequência:** um único processo, sem Electron/Node.

## 3. Painel web no Android
Nada a instalar ou publicar; funciona em qualquer navegador. O painel é HTML/CSS/JS sem frameworks, em ES2017 conservador
(sem `?.`/`??`), porque o aparelho é antigo. **Consequência:** sem PWA completa nem Wake Lock (exigem HTTPS) —
configure a tela do celular para "nunca desligar" enquanto carrega.

## 4. Autenticação por token
Um token aleatório por instalação, no cabeçalho `X-Token`, comparado em tempo constante. Sem contas/senhas/serviços externos.
**Consequência:** o modelo é de token único; trocar o token desconecta todos os celulares (e é assim que se "desconecta dispositivos").
Rastreamos dispositivos recentes (IP/modelo) só em memória, para a janela de pareamento.

## 5. Restrição à rede local
O middleware recusa IPs que não sejam privados/loopback/link-local. Defesa em profundidade com o Firewall do instalador
(somente perfil Privado). **Consequência:** acesso fora de casa/faculdade exigiria outro modelo (fora do escopo).

## 6. Lista controlada de aplicativos
O celular envia ids, nunca caminhos. O notebook calcula o **catálogo** (Menu Iniciar + ferramentas básicas + extras do
`config.json`) e o painel lista tudo de uma vez; abrir é `POST /api/apps/{id}/launch`, com o alvo resolvido no servidor.
Os **atalhos fixos** da aba Controle (VS Code, GitHub, Firefox, Git Bash, Figma, Spotify) seguem a mesma regra: o servidor
procura a instalação, depois o menu Iniciar, depois o site/protocolo (`agent/services/shortcuts.py`).
**Consequência:** apps da Microsoft Store (UWP) sem atalho no Menu Iniciar não aparecem; entram como extras no `config.json`.

## 7. Confirmação de ações destrutivas no servidor
Desligar/reiniciar exigem um código de uso único, vinculado à ação e válido por 15 s, emitido por um endpoint separado.
Esconder um botão não protege uma ação. O desligamento usa `shutdown /t 10`, cancelável por `shutdown /a`.

## 8. Pareamento por QR com token no fragmento
`http://host:8765/#t=...`: o fragmento não vai ao servidor nem a logs de acesso e é apagado da barra ao carregar.
O QR leva também o endereço alternativo (`alt`), aceito apenas se for da rede local (`.local` ou IP privado), para que um QR
forjado não faça o painel enviar o token a um endereço externo.

## 9. mDNS (`notebook.local`) com fallback por IP
Resolve a troca de IP sem configurar o roteador. Mas Android antigo e certas redes não resolvem `.local`, então o IP
é sempre oferecido (e o painel tenta o endereço alternativo quando perde contato). O publicador reavalia a rede a cada 30 s e
refaz o registro após troca de IP ou suspensão; em conflito de nome usa `notebook-2.local`.
**Consequência:** recomendamos reserva de IP no roteador.

## 10. Pareamento/gestão só no loopback
`/local/*` atende apenas o próprio notebook (IP + `Host` + `Origin`), pois entrega o token. Isso impede que o celular (ou um site
aberto no notebook, via DNS rebinding/CSRF) leia ou troque o token.

## 11. Aplicativo na bandeja
`pystray` + `winreg` (HKCU\Run, sem administrador) + mutex nomeado + logs rotativos. Dados em `%APPDATA%\PhoneRemote`, pois
`Program Files` não é gravável. **Consequência:** a bandeja não é testável em CI; ficou fina (a lógica está em módulos testados).

## 12. Distribuição
PyInstaller (executável único, sem console) + Inno Setup (atalhos, Firewall privado TCP 8765 e UDP 5353 para mDNS, autostart, desinstalação
que não apaga dados em silêncio). Release automatizada por tag em GitHub Actions (Windows). Sem atualização automática (backlog).

## 13. Serviços substituíveis
Cada integração com o Windows é uma classe pequena injetada em `create_app`. Isso permite testar rotas, validação e segurança sem hardware —
e foi o que viabilizou 160+ testes. O custo: o comportamento real das classes `Windows*` só se prova em Windows (ver roteiro manual).


## 14. Abrir app = iniciar, localizar a janela, maximizar e ativar (`agent/services/windows.py`)
- **Iniciar** com `ShellExecuteExW` (mesma semântica de `os.startfile`: exe, `.lnk`, pasta, URL, protocolo), que devolve o PID quando o Windows informa um.
- **Achar a janela sem atraso fixo:** uma thread de segundo plano consulta as janelas de aplicativo (visíveis, sem dono, com moldura e título, não *cloaked*) com intervalo crescente (0,1→0,5 s) até 20 s, e age assim que a janela existe. Primeiro procura janelas do PID e de seus filhos; se o processo já saiu (UWP, apps que repassam a uma instância aberta) aceita a janela **nova** ou a que ganhou o foco. A requisição do celular não espera.
- **Já aberto:** se o exe tem janela, ela é restaurada, maximizada e ativada em vez de abrir outra instância. Aberto **sem** janela (bandeja) → inicia o alvo normalmente. Atalho com argumentos (ex.: perfil do Chrome) não é tratado como "o app aberto". Toques repetidos em até 4 s não criam 2ª instância.
- **Maximizar só quando há botão de maximizar** (`WS_MAXIMIZEBOX`): diálogos e apps de tamanho fixo não são esticados.
- **Política de foreground do Windows:** um processo em segundo plano normalmente não pode trazer janelas à frente. Usamos `AttachThreadInput` com a janela ativa (temporário e sempre desfeito); se for recusado, a janela sobe ao topo alternando `TOPMOST` e `SwitchToThisWindow`, mesmo sem foco. **Não** alteramos `ForegroundLockTimeout` nem enviamos teclas falsas (efeitos colaterais globais). Janelas de apps elevados (UIPI), tela bloqueada e UAC não podem ser ativadas.
- **Limitação aceita:** o modo de acompanhar "janela nova" pode, raramente, escolher uma janela alheia que surja no mesmo instante. Só vale quando o PID do app não está disponível.
- Testado com Win32 simulado (`tests/fakewin.py`); o comportamento real precisa do roteiro manual F2.

## 15. Sem ambientes e sem cadastro manual de apps
O recurso de ambientes foi removido, e a lista de apps deixou de ser um cadastro: a aba Apps mostra o catálogo inteiro
com busca. Uma única fonte de verdade (o que está instalado) elimina adicionar/renomear/reordenar/remover e a
sincronização entre lista e ambientes. A chave `environments` de `config.json` antigos é descartada ao salvar.

## 16. Ícones
`SHGetFileInfo` + lista de imagens *jumbo* do shell (até 256 px), recortada e reduzida a ≤128 px; cai no ícone de 32 px se a lista falhar; apps da Microsoft Store (ex.: Spotify) usam o item `shell:AppsFolder\\<AUMID>`, pois o alias em `WindowsApps` só tem o ícone genérico. Logos oficiais guardadas localmente (`static/brands/<app>.png` ou `%APPDATA%\PhoneRemote\brands`) têm prioridade e nunca são baixadas. Cache em disco (`icons-v4`), invalidado quando o exe é mais novo; uma extração por vez; falhas lembradas por 10 min; pré-aquecimento em segundo plano ao iniciar. O painel baixa até 4 ícones em paralelo, com cache HTTP de 1 dia, e usa um **glifo genérico** (por tipo de alvo: web, pasta, configurações, música…) enquanto não há ícone real. Nenhum serviço externo.

## 17. Tela cheia e Wake Lock no celular
Fullscreen API exige gesto do usuário (o botão) e não existe no iPhone: sem ela o **modo painel compacto** funciona igual e o usuário é avisado. **Wake Lock só existe em contexto seguro (HTTPS/localhost)** e o painel roda em `http://` na rede local, então na prática ficará **indisponível** nesse uso; a opção aparece desabilitada com a explicação. Alternativas fora do escopo (decisão do dono): HTTPS local com certificado confiável, a *flag* `unsafely-treat-insecure-origin-as-secure` do Chrome, ou o tempo de tela do Android. Quando disponível, é liberado ao sair do modo e pedido de novo ao voltar à aba.

## 18. Hora do notebook sem requisições extras
`/api/status` (já consultado) devolve a hora local ISO com fuso; o painel calcula a diferença para o relógio do celular e mostra `HH:mm` no fuso do notebook, redesenhando só a cada virada de minuto. Variações menores que 2 s não trocam a referência (o minuto não pisca).


## Barra de progresso da música e histórico de uso (decisões)
- **Posição vem do Windows, não de estimativa.** `GetTimelineProperties` informa início/fim/posição e o instante da última atualização; o agente soma o tempo decorrido só se estiver tocando. Sem duração (ao vivo, player sem suporte) não há `timeline` e a barra fica indisponível: nunca se simula progresso. `seekable` vem de `IsPlaybackPositionEnabled`; sem ele o `POST /nowplaying/seek` responde `409`.
- **Poucas consultas.** O painel já consulta `/nowplaying` a cada 3 s; a barra avança com o relógio local (250 ms) e só adota a posição do servidor quando a faixa/duração/estado (play, pausa) mudou ou quando o desvio passa de 1,5 s. Logo após uma busca, a posição antiga que o player ainda informa é ignorada por 1,5 s.
- **Uso por id, só em sucesso.** O contador (`localStorage`, `pr_app_usage`) usa o id estável do catálogo e só soma depois que `POST /apps/{id}/launch` responde com sucesso; o app sobe de posição 0,9 s depois (o bloco não some debaixo do dedo). Ele fica no celular (cada aparelho tem o seu histórico) e não altera a descoberta de apps do notebook.
