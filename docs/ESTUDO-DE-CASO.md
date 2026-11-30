# Estudo de caso: Phone Remote

## Problema
Um celular Android antigo parado e um notebook Windows usado para estudar. Mudar volume, pular música ou abrir o conjunto de
apps da aula obrigava a largar o teclado. O protótipo inicial (um `agent.py`, um `index.html` e dois scripts `.bat/.vbs`) provava a ideia,
mas dependia de Python instalado, de copiar um link com token e de editar JSON.

## Decisões
Wi-Fi + HTTP local (não Bluetooth), agente FastAPI, painel web (sem app nativo), token + rede local, lista fixa de apps, teclas de mídia
em vez da API do Spotify. Evolução em 8 etapas, com testes e documentação no começo — não no fim. Detalhes em [`DECISOES-ARQUITETURAIS.md`](DECISOES-ARQUITETURAIS.md).

## Arquitetura
Ver o diagrama no [README](../README.md). Em resumo: painel estático ⇄ API FastAPI (`/api` com token, `/local` só no loopback) ⇄ serviços Windows
substituíveis; bandeja, mDNS e logs ao redor.

## Desafios e como foram resolvidos
| Desafio | Solução |
|---|---|
| Testar integrações Windows sem Windows | Serviços como classes injetáveis + fakes; roteiro manual e `--diagnose` para o que só o hardware prova |
| "Adicionar app pelo painel" sem aceitar caminhos | Catálogo calculado no notebook; o celular escolhe por chave; campos extras rejeitados |
| Pareamento sem digitar token e sem vazar | Token no fragmento da URL; `alt` só da rede local; `/local` só no loopback com checagem de `Host`/`Origin` |
| IP que muda / mDNS que falha | Nome fixo **e** IP; watchdog de rede; troca automática para o endereço alternativo |
| Celular antigo | JS/CSS conservadores, sem bibliotecas, fonte e ícones embutidos, polling com recuo |
| Ação destrutiva por toque acidental | Confirmação exigida pelo servidor (código de uso único) + contagem cancelável |

## Erros encontrados (na revisão e nos testes)
Os itens abaixo vieram da **revisão do código e da suíte de testes** — ainda não de uso em campo (isso depende da validação em Windows/Android):
- Os objetos COM de áudio eram liberados **depois** de `CoUninitialize` (risco de crash intermitente) → liberados antes, com `gc.collect()`.
- `/api/status` falhava inteiro sem dispositivo de áudio, derrubando o painel → volume e brilho viraram opcionais e o painel oculta o que não existe.
- Consultas de brilho (WMI/DDC) a cada 2,5 s são lentas → cache de 5 s e detecção de suporte.
- Mensagens de erro vazavam o caminho do executável → detalhes só no log.
- Endereços IPv4 mapeados em IPv6 poderiam passar pelo filtro de rede → normalização antes da checagem.
- Subir o volume com o som mudo não reativava o som → agora reativa.
- Duas rotas `/api` só descobriam falta de proteção em revisão manual → teste que percorre o esquema OpenAPI e exige 401 em todas.
- Um QR forjado poderia fazer o painel enviar o token a outro host → `alt` validado (só `.local`/IP privado) e testado em Node.

## Aprendizados
- Testes e documentação no início (CI desde a Etapa 1) pagaram-se em cada etapa seguinte.
- Isolar hardware atrás de interfaces pequenas vale mais do que mockar bibliotecas.
- Segurança é um conjunto de pequenas decisões (fragmento da URL, `Host`, confirmação no servidor), não um recurso.
- Honestidade sobre o que **não** foi testado é parte do produto: o relatório separa "feito" de "pendente de validação".

> *Espaço para você:* após validar em Windows/Android, acrescente aqui os problemas reais encontrados e como os resolveu.
