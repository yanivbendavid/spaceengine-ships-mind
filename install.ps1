# Ship's Mind - installer and updater. Extract the zip anywhere, then double-click Install.bat.
#
#   1. checks this PC (NVIDIA card, free space, SpaceEngine)
#   2. copies the program to the folder you choose (an update keeps your settings and your log)
#   3. private Python 3.12 in that folder        - python.org
#   4. packages in requirements.txt              - pypi.org, pytorch.org
#   5. voice and speech recognition models       - huggingface.co
#   6. Ollama and the small AI model             - ollama.com (asks before installing Ollama)
#   7. a desktop shortcut, and the SimHub plugin if you want it
param(
    [string]$InstallDir = "",     # where to install; asked if left out
    [switch]$Yes,                 # don't ask anything: usual folder, install Ollama if missing, no SimHub plugin
    [switch]$FilesOnly,           # copy or update the program only, download nothing
    [switch]$NoShortcut
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"       # much faster downloads in Windows PowerShell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$From = (Split-Path -Parent $MyInvocation.MyCommand.Path).TrimEnd("\")
$PyVersion = "3.12.10"
$AiModel = "qwen3:4b-instruct"

function Step([string]$n, [string]$msg) { Write-Host ""; Write-Host "[$n/7] $msg" -ForegroundColor Cyan }
function Ok([string]$msg) { Write-Host "      $msg" -ForegroundColor Green }
function Warn([string]$msg) { Write-Host "      $msg" -ForegroundColor Yellow }
function Fail([string]$msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Ask([string]$q) { if ($Yes) { return $false }; return (Read-Host "      $q (y/n)") -match '^\s*y' }
function Get-File([string]$url, [string]$dest) {
    for ($try = 1; $try -le 3; $try++) {
        try { Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing; return }
        catch { if ($try -eq 3) { Fail ("download failed: $url`n       " + $_.Exception.Message) } ; Start-Sleep 3 }
    }
}
# Programs that write to the error output must not stop the script: only their exit code counts.
function Run([scriptblock]$what) { $old = $ErrorActionPreference; $script:ErrorActionPreference = "Continue"; try { & $what } finally { $script:ErrorActionPreference = $old } }

Write-Host "Ship's Mind - installer" -ForegroundColor White
foreach ($f in "app\shipsmind.py", "config.ini", "requirements.txt", "ShipsMind.bat", "voices\iris.wav", "plugin\ShipsMindHaptics.dll") {
    if (-not (Test-Path -LiteralPath (Join-Path $From $f))) { Fail "$f is missing. Extract the whole zip first, then run Install.bat from the extracted folder." }
}

# ---------------------------------------------------------------- 1. checks
Step 1 "Checking this PC"
$gpu = $null
try { $gpu = Run { (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null) | Select-Object -First 1 } } catch { }
if ($gpu) { Ok "NVIDIA graphics card: $gpu" }
else { Warn "No NVIDIA graphics card found. The voice and the speech recognition need one; only typing (ShipsMind.bat --text) and the shakers will work." }
$steam = @()
foreach ($k in "HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam") {
    $v = Get-ItemProperty $k -ErrorAction SilentlyContinue
    if ($v.SteamPath) { $steam += $v.SteamPath }
    if ($v.InstallPath) { $steam += $v.InstallPath }
}
$libs = @($steam)
foreach ($s in $steam) {
    $vdf = Join-Path $s "steamapps\libraryfolders.vdf"
    if (Test-Path -LiteralPath $vdf) { foreach ($m in [regex]::Matches([IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"')) { $libs += $m.Groups[1].Value.Replace("\\", "\") } }
}
$se = $libs | ForEach-Object { $_.Replace("/", "\") + "\steamapps\common\SpaceEngine\system\SpaceEngine.exe" } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($se) { Ok "SpaceEngine: $se" } else { Warn "SpaceEngine was not found in Steam. Ship's Mind needs the Steam version (0.991)." }

if (-not $InstallDir) {
    $InstallDir = Join-Path $env:LOCALAPPDATA "ShipsMind"
    if (-not $Yes) {
        Write-Host "      It needs about 12 GB. Folder to install to, or Enter for $InstallDir"
        $a = (Read-Host "      Folder").Trim().Trim('"')
        if ($a) { $InstallDir = $a }
    }
}
if (-not [IO.Path]::IsPathRooted($InstallDir)) { Fail "please give a full path, for example D:\ShipsMind" }
$To = [IO.Path]::GetFullPath($InstallDir).TrimEnd("\")
if ($To.Length -lt 4) { Fail "please choose a folder, not a whole drive." }
if (($To -ne $From) -and (Test-Path -LiteralPath $To) -and -not (Test-Path -LiteralPath (Join-Path $To "app\shipsmind.py")) -and (Get-ChildItem -LiteralPath $To -Force | Select-Object -First 1)) {
    Fail "$To already has other files in it. Choose an empty or new folder."
}
$Py = Join-Path $To "python\python.exe"
if (Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.ExecutablePath -eq $Py }) { Fail "Ship's Mind is running. Close its window, then run this again." }
$drive = New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($To))
$free = [Math]::Round($drive.AvailableFreeSpace / 1GB, 1)
$need = if ($FilesOnly) { 0.1 } elseif (Test-Path -LiteralPath (Join-Path $To "models\hf")) { 1 } else { 12 }
if ($free -lt $need) { Fail "only $free GB free on $($drive.Name), about $need GB is needed." }
Ok "$free GB free on $($drive.Name)"

# ---------------------------------------------------------------- 2. the program
Step 2 "Copying Ship's Mind"
if ($From -eq $To) { Ok "already in place" }
else {
    $update = Test-Path -LiteralPath (Join-Path $To "app\shipsmind.py")
    foreach ($src in Get-ChildItem -LiteralPath $From -Recurse -File) {
        $rel = $src.FullName.Substring($From.Length + 1)
        $dest = Join-Path $To $rel
        if (($rel -eq "config.ini" -or $rel -eq "app\knowledge.txt") -and (Test-Path -LiteralPath $dest)) {
            if ((Get-FileHash -LiteralPath $dest).Hash -ne (Get-FileHash -LiteralPath $src.FullName).Hash) { Copy-Item -LiteralPath $src.FullName "$dest.new" -Force }
            continue                                                                 # yours stays; the new one is beside it
        }
        New-Item -ItemType Directory -Force (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $src.FullName $dest -Force
    }
    if ($update) { Ok "updated in $To (your settings and log were kept)" } else { Ok "installed in $To" }
}
if ($FilesOnly) { Write-Host ""; Write-Host "Done (program files only)." -ForegroundColor Green; exit 0 }

# ---------------------------------------------------------------- 3. Python
Step 3 "Python $PyVersion (private copy)"
Run { & $Py -I -m pip --version *> $null }
if ((Test-Path -LiteralPath $Py) -and $LASTEXITCODE -eq 0) { Ok "already installed" }
else {
    $dir = Split-Path -Parent $Py
    New-Item -ItemType Directory -Force $dir | Out-Null
    $zip = Join-Path $env:TEMP "shipsmind-python.zip"
    Get-File "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-amd64.zip" $zip
    Expand-Archive -LiteralPath $zip -DestinationPath $dir -Force
    Remove-Item -LiteralPath $zip
    $pth = (Get-ChildItem -LiteralPath $dir -Filter "python*._pth" | Select-Object -First 1).FullName
    (Get-Content -LiteralPath $pth) -replace '^#\s*import site', 'import site' | Set-Content -LiteralPath $pth -Encoding ascii
    $gp = Join-Path $env:TEMP "shipsmind-get-pip.py"
    Get-File "https://bootstrap.pypa.io/get-pip.py" $gp
    Run { & $Py -I $gp --no-warn-script-location -q }
    if ($LASTEXITCODE -ne 0) { Fail "could not set up pip." }
    Remove-Item -LiteralPath $gp
    Ok "installed"
}

# ---------------------------------------------------------------- 4. packages
Step 4 "Packages (PyTorch, Qwen3-TTS, Whisper): about 3 GB the first time, this takes a while"
Run { & $Py -I -m pip install -r (Join-Path $To "requirements.txt") --no-warn-script-location --disable-pip-version-check -q }
if ($LASTEXITCODE -ne 0) { Fail "package install failed (see above). Check your internet connection and run this again." }
Run { & $Py -I -c "import torch, faster_qwen3_tts, faster_whisper, sounddevice; print('      PyTorch', torch.__version__, '- graphics card ready' if torch.cuda.is_available() else '- NO graphics card (CUDA)')" }
if ($LASTEXITCODE -ne 0) { Fail "the packages did not load." }
Ok "installed"

# ---------------------------------------------------------------- 5. models
Step 5 "Voice and speech recognition models: about 4 GB the first time"
$env:HF_HOME = Join-Path $To "models\hf"
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
$whisper = Join-Path $To "models\faster-whisper-large-v3-turbo"
Run { & $Py -I -c "from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen3-TTS-12Hz-0.6B-Base')" }
if ($LASTEXITCODE -ne 0) { Fail "the voice model could not be downloaded. Run this again to go on where it stopped." }
Ok "voice"
Run { & $Py -I -c "import sys; from faster_whisper.utils import download_model; download_model('large-v3-turbo', output_dir=sys.argv[1])" $whisper }
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $whisper "model.bin"))) { Fail "the speech recognition model could not be downloaded. Run this again." }
Ok "speech recognition"

# ---------------------------------------------------------------- 6. the AI
Step 6 "The ship's mind: Ollama with $AiModel, about 2.5 GB the first time"
$ol = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
$ollama = Join-Path $ol "ollama.exe"
if (-not (Test-Path -LiteralPath $ollama)) {
    if (-not ($Yes -or (Ask "Ollama (free, runs AI on your own PC) is not installed. Download it from ollama.com and install it?"))) {
        Fail "Ship's Mind needs Ollama. Install it from https://ollama.com, then run this again."
    }
    $setup = Join-Path $env:TEMP "OllamaSetup.exe"
    Get-File "https://ollama.com/download/OllamaSetup.exe" $setup
    $sig = Get-AuthenticodeSignature -LiteralPath $setup
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "O=Ollama Inc") { Remove-Item -LiteralPath $setup; Fail "the Ollama download is not signed by Ollama Inc., so it was not run." }
    Start-Process $setup -ArgumentList "/VERYSILENT", "/NORESTART" -Wait
    Remove-Item -LiteralPath $setup
    if (-not (Test-Path -LiteralPath $ollama)) { Fail "Ollama did not install. Install it from https://ollama.com, then run this again." }
}
if (-not (Test-Path -LiteralPath (Join-Path $ol "lib\ollama\llama-server.exe"))) { Fail "this Ollama is too old. Update it from https://ollama.com, then run this again." }
$root = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $env:USERPROFILE ".ollama\models" }
$name, $tag = $AiModel -split ":"
if (Test-Path -LiteralPath (Join-Path $root "manifests\registry.ollama.ai\library\$name\$tag")) { Ok "already there" }
else {
    $mine = $null
    Run { & $ollama list *> $null }
    if ($LASTEXITCODE -ne 0) { $mine = Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden -PassThru; Start-Sleep 5 }
    Run { & $ollama pull $AiModel }
    $code = $LASTEXITCODE
    if ($mine -and -not $mine.HasExited) { Stop-Process -Id $mine.Id -Force }
    if ($code -ne 0) { Fail "the AI model could not be downloaded. Run this again." }
    Ok "downloaded"
}

# ---------------------------------------------------------------- 7. shortcut and shakers
Step 7 "Finishing"
if (-not $NoShortcut) {
    $l = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Ship's Mind.lnk"))
    $l.TargetPath = Join-Path $To "ShipsMind.bat"; $l.WorkingDirectory = $To; $l.Save()
    Ok "shortcut on the desktop"
}
if (Ask "Do you use bass shakers with SimHub? Install the plugin now (Windows asks for permission)?") {
    Start-Process (Join-Path $To "InstallShakerPlugin.bat") -Wait
}
Write-Host ""
Write-Host "Done! Start SpaceEngine and Ship's Mind, in any order." -ForegroundColor Green
Write-Host "To remove it later, delete $To and the shortcut (Ollama has its own uninstaller)."
