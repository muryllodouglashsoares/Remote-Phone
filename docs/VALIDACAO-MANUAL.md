# Roteiro de validação manual

O ambiente de desenvolvimento do Claude **não tem Windows nem Android físico**, então tudo abaixo precisa ser
executado por você. Marque cada item; anote falhas com: versão do Windows, modelo do notebook, versão do
Chrome/Android e a saída de `python -m agent --diagnose` (ou `PhoneRemote.exe --diagnose` a partir de um terminal).

Logs: `%APPDATA%\PhoneRemote\logs\phone-remote.log`.

## A. Diagnóstico (Etapa 0)
Rode `python -m agent --diagnose`. Cada linha deve ser `[ OK ]`. Esperados como falha em alguns PCs:
brilho (monitor externo/desktop), bateria (desktop), faixa atual (sem player aberto → "sem sessão ativa" é OK).

## B. Controles — do Android ao notebook (Etapa 0)
| # | Ação no celular | Resultado esperado | OK? |
|---|---|---|---|
| 1 | Arrastar o slider de volume | Volume do Windows acompanha, sem travar | ☐ |
| 2 | Botões − / + do volume | ±5 pontos | ☐ |
| 3 | Mudo / reativar | Ícone de mudo do Windows alterna; painel reflete | ☐ |
| 4 | Com som mudo, subir o volume | Som é reativado | ☐ |
| 5 | Brilho (slider e − / +) | Brilho da tela interna muda; **em monitor sem suporte o controle não aparece** | ☐ |
| 6 | Play/pause, próxima, anterior (Spotify e YouTube) | Reagem; o ícone play/pause acompanha o estado | ☐ |
| 6a | Barra de progresso (Spotify): tempo atual/total, deixar tocar 10 s, pausar, retomar | Mostra a posição real; avança; para na pausa; volta a andar ao retomar; troca de faixa reinicia a barra | ☐ |
| 6b | Arrastar/tocar na barra | A música pula para o ponto escolhido no notebook; a barra não "volta" para o ponto antigo | ☐ |
| 6c | Player sem busca ou sem duração (transmissão ao vivo, alguns sites no Chrome) | Barra desabilitada ou `--:--`; capa, título e demais botões seguem funcionando | ☐ |
| 6d | Capa em retrato e paisagem | Capa quadrada e grande, sem distorção; título longo não quebra o layout; logo do app ao lado do nome | ☐ |
| 7 | Mexer no volume pelo teclado do notebook | Painel atualiza em ~3 s | ☐ |
| 8 | Abrir cada app da lista | Abre; app inexistente → mensagem genérica, sem caminho | ☐ |

## C. Bandeja, instalação e início (Etapas 2 e 4) — em um Windows limpo/VM
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Instalar `PhoneRemote-Setup.exe` (marcar "Iniciar com o Windows") | Instala; ícone na bandeja | ☐ |
| 2 | Menu da bandeja | Todos os itens funcionam (QR, painel, Apps, pasta, autostart, estado, sair) | ☐ |
| 3 | Abrir o app duas vezes | Segunda instância avisa e encerra | ☐ |
| 4 | `netsh advfirewall firewall show rule name=all \| findstr "Phone Remote"` | 2 regras, perfil Private (TCP 8765, UDP 5353) | ☐ |
| 5 | Reiniciar o Windows | App volta sozinho, sem console | ☐ |
| 6 | Alternar "início automático" no menu | `HKCU\...\Run\PhoneRemote` aparece/some | ☐ |
| 7 | Sair pelo menu | Processo encerra; porta 8765 livre | ☐ |
| 8 | Desinstalar | Bandeja some, regras e chave Run removidas; pergunta sobre `%APPDATA%\PhoneRemote` (padrão: não apagar) | ☐ |
| 9 | Reinstalar por cima | Token e apps preservados | ☐ |

## D. Pareamento e conexão (Etapa 3)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Bandeja → QR Code; escanear com a câmera do Android | Painel abre; barra de endereço limpa; página do notebook mostra "Celular conectado" | ☐ |
| 2 | Fechar e reabrir o Chrome | Continua pareado | ☐ |
| 3 | Modo **Nome fixo** (`notebook.local`) abre no seu Android? | Sim/Não — se não, use o modo IP (documente) | ☐ |
| 4 | Trocar o IP do notebook (reconectar o Wi-Fi/DHCP) | Painel recupera sozinho (nome fixo) ou via endereço alternativo; senão, novo QR | ☐ |
| 5 | Suspender e acordar o notebook | Painel mostra "Reconectando…" e volta | ☐ |
| 6 | Desligar o Wi-Fi do celular por 10 s | Painel volta; sem rajada de requisições (ver log/rede) | ☐ |
| 7 | Bandeja → "Desconectar dispositivos (novo token)" | Celular mostra "não pareado"; novo QR funciona | ☐ |
| 8 | Abrir `http://IP:8765/pair.html` **a partir do celular** | Bloqueado (403) | ☐ |
| 9 | Rede com `notebook.local` ocupado por outro dispositivo | App usa `notebook-2.local` (veja o QR) | ☐ |

## E. Painel (Etapa 5)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Retrato e paisagem, com as 3 áreas | Sem rolagem na área Controle; navegação inferior/lateral | ☐ |
| 2 | Apps: abrir a aba (sem busca) e abrir 3 apps, um deles 2 vezes; recarregar a página | Todos os apps aparecem de uma vez; os usados sobem para **Mais utilizados** (mais usado primeiro; empate A-Z) e a ordem persiste após recarregar; abertura que falha não conta | ☐ |
| 3 | Ícones | Aparecem ícones reais nítidos; apps sem ícone mostram um glifo genérico (traço, borda tracejada), nunca uma letra | ☐ |
| 4 | Toques em dispositivo pequeno | Botões confortáveis (≥ 44 px), sliders sem travar | ☐ |

## F. Funcionalidades do dia a dia (Etapa 6)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Tocar algo no Spotify/YouTube | Cartão mostra a **capa do álbum**, título, artista e app; ao trocar de faixa a capa muda (sem mostrar a anterior por mais de ~10 s); vazio amigável sem player | ☐ |
| 2 | Aba Controle → atalhos fixos (VS Code, GitHub, Firefox, Git Bash, Figma, Spotify) | Centralizados; cada toque abre o app/site maximizado e em primeiro plano; app não instalado mostra aviso e o bloco fica esmaecido | ☐ |
| 3 | Modo Mesa | O relógio grande mostra as horas (HH:mm) e atualiza a cada minuto | ☐ |
| 4 | Bloquear / Suspender / Capturar tela | Funcionam; captura aparece no painel e pode ser salva | ☐ |
| 5 | Desligar/Reiniciar | Pede confirmação, contagem de 10 s, **Cancelar** funciona (teste o cancelamento!) | ☐ |
| 6 | Slides (PowerPoint em apresentação) | Anterior/Próximo funcionam | ☐ |
| 7 | Mesa: relógio, bateria, Pomodoro (iniciar, pausar, pular, presets) | Corretos; aviso ao fim; sobrevive a recarregar | ☐ |

## F2. Melhorias de launcher e celular (exigem Windows real e Android físico)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Tocar em um app fechado (Bloco de Notas, navegador) com outra janela em foco | Abre **maximizado e na frente**, com foco | ☐ |
| 2 | Tocar num app lento (ex.: Word, Steam) | Painel responde na hora; a janela sobe e maximiza quando aparece (sem esperar tempo fixo) | ☐ |
| 3 | Tocar em app já aberto: minimizado e atrás de outras janelas | Janela existente é restaurada, maximizada e ativada; **nenhuma 2ª instância** | ☐ |
| 4 | Tocar em app na bandeja (Spotify/Discord fechados para a bandeja) | A janela volta a aparecer | ☐ |
| 5 | Calculadora, Configurações, pasta, URL, atalho `.lnk` | Abrem e ficam na frente (a calculadora não é esticada) | ☐ |
| 6 | Foco recusado pelo Windows (jogo em tela cheia, app como administrador, tela bloqueada) | A janela sobe sem foco ou não é ativada; nada trava (veja o log) | ☐ |
| 7 | Dois toques rápidos no mesmo app | Só uma instância | ☐ |
| 8 | Aba Apps com muitos apps (30+) | Todos visíveis, rolagem fluida, ícones chegam sem travar o painel | ☐ |
| 9 | Ícones: exe, `.lnk`, Spotify (`spotify:`), Configurações, pasta | Ícone real nítido quando existe; glifo genérico quando não | ☐ |
| 9a | Colocar `visual-studio-code.png` em `%APPDATA%\PhoneRemote\brands` e recarregar a aba Apps | O app passa a usar a logo local (sem deformar) | ☐ |
| 9b | Abrir `http://IP:8765/pair.html` (clique na bandeja) e o painel; ver a aba do navegador | Favicon novo (celular + notebook + Wi-Fi vermelho) nas duas páginas; se ainda aparecer o antigo, atualizar com Ctrl+F5 | ☐ |
| 9c | Instalar o painel como app (Chrome → "Adicionar à tela inicial") | Ícone novo na tela inicial (192/512, versão maskable sem cantos brancos) | ☐ |
| 10 | Tela cheia no Chrome/Firefox/Samsung Internet (Android) em retrato e paisagem, com notch/navegação por gestos | Sem barras do navegador; nada cortado; **voltar** sai do modo | ☐ |
| 11 | Navegador sem tela cheia (iPhone/Safari, WebView) | Modo painel compacto e aviso, sem quebrar | ☐ |
| 12 | Sistema → "Manter a tela ligada" em `http://IP:8765` | Aparece **desabilitado com explicação** (Wake Lock exige HTTPS/localhost) | ☐ |
| 13 | Idem em contexto seguro (HTTPS, ou Chrome com `unsafely-treat-insecure-origin-as-secure` para o endereço) | Com o modo ativo a tela não apaga; ao sair, volta ao normal | ☐ |
| 14 | Hora ao lado do nome | Igual à do notebook (teste com fuso/hora do celular diferentes), muda sozinha | ☐ |

## G. Segurança (rápido)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | `config.json` e logs | Logs não contêm o token nem URLs de pareamento | ☐ |
| 2 | Painel com token errado | Volta para "não pareado" e apaga o token guardado | ☐ |

## Limitações conhecidas
- Brilho só em telas que aceitam controle (normalmente a interna).
- Teclas de mídia afetam o player que o Windows considerar ativo.
- Apps da Microsoft Store não aparecem no catálogo de apps.
- mDNS pode não funcionar em alguns Androids/roteadores (fallback: IP).
- HTTP sem TLS: use apenas em rede confiável.
