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
O celular envia ids, nunca caminhos. Para "adicionar app" pelo painel sem aceitar caminhos, o notebook calcula um
**catálogo** (Menu Iniciar + ferramentas básicas) e o celular escolhe por chave. Campos extras são rejeitados (`extra="forbid"`).
**Consequência:** apps da Microsoft Store (UWP) não aparecem no catálogo; podem ser adicionados editando o `config.json` no notebook.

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
