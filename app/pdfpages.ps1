param([string]$InputPdf,[string]$OutputDir)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Data.Pdf.PdfPageRenderOptions,Windows.Data.Pdf,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$generic=$asTask | Where-Object { $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$action=$asTask | Where-Object { !$_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
function Resolve-Operation($op,$type) {
    $task=$generic.MakeGenericMethod($type).Invoke($null,@($op))
    $task.Wait()
    $task.Result
}
$file=Resolve-Operation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($InputPdf)) ([Windows.Storage.StorageFile])
$pdf=Resolve-Operation ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
if ($pdf.PageCount -gt 80) {throw 'Maximum 80 pages'}
for($i=0;$i -lt $pdf.PageCount;$i++) {
    $page=$pdf.GetPage($i)
    $stream=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]::new()
    $opts=[Windows.Data.Pdf.PdfPageRenderOptions]::new()
    $opts.DestinationWidth=2000
    $opts.BitmapEncoderId=[Windows.Graphics.Imaging.BitmapEncoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]::PngEncoderId
    $task=$action.Invoke($null,@($page.RenderToStreamAsync($stream,$opts)))
    $task.Wait()
    $stream.Seek(0)
    $read=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $out=[IO.File]::Create((Join-Path $OutputDir ('page-{0:000}.png' -f ($i+1))))
    try {$read.CopyTo($out)} finally {$out.Dispose();$read.Dispose();$page.Dispose()}
}
