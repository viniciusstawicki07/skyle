; Instalador do Skyle desktop para Windows (Inno Setup 6).
;
; Por usuário e sem administrador: instala em %LOCALAPPDATA%\Programs\Skyle. Os dados ficam
; em outra pasta (%LOCALAPPDATA%\Skyle, a do platformdirs) e nunca são apagados ao instalar
; ou atualizar. Na desinstalação, o padrão é manter os dados; só um "Não" explícito apaga.
;
; Gerado por `python scripts/empacotar_desktop.py --instalador`, que passa:
;   /DVersao=1.3.0  /DOrigem=<dist\desktop\Skyle>  /DIcone=<skyle.ico>  /DSaida=<pasta>
;
; Atualização silenciosa (o botão "Atualizar" do Skyle):
;   Skyle-<versao>-windows-x64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /REABRIR
; O instalador espera o Skyle aberto fechar (mutex SkyleDesktopAplicativo) e, com /REABRIR,
; abre o Skyle de novo no fim.

#ifndef Versao
  #define Versao "0.0.0"
#endif
; VersionInfoVersion só aceita números (1.3.0); a pré-release (1.3.0-teste.1) fica no nome.
#ifndef VersaoInfo
  #define VersaoInfo Versao
#endif
#ifndef Origem
  #define Origem "..\..\dist\desktop\Skyle"
#endif
#ifndef Saida
  #define Saida "..\..\dist\instaladores"
#endif

[Setup]
AppId={{6A0F4C1E-5B1D-4C2A-9E1F-5B7C2D9A4E31}
AppName=Skyle
AppVersion={#Versao}
AppVerName=Skyle {#Versao}
AppPublisher=Skyle
VersionInfoVersion={#VersaoInfo}
DefaultDirName={localappdata}\Programs\Skyle
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=Skyle
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Saida}
OutputBaseFilename=Skyle-{#Versao}-windows-x64-setup
UninstallDisplayIcon={app}\Skyle.exe
UninstallDisplayName=Skyle
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=no
#ifdef Icone
SetupIconFile={#Icone}
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[CustomMessages]
en.AbrirSkyle=Open Skyle
ptbr.AbrirSkyle=Abrir o Skyle
en.AtalhoAreaDeTrabalho=Create a desktop shortcut
ptbr.AtalhoAreaDeTrabalho=Criar um atalho na área de trabalho
en.FecheOSkyle=Skyle is open. Quit it from the tray icon (Quit) and click OK to continue.
ptbr.FecheOSkyle=O Skyle está aberto. Feche-o pelo ícone da bandeja (Sair) e clique em OK para continuar.
en.ManterDados=Keep your Skyle data (cards, backups and settings)?%n%n%1%n%nYes (recommended): the folder stays and a new install picks it up.%nNo: the folder is deleted permanently.
ptbr.ManterDados=Manter os dados do Skyle (cards, backups e configurações)?%n%n%1%n%nSim (recomendado): a pasta continua e uma nova instalação a usa.%nNão: a pasta é apagada de vez.

[Tasks]
Name: "atalho"; Description: "{cm:AtalhoAreaDeTrabalho}"; Flags: unchecked

[InstallDelete]
; Só a pasta do programa: troca os arquivos da versão anterior. Nunca a pasta de dados.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Origem}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Skyle"; Filename: "{app}\Skyle.exe"
Name: "{autodesktop}\Skyle"; Filename: "{app}\Skyle.exe"; Tasks: atalho

[Registry]
; Remove o "Iniciar com o sistema" na desinstalação (o Skyle grava esse valor ao ligar).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Skyle"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\Skyle.exe"; Description: "{cm:AbrirSkyle}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Skyle.exe"; Flags: nowait; Check: Reabrir

[Code]
const
  MUTEX = 'SkyleDesktopAplicativo';

function TemParametro(Nome: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Nome) = 0 then
      Result := True;
end;

function Reabrir: Boolean;
begin
  Result := TemParametro('/REABRIR');
end;

{ Espera o Skyle aberto sair (ele fecha sozinho depois de chamar o instalador). }
function EsperarSkyleFechar(Segundos: Integer): Boolean;
var
  I: Integer;
begin
  for I := 1 to Segundos * 4 do
  begin
    if not CheckForMutexes(MUTEX) then
    begin
      Result := True;
      Exit;
    end;
    Sleep(250);
  end;
  Result := not CheckForMutexes(MUTEX);
end;

function PedirParaFechar(Silencioso: Boolean): Boolean;
begin
  Result := EsperarSkyleFechar(60);
  while (not Result) and (not Silencioso) do
  begin
    if MsgBox(CustomMessage('FecheOSkyle'), mbInformation, MB_OKCANCEL) = IDCANCEL then
      Exit;
    Result := EsperarSkyleFechar(10);
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := PedirParaFechar(WizardSilent);
end;

function InitializeUninstall: Boolean;
begin
  Result := PedirParaFechar(UninstallSilent);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dados: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  Dados := ExpandConstant('{localappdata}\Skyle');
  if not DirExists(Dados) then
    Exit;
  { Desinstalação silenciosa sempre mantém. Na interativa, "Sim" (manter) é o padrão. }
  if UninstallSilent then
    Exit;
  if MsgBox(FmtMessage(CustomMessage('ManterDados'), [Dados]), mbConfirmation, MB_YESNO or MB_DEFBUTTON1) = IDNO then
    DelTree(Dados, True, True, True);
end;
