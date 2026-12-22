# Build an embedded-cabinet, per-user MSI with the Windows Installer COM API.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$exe=Get-Item 'dist\FolderNotes.exe'
[string]$msi=Join-Path $PSScriptRoot 'dist\FolderNotes-1.1.0-x64.msi'
[string]$cab=Join-Path $PSScriptRoot 'build\payload.cab'
& makecab.exe /D CompressionType=LZX /D CompressionMemory=21 $exe.FullName $cab | Out-Null
if($LASTEXITCODE){throw 'makecab failed'}
$installer=New-Object -ComObject WindowsInstaller.Installer
function Invoke-MsiMethod($object,$name,[object[]]$values=@()){
    $object.GetType().InvokeMember($name,'InvokeMethod',$null,$object,$values)
}
$db=Invoke-MsiMethod $installer OpenDatabase @($msi,3)
function Invoke-MsiSql([string]$sql,$record=$null){
    $view=Invoke-MsiMethod $db OpenView @($sql)
    if($null -eq $record){Invoke-MsiMethod $view Execute}
    else {Invoke-MsiMethod $view Execute @($record)}
    Invoke-MsiMethod $view Close
}
function New-MsiTable($name,$spec){
    $fields=@()
    foreach($part in $spec.Split(',')){
        $k,$type=$part.Split(' ',2)
        $fields+=('`'+$k+'` '+$type)
    }
    Invoke-MsiSql ('CREATE TABLE `'+$name+'` ('+($fields -join ',')+' PRIMARY KEY `'+$spec.Split(' ')[0]+'`)')
}
function Add-MsiRow($table,[string]$columns,[string]$values){
    $names=($columns.Split(',') | ForEach-Object {'`'+$_+'`'}) -join ','
    Invoke-MsiSql ('INSERT INTO `'+$table+'` ('+$names+') VALUES ('+$values+')')
}
$summary=$db.GetType().InvokeMember('SummaryInformation','GetProperty',$null,$db,@(20))
foreach($pair in @(@(2,'Installation Database'),@(3,'Folder Notes Native'),@(4,'Folder Notes'),@(7,'x64;1033'),@(9,[guid]::NewGuid().ToString('B').ToUpper()),@(14,500),@(15,10),@(18,'Folder Notes build'))){
    $summary.GetType().InvokeMember('Property','SetProperty',$null,$summary,$pair)
}
Invoke-MsiMethod $summary Persist
New-MsiTable Property 'Property CHAR(72) NOT NULL,Value CHAR(0) NOT NULL'
$properties=@{
    ProductName='Folder Notes Native';ProductVersion='1.1.0';ProductLanguage='1033'
    Manufacturer='Folder Notes';ProductCode='{02E2DB32-1307-47C9-84F4-B9FC122B78C6}'
    UpgradeCode='{47B02A96-1220-43CC-991A-C45831F668D4}';INSTALLLEVEL='1';ARPNOMODIFY='1'
}
foreach($key in $properties.Keys){Add-MsiRow Property 'Property,Value' "'$key','$($properties[$key])'"}
New-MsiTable Directory 'Directory CHAR(72) NOT NULL,Directory_Parent CHAR(72),DefaultDir CHAR(255) NOT NULL LOCALIZABLE'
Add-MsiRow Directory 'Directory,DefaultDir' "'TARGETDIR','SourceDir'"
Add-MsiRow Directory 'Directory,Directory_Parent,DefaultDir' "'LocalAppDataFolder','TARGETDIR','.'"
Add-MsiRow Directory 'Directory,Directory_Parent,DefaultDir' "'ProgramMenuFolder','TARGETDIR','.'"
Add-MsiRow Directory 'Directory,Directory_Parent,DefaultDir' "'Programs','LocalAppDataFolder','Programs'"
Add-MsiRow Directory 'Directory,Directory_Parent,DefaultDir' "'INSTALLDIR','Programs','FNotes|FolderNotesNative'"
New-MsiTable Component 'Component CHAR(72) NOT NULL,ComponentId CHAR(38),Directory_ CHAR(72) NOT NULL,Attributes SHORT NOT NULL,Condition CHAR(255),KeyPath CHAR(72)'
Add-MsiRow Component 'Component,ComponentId,Directory_,Attributes,KeyPath' "'Main','{2974BF61-2F9D-483D-BB3B-695FC123EE26}','INSTALLDIR',260,'Installed'"
New-MsiTable Registry 'Registry CHAR(72) NOT NULL,Root SHORT NOT NULL,Key CHAR(255) NOT NULL LOCALIZABLE,Name CHAR(255) LOCALIZABLE,Value CHAR(0) LOCALIZABLE,Component_ CHAR(72) NOT NULL'
Add-MsiRow Registry 'Registry,Root,Key,Name,Value,Component_' "'Installed',1,'Software\FolderNotesNative','InstallPath','[INSTALLDIR]','Main'"
Add-MsiRow Registry 'Registry,Root,Key,Name,Component_' "'Menu',1,'Software\Classes\Directory\shell\FolderNotesNative','-','Main'"
Add-MsiRow Registry 'Registry,Root,Key,Name,Component_' "'Background',1,'Software\Classes\Directory\Background\shell\FolderNotesNative','-','Main'"
New-MsiTable Feature 'Feature CHAR(38) NOT NULL,Feature_Parent CHAR(38),Title CHAR(64) LOCALIZABLE,Description CHAR(255) LOCALIZABLE,Display SHORT,Level SHORT NOT NULL,Directory_ CHAR(72),Attributes SHORT NOT NULL'
Add-MsiRow Feature 'Feature,Title,Display,Level,Attributes' "'Application','Folder Notes',1,1,0"
Invoke-MsiSql 'CREATE TABLE `FeatureComponents` (`Feature_` CHAR(38) NOT NULL,`Component_` CHAR(72) NOT NULL PRIMARY KEY `Feature_`,`Component_`)'
Add-MsiRow FeatureComponents 'Feature_,Component_' "'Application','Main'"
New-MsiTable File 'File CHAR(72) NOT NULL,Component_ CHAR(72) NOT NULL,FileName CHAR(255) NOT NULL LOCALIZABLE,FileSize LONG NOT NULL,Version CHAR(72),Language CHAR(20),Attributes SHORT,Sequence SHORT NOT NULL'
Add-MsiRow File 'File,Component_,FileName,FileSize,Version,Attributes,Sequence' "'FolderNotes.exe','Main','FNotes.exe|FolderNotes.exe',$($exe.Length),'1.1.0.0',16384,1"
New-MsiTable Media 'DiskId SHORT NOT NULL,LastSequence SHORT NOT NULL,DiskPrompt CHAR(64) LOCALIZABLE,Cabinet CHAR(255),VolumeLabel CHAR(32),Source CHAR(72)'
Add-MsiRow Media 'DiskId,LastSequence,Cabinet' "1,1,'#payload.cab'"
$rec=Invoke-MsiMethod $installer CreateRecord @(1)
Invoke-MsiMethod $rec SetStream @(1,$cab)
Invoke-MsiSql 'INSERT INTO `_Streams` (`Name`,`Data`) VALUES (''payload.cab'',?)' $rec
New-MsiTable Shortcut 'Shortcut CHAR(72) NOT NULL,Directory_ CHAR(72) NOT NULL,Name CHAR(128) NOT NULL LOCALIZABLE,Component_ CHAR(72) NOT NULL,Target CHAR(72) NOT NULL,Arguments CHAR(255),Description CHAR(255) LOCALIZABLE,Hotkey SHORT,Icon_ CHAR(72),IconIndex SHORT,ShowCmd SHORT,WkDir CHAR(72)'
Add-MsiRow Shortcut 'Shortcut,Directory_,Name,Component_,Target,WkDir' "'StartMenu','ProgramMenuFolder','FNotes|Folder Notes Native','Main','[#FolderNotes.exe]','INSTALLDIR'"
$common='CostInitialize:800 FileCost:900 CostFinalize:1000'
$sequences=@{
 InstallUISequence="$common ExecuteAction:1300"
 InstallExecuteSequence="$common InstallValidate:1400 InstallInitialize:1500 ProcessComponents:1600 UnpublishFeatures:1800 RemoveRegistryValues:2600 RemoveShortcuts:3200 RemoveFiles:3500 RemoveFolders:3600 CreateFolders:3700 InstallFiles:4000 CreateShortcuts:4500 WriteRegistryValues:5000 RegisterUser:6000 RegisterProduct:6100 PublishFeatures:6300 PublishProduct:6400 InstallFinalize:6600"
 AdminUISequence="$common ExecuteAction:1300"
 AdminExecuteSequence="$common InstallValidate:1400 InstallInitialize:1500 InstallAdminPackage:3900 InstallFiles:4000 InstallFinalize:6600"
}
foreach($name in $sequences.Keys){
    New-MsiTable $name 'Action CHAR(72) NOT NULL,Condition CHAR(255),Sequence SHORT'
    foreach($entry in $sequences[$name].Split(' ')){
        $action,$order=$entry.Split(':')
        Add-MsiRow $name 'Action,Sequence' "'$action',$order"
    }
}
Invoke-MsiMethod $db Commit
[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($summary)
[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($db)
Get-Item $msi | Select-Object Name,Length
