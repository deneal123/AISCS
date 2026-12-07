param([string]$Root = (Split-Path -Parent $PSScriptRoot))
# Word COM cannot write into the project folder here (SaveAs2/ExportAsFixedFormat hang),
# so each conversion runs in its own Word session and writes to %TEMP%, then is copied back.
$ErrorActionPreference = 'Stop'
$docx = Join-Path $Root 'build\article.docx'
$doc  = Join-Path $Root 'build\article.doc'
$pdf  = Join-Path $Root 'build\article-word.pdf'

function Convert-Docx([string]$In, [string]$Out, [int]$Format) {
  $word = New-Object -ComObject Word.Application
  try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $d = $word.Documents.Open($In, $false, $true)
    Remove-Item $Out -Force -ErrorAction SilentlyContinue
    $d.SaveAs2($Out, $Format)
    $d.Close(0)
  } finally { try { $word.Quit() } catch { } }
}

$word = New-Object -ComObject Word.Application
try {
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $d = $word.Documents.Open($docx, $false, $true)
  Write-Output ('pages={0} words={1} tables={2} pics={3} spelling={4}' -f $d.ComputeStatistics(2), $d.ComputeStatistics(0), $d.Tables.Count, $d.InlineShapes.Count, $d.SpellingErrors.Count)
  $d.Close(0)
} finally { try { $word.Quit() } catch { } }

Convert-Docx $docx (Join-Path $env:TEMP 'pub002-export.doc') 0
Convert-Docx $docx (Join-Path $env:TEMP 'pub002-export.pdf') 17
Copy-Item (Join-Path $env:TEMP 'pub002-export.doc') $doc -Force
Copy-Item (Join-Path $env:TEMP 'pub002-export.pdf') $pdf -Force
Write-Output ('doc={0} pdf={1}' -f (Get-Item $doc).Length, (Get-Item $pdf).Length)