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
| 2 | Apps → Editar: adicionar do catálogo, renomear, reordenar, remover (2 toques) | Persiste após recarregar | ☐ |
| 3 | Ícones | Aparecem ícones reais; apps sem ícone mostram a letra | ☐ |
| 4 | Toques em dispositivo pequeno | Botões confortáveis (≥ 44 px), sliders sem travar | ☐ |

## F. Funcionalidades do dia a dia (Etapa 6)
| # | Passo | Esperado | OK? |
|---|---|---|---|
| 1 | Tocar algo no Spotify/YouTube | Cartão mostra título, artista e app; vazio amigável sem player | ☐ |
| 2 | Ambientes (Estudo/Aula/Descanso) | Abrem os apps configurados; os já abertos são pulados | ☐ |
| 3 | Editar apps de um ambiente | Persiste | ☐ |
| 4 | Bloquear / Suspender / Capturar tela | Funcionam; captura aparece no painel e pode ser salva | ☐ |
| 5 | Desligar/Reiniciar | Pede confirmação, contagem de 10 s, **Cancelar** funciona (teste o cancelamento!) | ☐ |
| 6 | Slides (PowerPoint em apresentação) | Anterior/Próximo funcionam | ☐ |
| 7 | Mesa: relógio, bateria, Pomodoro (iniciar, pausar, pular, presets) | Corretos; aviso ao fim; sobrevive a recarregar | ☐ |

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
