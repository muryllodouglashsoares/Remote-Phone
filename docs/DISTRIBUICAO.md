# Distribuição (Etapa 4)

## Gerar o executável e o instalador (no Windows)

Pré-requisitos: Python 3.10+ e [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
./packaging/build.ps1            # dist\PhoneRemote.exe + dist\PhoneRemote-Setup.exe
./packaging/build.ps1 -SkipInstaller   # só o executável
```

O script instala as dependências, gera o ícone, roda o PyInstaller (`packaging/phone-remote.spec`,
executável único, sem console, com `static/` embutido), confere `--version` e `--check-bundle`, e
compila `packaging/installer.iss`. No GitHub, enviar uma tag `vX.Y.Z` executa o mesmo processo
(`.github/workflows/release.yml`) e anexa o instalador à release.

## O que o instalador faz

- Instala em `Program Files\Phone Remote` (exige administrador por causa do Firewall).
- Atalho no menu Iniciar (e opcional na área de trabalho).
- Firewall, **somente rede privada**: TCP 8765 (painel) e UDP 5353 (mDNS / `notebook.local`).
  Se mudar `port` no `config.json`, ajuste a regra manualmente.
- Opção "Iniciar com o Windows": grava `HKCU\...\Run\PhoneRemote` (a mesma chave do menu da bandeja).
- Atualização: encerra a instância em execução; **não toca** em `%APPDATA%\PhoneRemote`.

## O que o desinstalador faz

Encerra o app; remove arquivos, atalhos, regras de Firewall e a inicialização automática.
Pergunta (padrão: Não) se deseja apagar `%APPDATA%\PhoneRemote` (config, token e logs).
Em desinstalação silenciosa (`/VERYSILENT`) esses dados são preservados.

## Pendente de validação externa

Nada disto pôde ser executado no ambiente de desenvolvimento (sem Windows): compilar com PyInstaller/
Inno Setup, instalar/desinstalar em uma máquina limpa, ícones, regras de Firewall e início automático.
Use a lista abaixo em uma VM Windows limpa:

1. Instalar `PhoneRemote-Setup.exe` marcando "Iniciar com o Windows".
2. Ícone aparece na bandeja; **Abrir ou visualizar QR Code** abre a página; parear o Android.
3. `netsh advfirewall firewall show rule name=all | findstr "Phone Remote"` lista as 2 regras (perfil Private).
4. Reiniciar o Windows: o app volta sozinho, sem console.
5. Desinstalar: bandeja some, regras e a chave `Run` desaparecem, atalhos removidos; o aviso sobre dados aparece.
6. Reinstalar por cima: token e apps preservados.
