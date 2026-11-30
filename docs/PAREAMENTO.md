# Pareamento e conexão (Etapa 3)

## Fluxo

1. Bandeja → **Abrir ou visualizar QR Code** (abre `http://127.0.0.1:8765/pair.html` no notebook).
2. Aponte a câmera do Android para o QR Code e abra o link.
3. O painel guarda o token no aparelho (`localStorage`) e **limpa o endereço** da barra.

O token viaja no *fragmento* da URL (`#t=...`): ele não é enviado ao servidor, não aparece em logs
de acesso e é removido da barra assim que o painel carrega. O QR Code só contém o token e os
endereços do notebook — nenhum comando.

## Nome fixo (mDNS) × endereço IP

| Modo | Vantagem | Limitação |
|------|----------|-----------|
| Nome fixo `notebook.local` | Continua valendo se o IP mudar | Depende do Android e do roteador (ver abaixo) |
| Endereço IP | Funciona em qualquer rede | Se o IP mudar, é preciso novo QR Code |

O QR leva também o endereço **alternativo** (`alt`). Se o painel perder contato por alguns ciclos,
ele testa o alternativo (`/api/ping`) e, se responder, muda para ele levando o token. Só endereços
da rede local (`*.local`, 10.x, 172.16–31.x, 192.168.x) são aceitos como alternativo.

### Limitações do mDNS (não assuma que funciona)

- Muitos Android — principalmente antigos — **não resolvem `.local`** no Chrome. Nesse caso use o modo IP.
- Alguns roteadores/redes de convidados isolam clientes (*AP isolation*) ou bloqueiam multicast.
- O Firewall do Windows precisa permitir UDP 5353 na rede privada (o instalador cria a regra).
- Conflito de nome: se outro dispositivo já responde por `notebook.local`, o agente usa `notebook-2.local`
  (mostrado na janela de pareamento). O nome base pode ser alterado em `hostname` no `config.json`.
- Recomendado: **reserva de IP (DHCP) no roteador** para o notebook — evita a maior parte dos problemas.

## Reconexão

O painel faz polling a cada 2,5 s; ao perder a conexão aplica recuo progressivo (2,5 → 5 → 10 → 15 s),
pausa com a tela apagada e retoma imediatamente ao voltar (`visibilitychange`, `online`, `pageshow`).
O agente reavalia a rede a cada 30 s e refaz o registro mDNS se o IP mudou ou se o notebook acordou
da suspensão.

## Trocar o token / desconectar celulares

Bandeja → **Desconectar dispositivos (novo token)** ou o botão na janela de pareamento. Como o modelo
é de token único, trocar o token invalida **todos** os celulares de uma vez; cada um mostra
"não pareado" até escanear o novo QR Code.

## Riscos considerados

- QR Code visto por terceiros na rede local → aviso na janela, token trocável a qualquer momento.
- `/local/*` só atende o próprio notebook (IP loopback + `Host` de loopback + `Origin` idêntico),
  evitando DNS rebinding e CSRF de sites abertos no notebook.
