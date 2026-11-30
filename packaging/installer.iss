; Instalador do Phone Remote (Inno Setup 6). Compilar com: iscc /DAppVersion=1.0.0 packaging\installer.iss
#define AppName "Phone Remote"
#define AppExe "PhoneRemote.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{B6B2B8C4-5D1E-4C77-9A53-3F7E0C7D1A42}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=PhoneRemote-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExe}
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "autostart"; Description: "Iniciar o Phone Remote junto com o Windows"
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; Flags: unchecked

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Mesma entrada que o menu da bandeja liga/desliga (HKCU\...\Run, valor "PhoneRemote").
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "PhoneRemote"; \
  ValueData: """{app}\{#AppExe}"" --background"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
; Regras de Firewall restritas à rede PRIVADA: painel (TCP 8765) e nome fixo mDNS (UDP 5353).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Phone Remote (TCP 8765)"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Phone Remote (mDNS UDP 5353)"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Phone Remote (TCP 8765)"" dir=in action=allow protocol=TCP localport=8765 profile=private program=""{app}\{#AppExe}"""; Flags: runhidden; StatusMsg: "Configurando o Firewall (rede privada)..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Phone Remote (mDNS UDP 5353)"" dir=in action=allow protocol=UDP localport=5353 profile=private program=""{app}\{#AppExe}"""; Flags: runhidden
Filename: "{app}\{#AppExe}"; Description: "Iniciar o Phone Remote agora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "KillApp"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Phone Remote (TCP 8765)"""; Flags: runhidden; RunOnceId: "FwTcp"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Phone Remote (mDNS UDP 5353)"""; Flags: runhidden; RunOnceId: "FwUdp"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { Atualização: encerra a instância em execução (o app fica na bandeja, sem janela para fechar). }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#AppExe} /F', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
    { Garante a remoção da inicialização automática mesmo se foi ligada pelo menu da bandeja. }
    RegDeleteValue(HKEY_CURRENT_USER, '{#RunKey}', 'PhoneRemote');

  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\PhoneRemote');
    { Configurações, token e logs são do usuário: nunca apagados em silêncio. }
    if DirExists(DataDir) and (not UninstallSilent) then
      if MsgBox('Remover também as configurações, o token de pareamento e os logs?' + #13#10#13#10 + DataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
