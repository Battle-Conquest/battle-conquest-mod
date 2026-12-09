# Embedding this script in the public package keeps downloaded data out of
# the command. Only the game PID, numeric versions and a job ID are appended.
Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Assert-LocalPath($Path) {
    if ((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'A game or update path is redirected.'
    }
}

function Get-GameFolder($Root) {
    $file = Join-Path $Root 'version.xml'
    Assert-LocalPath $file
    $match = [regex]::Match([IO.File]::ReadAllText($file), 'v\.([0-9]+(?:\.[0-9]+){3})(?![0-9.])')
    if (!$match.Success) { throw 'Cannot identify the WoT version.' }
    return $match.Groups[1].Value
}

function Get-GameProcess($GameProcessId, $Root) {
    $game = Get-Process -Id $GameProcessId
    $parent = Split-Path -Parent $game.Path
    if ($game.ProcessName -ne 'WorldOfTanks' -or
        $parent -notin @($Root, (Join-Path $Root 'win64'), (Join-Path $Root 'win32'))) {
        throw 'Cannot identify the launching WoT process.'
    }
    return $game
}

function Wait-GameExit($Game, $Root) {
    # Keep the original process handle so PID reuse cannot authorize a replace.
    if (!$Game.WaitForExit(86400000)) { throw 'Timed out waiting for WoT to close.' }
    Assert-GameClosed $Root
}

function Assert-GameClosed($Root) {
    $parents = @($Root, (Join-Path $Root 'win64'), (Join-Path $Root 'win32'))
    foreach ($game in @(Get-Process -Name 'WorldOfTanks' -ErrorAction SilentlyContinue)) {
        if (!$game.Path -or (Split-Path -Parent $game.Path) -in $parents) {
            throw 'WoT is running again.'
        }
    }
}

function Receive-File([uri]$Url, $Path, [long]$Limit) {
    for ($hop = 0; $hop -lt 4; $hop++) {
        if ($Url.Scheme -cne 'https' -or $Url.Port -ne 443 -or $Url.UserInfo -or
            $Url.Host -notin @('api.github.com', 'github.com', 'release-assets.githubusercontent.com',
                               'objects.githubusercontent.com')) {
            throw 'Untrusted release URL.'
        }
        $request = [Net.HttpWebRequest][Net.WebRequest]::Create($Url)
        $request.AllowAutoRedirect = $false
        $request.UserAgent = 'Battle-Conquest-Mod'
        $request.Timeout = $request.ReadWriteTimeout = 15000
        $response = $request.GetResponse()
        try {
            if ([int]$response.StatusCode -in @(301, 302, 303, 307, 308)) {
                $location = $response.Headers['Location']
                if (!$location) { throw 'Release redirect has no destination.' }
                $Url = [uri]::new($Url, $location)
                continue
            }
            if ([int]$response.StatusCode -ne 200 -or $response.ContentLength -gt $Limit) {
                throw 'Invalid release response.'
            }
            $output = [IO.File]::Open($Path, [IO.FileMode]::CreateNew)
            try {
                $inputStream = $response.GetResponseStream()
                $buffer = New-Object byte[] 65536
                while (($count = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                    if ($output.Length + $count -gt $Limit) { throw 'Release response is too large.' }
                    $output.Write($buffer, 0, $count)
                }
            } finally { $output.Dispose() }
            return
        } finally { $response.Dispose() }
    }
    throw 'Too many release redirects.'
}

function Receive-Asset($Release, $Name, $Path, [long]$Limit) {
    $assets = @($Release.assets | Where-Object { $_.name -ceq $Name })
    $url = "https://github.com/Battle-Conquest/battle-conquest-mod/releases/download/$($Release.tag_name)/$Name"
    if ($assets.Count -ne 1 -or $assets[0].state -cne 'uploaded' -or
        $assets[0].size -le 0 -or $assets[0].size -gt $Limit -or $assets[0].browser_download_url -cne $url) {
        throw 'The exact release asset is unavailable.'
    }
    Receive-File $url $Path $assets[0].size
    if ((Get-Item -LiteralPath $Path).Length -ne $assets[0].size) { throw 'Incomplete release asset.' }
}

function Get-Package($Path) {
    $zip = [IO.Compression.ZipFile]::OpenRead($Path)
    try {
        $entries = @($zip.Entries | Where-Object { $_.FullName -ceq 'meta.xml' })
        if ($entries.Count -ne 1 -or $entries[0].Length -gt 65536) { return }
        $options = [Xml.XmlReaderSettings]::new()
        $options.CloseInput = $true
        $reader = [Xml.XmlReader]::Create($entries[0].Open(), $options)
        try {
            $xml = [Xml.XmlDocument]::new()
            $xml.XmlResolver = $null
            $xml.Load($reader)
            $id = $xml.SelectSingleNode('/root/id')
            $version = $xml.SelectSingleNode('/root/version')
            if (!$id -or !$version) { return }
            return [pscustomobject]@{
                Id = $id.InnerText; Version = $version.InnerText; Path = $Path
                Entry = $null -ne $zip.GetEntry('res/scripts/client/gui/mods/mod_battle_conquest.pyc')
            }
        } finally { $reader.Dispose() }
    } finally { $zip.Dispose() }
}

function Get-InstalledPackages($Folder) {
    Assert-LocalPath $Folder
    foreach ($item in Get-ChildItem -LiteralPath $Folder -Force) {
        if ($item.PSIsContainer) {
            Get-InstalledPackages $item.FullName
        } elseif ($item.Extension -ieq '.wotmod') {
            Assert-LocalPath $item.FullName
            try { Get-Package $item.FullName }
            catch [IO.InvalidDataException] { continue }
            catch [Xml.XmlException] { continue }
        }
    }
}

function Get-InstalledMod($Folder, $Installed, $DependencyPath, $DependencyHash) {
    $packages = @(Get-InstalledPackages $Folder)
    $mods = @($packages | Where-Object { $_.Id -ceq 'eu.battle-conquest' -or $_.Entry })
    $dependencies = @($packages | Where-Object { $_.Id -ceq 'net.openwg.gameface' })
    if ($mods.Count -ne 1 -or $mods[0].Id -cne 'eu.battle-conquest' -or !$mods[0].Entry -or
        $mods[0].Version -cne $Installed) { throw 'Cannot identify exactly one matching public mod.' }
    if ($dependencies.Count -ne 1 -or $dependencies[0].Path -ine $DependencyPath -or
        (Get-FileHash -LiteralPath $DependencyPath).Hash -ine $DependencyHash) {
        throw 'The shared Gameface package requires manual installation.'
    }
    return $mods[0].Path
}

function Expand-Update($ZipPath, $Staged, $Folder, $GameVersion, $Target) {
    $prefix = "mods/$GameVersion/"
    $zip = [IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $mod = $zip.GetEntry("${prefix}eu.battle-conquest_$Target.wotmod")
        $dependencyPattern = '^' + [regex]::Escape($prefix) + 'net\.openwg/net\.openwg\.gameface_[0-9]+\.[0-9]+\.[0-9]+\.wotmod\z'
        $dependencies = @($zip.Entries | Where-Object { $_.FullName -cmatch $dependencyPattern })
        if ($zip.Entries.Count -ne 3 -or !$mod -or $mod.Length -gt 32MB -or $dependencies.Count -ne 1 -or
            $dependencies[0].Length -gt 32MB -or !$zip.GetEntry('LICENSE-openwg-gameface.txt')) {
            throw 'Unexpected installation archive layout.'
        }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($mod, $Staged)
        $stream = $dependencies[0].Open()
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
        finally { $stream.Dispose(); $sha.Dispose() }
        return @{
            Path = Join-Path $Folder ($dependencies[0].FullName.Substring($prefix.Length))
            Hash = $hash
        }
    } finally { $zip.Dispose() }
}

function Set-UpdateStatus($Directory, $Job, $Phase, $Version) {
    $path = Join-Path $Directory 'status'
    $temporary = Join-Path $Directory "status-$Job.tmp"
    [IO.File]::WriteAllText($temporary, "$Job $Phase $Version")
    try {
        if ([IO.File]::Exists($path)) {
            Assert-LocalPath $path
            # A reader in the running client may briefly hold the status file open.
            for ($attempt = 0; ; $attempt++) {
                try { [IO.File]::Replace($temporary, $path, "$temporary.bak"); break }
                catch [IO.IOException] {
                    if ($attempt -ge 4) { throw }
                    Start-Sleep -Milliseconds 50
                }
            }
        } else { [IO.File]::Move($temporary, $path) }
    } finally {
        [IO.File]::Delete($temporary)
        [IO.File]::Delete("$temporary.bak")
    }
}

function Replace-Mod($Staged, $Destination, $Backup) {
    try { [IO.File]::Replace($Staged, $Destination, $Backup) }
    catch {
        if (![IO.File]::Exists($Destination) -and [IO.File]::Exists($Backup)) {
            [IO.File]::Move($Backup, $Destination)
        }
        throw
    }
}

function Invoke-BattleConquestUpdate([int]$GameProcessId, [string]$Installed, [string]$Target, [string]$Job) {
    if ($Installed -cnotmatch '^[0-9]+\.[0-9]+\.[0-9]+\z' -or $Target -cnotmatch '^[0-9]+\.[0-9]+\.[0-9]+\z' -or
        [version]$Target -le [version]$Installed -or $Job -cnotmatch '^[a-f0-9]{32}\z') { return }
    $root = (Get-Location).ProviderPath
    $directory = $root
    foreach ($name in @('mods', 'configs', 'battle_conquest', 'update')) {
        Assert-LocalPath $directory
        $directory = Join-Path $directory $name
        $null = [IO.Directory]::CreateDirectory($directory)
    }
    Assert-LocalPath $directory
    $lockPath = Join-Path $directory 'installer.lock'
    if (Test-Path -LiteralPath $lockPath) { Assert-LocalPath $lockPath }
    $lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
    $scratch = Join-Path $directory $Job
    $ownsScratch = $false
    $replaced = $false
    try {
        if (Test-Path -LiteralPath $scratch) { throw 'The update workspace already exists.' }
        $null = [IO.Directory]::CreateDirectory($scratch)
        $ownsScratch = $true
        Set-UpdateStatus $directory $Job 'preparing' $Target
        $game = Get-GameProcess $GameProcessId $root
        $null = $game.Handle
        $gameVersion = Get-GameFolder $root
        $folder = Join-Path (Join-Path $root 'mods') $gameVersion
        Assert-LocalPath $folder
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $metadata = Join-Path $scratch 'release.json'
        Receive-File "https://api.github.com/repos/Battle-Conquest/battle-conquest-mod/releases/tags/v$Target" $metadata 1MB
        $release = [IO.File]::ReadAllText($metadata) | ConvertFrom-Json
        if ($release.tag_name -cne "v$Target" -or $release.draft -isnot [bool] -or $release.draft -or
            $release.prerelease -isnot [bool] -or $release.prerelease) { throw 'The exact tag is not a stable release.' }
        $receiptPath = Join-Path $scratch 'release-build.json'
        Receive-Asset $release 'release-build.json' $receiptPath 65536
        $receipt = [IO.File]::ReadAllText($receiptPath) | ConvertFrom-Json
        $bundleName = "battle-conquest-mod_$Target.zip"
        $modName = "eu.battle-conquest_$Target.wotmod"
        if ($receipt.game_version -cne $gameVersion -or $receipt.files.$bundleName -cnotmatch '^[a-f0-9]{64}\z' -or
            $receipt.files.$modName -cnotmatch '^[a-f0-9]{64}\z') { throw 'No matching build receipt for this WoT version.' }
        $bundle = Join-Path $scratch $bundleName
        Receive-Asset $release $bundleName $bundle 32MB
        if ((Get-FileHash -LiteralPath $bundle).Hash -ine $receipt.files.$bundleName) { throw 'ZIP checksum mismatch.' }
        $staged = Join-Path $scratch 'package.tmp'
        $dependency = Expand-Update $bundle $staged $folder $gameVersion $Target
        $package = Get-Package $staged
        if ((Get-FileHash -LiteralPath $staged).Hash -ine $receipt.files.$modName -or !$package -or
            $package.Id -cne 'eu.battle-conquest' -or $package.Version -cne $Target -or !$package.Entry) {
            throw 'The staged package does not match the reviewed release.'
        }
        $destination = Get-InstalledMod $folder $Installed $dependency.Path $dependency.Hash
        $previousHash = (Get-FileHash -LiteralPath $destination).Hash
        Set-UpdateStatus $directory $Job 'ready' $Target
        Wait-GameExit $game $root
        if (Test-Path -LiteralPath (Join-Path $scratch 'cancel-install')) {
            throw 'The updated code could not start in WoT.'
        }
        Assert-LocalPath $staged
        if ((Get-FileHash -LiteralPath $staged).Hash -ine $receipt.files.$modName) {
            throw 'The staged package changed while waiting for WoT to close.'
        }
        if ((Get-GameFolder $root) -cne $gameVersion -or
            (Get-InstalledMod $folder $Installed $dependency.Path $dependency.Hash) -ine $destination -or
            (Get-FileHash -LiteralPath $destination).Hash -cne $previousHash) {
            throw 'The installation changed while waiting for WoT to close.'
        }
        Assert-GameClosed $root
        $backup = Join-Path $directory "previous-$Job.wotmod.bak"
        Replace-Mod $staged $destination $backup
        $replaced = $true
        Set-UpdateStatus $directory $Job 'installed' $Target
        Get-ChildItem -LiteralPath $directory -File -Filter 'previous-*.wotmod.bak' |
            Where-Object { $_.FullName -ne $backup -and $_.Name -cmatch '^previous-[a-f0-9]{32}\.wotmod\.bak\z' } |
            Remove-Item -ErrorAction SilentlyContinue
    } catch {
        if (!$replaced) { Set-UpdateStatus $directory $Job 'failed' $Target }
        throw
    } finally {
        try {
            if ($ownsScratch) { Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue }
        } finally { $lock.Dispose() }
    }
}
