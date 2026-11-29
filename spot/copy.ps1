# Keeps a picture in Pictures\spot and puts it on the clipboard. Prints where it is.
# Windows PowerShell 5.1, ASCII only. Started by spot.share, natively or from WSL.
param([string]$Source, [string]$Name)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$dir = Join-Path ([Environment]::GetFolderPath('MyPictures')) 'spot'
$null = New-Item -ItemType Directory -Force -Path $dir
$file = Join-Path $dir $Name
Copy-Item -LiteralPath $Source -Destination $file -Force
$bytes = [IO.File]::ReadAllBytes($file)
$png = New-Object IO.MemoryStream (, $bytes)
$bitmap = New-Object Drawing.Bitmap $png
$data = New-Object Windows.Forms.DataObject
$data.SetData('PNG', $false, (New-Object IO.MemoryStream (, $bytes)))
$data.SetData([Windows.Forms.DataFormats]::Bitmap, $true, $bitmap)
[Windows.Forms.Clipboard]::SetDataObject($data, $true, 10, 100)
[Console]::Out.WriteLine($file)
