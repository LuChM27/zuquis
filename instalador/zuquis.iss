; Asistente de instalación de Zuqui's (#50). Lo compila release.yml:
;   ISCC.exe /DVersion=1.0.0 /DPaquete=instalador\salida\Zuquis instalador\zuquis.iss
; El trabajo de verdad lo hacen los scripts de scripts\ (instalar, actualizar, desinstalar).
;
; Instalación silenciosa (solo para la prueba de CI):
;   ZuquisInstalador.exe /VERYSILENT /SUPPRESSMSGBOXES /ADMINNOMBRE=... /ADMINEMAIL=...
;       /ADMINCLAVEARCHIVO=<archivo con la clave, se borra al leerlo> [/IMPRESORA=...] [/TUNEL=si|no]
;   /TUNEL (por defecto si): celulares por internet con el túnel de Cloudflare (#70). Otro valor: no instala.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Compresion
  ; La prueba de actualización de publicar.ps1 compila sin comprimir: no se distribuye.
  #define Compresion "lzma2/max"
#endif
#ifndef Paquete
  #define Paquete "salida\Zuquis"
#endif

[Setup]
AppId={{91B7183F-4B4D-4EAB-80EC-FAAA33D925C8}
AppName=Zuqui's
AppVersion={#Version}
AppVerName=Zuqui's {#Version}
AppPublisher=Zuqui's Repostería
AppPublisherURL=https://github.com/LuChM27/zuquis
DefaultDirName={autopf}\Zuquis
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=Output
OutputBaseFilename=ZuquisInstalador-{#Version}
Compression={#Compresion}
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
UninstallDisplayName=Zuqui's
; El logo de Zuqui's: el .exe del instalador, Aplicaciones y los accesos directos.
SetupIconFile=zuquis.ico
UninstallDisplayIcon={app}\zuquis.ico
SetupLogging=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#Paquete}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "zuquis.ico"; DestDir: "{app}"; Flags: ignoreversion
; Los scripts nuevos, también a la carpeta temporal: la fase «Antes» corre antes de copiar.
Source: "{#Paquete}\scripts\*.ps1"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\Zuqui's"; Filename: "{app}\Zuquis.url"; IconFilename: "{app}\zuquis.ico"
Name: "{autodesktop}\Zuqui's"; Filename: "{app}\Zuquis.url"; IconFilename: "{app}\zuquis.ico"
Name: "{autoprograms}\Zuqui's - Conectar impresora"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\conectar-impresora.ps1"""; \
  IconFilename: "{app}\zuquis.ico"
Name: "{autoprograms}\Zuqui's - Celulares por internet"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\celulares-internet.ps1"""; \
  IconFilename: "{app}\zuquis.ico"

[Run]
Filename: "{app}\Zuquis.url"; Description: "Abrir Zuqui's"; Flags: shellexec postinstall skipifsilent nowait

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\desinstalar.ps1"" -Programas ""{app}"""; \
  RunOnceId: "QuitarServicios"; Flags: runhidden waituntilterminated

[UninstallDelete]
Type: files; Name: "{app}\servicios\*.xml"
Type: files; Name: "{app}\servicios\*.log"
; Python escribe __pycache__ al correr y el desinstalador solo quita lo que copió: sin esto,
; quedaba {app}\app y la carpeta del programa parecía instalada. Solo carpetas del paquete
; (nunca {app} entera: el usuario pudo elegir otra carpeta). Los datos están en ProgramData.
Type: filesandordirs; Name: "{app}\agente"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\gtk"
Type: filesandordirs; Name: "{app}\pgsql"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\scripts"
Type: filesandordirs; Name: "{app}\servicios"
Type: filesandordirs; Name: "{app}\tunel"
Type: filesandordirs; Name: "{app}\web"
Type: dirifempty; Name: "{app}"

[Code]
var
  EsActualizacion: Boolean;
  PaginaAdmin: TInputQueryWizardPage;
  PaginaImpresora: TInputOptionWizardPage;
  PaginaCelulares: TInputOptionWizardPage;
  Impresoras: TArrayOfString;

function Datos(): String;
begin
  Result := ExpandConstant('{commonappdata}\Zuquis');
end;

function Parametro(Nombre: String): String;
begin
  Result := ExpandConstant('{param:' + Nombre + '|}');
end;

function PowerShell(Script, Argumentos: String; var Codigo: Integer): Boolean;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '" ' + Argumentos,
    '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

function VersionInstalada(): String;
var
  Texto: AnsiString;
begin
  if LoadStringFromFile(ExpandConstant('{app}\app\app\VERSION'), Texto) then
    Result := Trim(String(Texto))
  else
    Result := 'anterior';
end;

procedure CargarImpresoras();
var
  Codigo, I, N: Integer;
  Lista: String;
  Lineas: TArrayOfString;
begin
  ExtractTemporaryFile('impresoras.ps1');
  Lista := ExpandConstant('{tmp}\impresoras.txt');
  if PowerShell(ExpandConstant('{tmp}\impresoras.ps1'), '-Salida "' + Lista + '"', Codigo) and (Codigo = 0) and
     LoadStringsFromFile(Lista, Lineas) then begin
    // Sin líneas vacías: el índice de la opción elegida es el de este arreglo.
    N := 0;
    for I := 0 to GetArrayLength(Lineas) - 1 do
      if Trim(Lineas[I]) <> '' then begin
        SetArrayLength(Impresoras, N + 1);
        Impresoras[N] := Trim(Lineas[I]);
        N := N + 1;
      end;
  end;
end;

procedure InitializeWizard();
var
  I: Integer;
begin
  EsActualizacion := FileExists(Datos() + '\zuquis.ini');

  PaginaAdmin := CreateInputQueryPage(wpSelectDir, 'Administrador',
    'La persona que administra el sistema',
    'Con este correo y esta clave se entra por primera vez. Después se crean los demás usuarios desde Configuración.');
  PaginaAdmin.Add('Nombre:', False);
  PaginaAdmin.Add('Correo:', False);
  PaginaAdmin.Add('Clave (mínimo 8 caracteres):', True);
  PaginaAdmin.Add('Repite la clave:', True);

  PaginaImpresora := CreateInputOptionPage(PaginaAdmin.ID, 'Impresora POS',
    'La impresora de tickets (por cable USB)',
    'Elige la impresora POS tal como aparece en Windows. Si todavía no está instalada, elige «Configurar después» y conéctala luego con el acceso directo «Zuqui''s - Conectar impresora».',
    True, True);
  if not EsActualizacion and not WizardSilent() then
    CargarImpresoras();
  for I := 0 to GetArrayLength(Impresoras) - 1 do
    PaginaImpresora.Add(Impresoras[I]);
  PaginaImpresora.Add('Configurar después');
  PaginaImpresora.SelectedValueIndex := 0;

  PaginaCelulares := CreateInputOptionPage(PaginaImpresora.ID, 'Celulares',
    'Abrir el sistema desde los celulares',
    'Se puede cambiar después con el acceso directo «Zuqui''s - Celulares por internet».',
    False, False);
  PaginaCelulares.Add('Celulares por internet (HTTPS): permite compartir el PDF y usar la app en el celular. ' +
    'La pantalla de ingreso queda accesible desde internet, protegida con usuario y contraseña.');
  PaginaCelulares.Values[0] := True;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := EsActualizacion and ((PageID = PaginaAdmin.ID) or (PageID = PaginaImpresora.ID) or
    (PageID = PaginaCelulares.ID));
end;

function Avisar(Texto: String): Boolean;
begin
  // SuppressibleMsgBox: con /SUPPRESSMSGBOXES no espera a nadie (queda en el log y aborta).
  Log(Texto);
  SuppressibleMsgBox(Texto, mbError, MB_OK, IDOK);
  Result := False;
end;

function DatosAdminValidos(Nombre, Correo, Clave, Repetida: String): Boolean;
begin
  Result := True;
  if (Trim(Nombre) = '') or (Pos('"', Nombre) > 0) then
    Result := Avisar('Escribe el nombre del administrador (sin comillas dobles).')
  else if (Pos('@', Correo) < 2) or (Pos('"', Correo) > 0) or (Pos(' ', Trim(Correo)) > 0) then
    Result := Avisar('Escribe un correo válido, por ejemplo dueno@zuquis.co.')
  else if Length(Clave) < 8 then
    Result := Avisar('La clave debe tener al menos 8 caracteres.')
  else if Clave <> Repetida then
    Result := Avisar('Las dos claves no coinciden.');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID <> PaginaAdmin.ID then
    exit;
  if WizardSilent() then begin
    // En silencio la página llega vacía: se validan los parámetros. La clave viene en un
    // archivo; su largo lo revisa crear-admin al leerla.
    Result := DatosAdminValidos(Parametro('ADMINNOMBRE'), Parametro('ADMINEMAIL'), '12345678', '12345678');
    if Result and not FileExists(Parametro('ADMINCLAVEARCHIVO')) then
      Result := Avisar('Falta /ADMINCLAVEARCHIVO con un archivo que exista.');
  end else
    Result := DatosAdminValidos(PaginaAdmin.Values[0], PaginaAdmin.Values[1], PaginaAdmin.Values[2], PaginaAdmin.Values[3]);
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if EsActualizacion then
    Result := 'Actualización: versión ' + VersionInstalada() + ' → {#Version}' + NewLine + NewLine +
      'Antes de cambiar nada se hace un respaldo de la base de datos. Durante unos minutos el sistema no estará disponible.'
  else
    Result := MemoDirInfo + NewLine + NewLine + 'Administrador: ' + PaginaAdmin.Values[1];
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
begin
  Result := '';
  if not EsActualizacion then exit;
  ExtractTemporaryFile('actualizar.ps1');
  ExtractTemporaryFile('servicios.ps1');
  ExtractTemporaryFile('comun.ps1');
  if not PowerShell(ExpandConstant('{tmp}\actualizar.ps1'),
      '-Fase Antes -Programas "' + ExpandConstant('{app}') + '" -VersionNueva "{#Version}"', Codigo) or (Codigo <> 0) then begin
    if Codigo = 10 then
      Result := 'No se pudo hacer el respaldo de la base de datos, así que no se cambió nada y el sistema sigue funcionando con la versión anterior. Detalles en ' + Datos() + '\logs\actualizacion.log.'
    else
      Result := 'No se pudo preparar la actualización (código ' + IntToStr(Codigo) + '). Detalles en ' + Datos() + '\logs\actualizacion.log.';
  end;
end;

function Impresora(): String;
begin
  if WizardSilent() then
    Result := Parametro('IMPRESORA')
  else if PaginaImpresora.SelectedValueIndex < GetArrayLength(Impresoras) then
    Result := Impresoras[PaginaImpresora.SelectedValueIndex]
  else
    Result := '';
end;

function InitializeSetup(): Boolean;
var
  Valor: String;
begin
  { /TUNEL mal escrito (/TUNEL=sí, /TUNEL=false) no debe abrir a internet por error: se rechaza. }
  Valor := Lowercase(Parametro('TUNEL'));
  Result := (Valor = '') or (Valor = 'si') or (Valor = 'no');
  if not Result then
    SuppressibleMsgBox('/TUNEL debe ser "si" o "no" (se recibió "' + Parametro('TUNEL') + '").', mbError, MB_OK, IDOK);
end;

function Tunel(): String;
begin
  if WizardSilent() then begin
    Result := Lowercase(Parametro('TUNEL'));
    if Result = '' then Result := 'si';
  end else if PaginaCelulares.Values[0] then
    Result := 'si'
  else
    Result := 'no';
end;

procedure Instalar();
var
  Codigo: Integer;
  Nombre, Correo, ClaveArchivo: String;
  Clave: TArrayOfString;
begin
  if WizardSilent() then begin
    Nombre := Parametro('ADMINNOMBRE');
    Correo := Parametro('ADMINEMAIL');
    ClaveArchivo := Parametro('ADMINCLAVEARCHIVO');
  end else begin
    Nombre := Trim(PaginaAdmin.Values[0]);
    Correo := Trim(PaginaAdmin.Values[1]);
    ClaveArchivo := ExpandConstant('{tmp}\clave.txt');
    SetArrayLength(Clave, 1);
    Clave[0] := PaginaAdmin.Values[2];
    SaveStringsToUTF8File(ClaveArchivo, Clave, False);
  end;
  WizardForm.StatusLabel.Caption := 'Preparando la base de datos y los servicios...';
  if not PowerShell(ExpandConstant('{app}\scripts\instalar.ps1'),
      '-Programas "' + ExpandConstant('{app}') + '" -AdminNombre "' + Nombre + '" -AdminEmail "' + Correo +
      '" -ClaveArchivo "' + ClaveArchivo + '" -Impresora "' + Impresora() + '" -Tunel ' + Tunel(), Codigo) or (Codigo <> 0) then
    SuppressibleMsgBox('La instalación no terminó bien (código ' + IntToStr(Codigo) + '). Revisa ' +
      Datos() + '\logs\instalacion.log y la guía docs/instalacion.md.', mbCriticalError, MB_OK, IDOK);
end;

procedure Actualizar();
var
  Codigo: Integer;
begin
  WizardForm.StatusLabel.Caption := 'Actualizando la base de datos y arrancando el sistema...';
  if not PowerShell(ExpandConstant('{app}\scripts\actualizar.ps1'),
      '-Fase Despues -Programas "' + ExpandConstant('{app}') + '" -VersionNueva "{#Version}"', Codigo) or (Codigo <> 0) then begin
    if Codigo = 20 then
      SuppressibleMsgBox('El sistema no arrancó después de actualizar. Los datos y el respaldo están en ' + Datos() +
        '. Revisa ' + Datos() + '\logs\ZuquisAPI.err.log y la sección «Si una actualización falla» de docs/instalacion.md.',
        mbCriticalError, MB_OK, IDOK)
    else
      SuppressibleMsgBox('La actualización no terminó bien (código ' + IntToStr(Codigo) + '). Revisa ' +
        Datos() + '\logs\actualizacion.log.', mbCriticalError, MB_OK, IDOK);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Aviso: AnsiString;
begin
  if CurStep <> ssPostInstall then exit;
  if EsActualizacion then Actualizar() else Instalar();
  if LoadStringFromFile(Datos() + '\aviso-red.txt', Aviso) then
    SuppressibleMsgBox(UTF8Decode(Aviso), mbInformation, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    SuppressibleMsgBox('Zuqui''s se desinstaló. Los datos, los respaldos y la configuración siguen en ' + Datos() +
      ': si vuelves a instalar, el sistema los usa.', mbInformation, MB_OK, IDOK);
end;
