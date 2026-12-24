# Windows PowerShell 5.1. Use a trusted, generated DWG only. All edits occur on a fresh copy.
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$Source,
 [Parameter(Mandatory=$true)][string]$Candidate,
 [Parameter(Mandatory=$true)][string]$DimensionPattern,
 [Parameter(Mandatory=$true)][double]$ExpectedLength,
 [Parameter(Mandatory=$true)][string]$CellText,
 [string]$ProgID='AutoCAD.Application',
 [int]$WaitSeconds=60
)
$ErrorActionPreference='Stop'
if($ExpectedLength -le 0 -or $ProgID -notmatch '^AutoCAD\.Application(\.\d+(\.\d+)?)?$'){throw 'Check CAD parameters'}
$inputFile=(Resolve-Path -LiteralPath $Source).Path
$outputFile=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Candidate)
if([IO.Path]::GetExtension($inputFile) -ne '.dwg' -or [IO.Path]::GetExtension($outputFile) -ne '.dwg'){throw 'Expected DWG'}
if(Test-Path -LiteralPath $outputFile){throw 'Use a new local candidate path'}
$folder=Split-Path -Parent $outputFile
if(!(Test-Path -LiteralPath $folder -PathType Container) -or $outputFile.StartsWith('\\') -or ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($outputFile))).DriveType -ne 'Fixed'){throw 'Use local staging'}
$copy=Join-Path $folder ("edit_"+[guid]::NewGuid().ToString("N")+".dwg")
[IO.File]::Copy($inputFile,$copy,$false)
$hash=(Get-FileHash -LiteralPath $inputFile).Hash
try{$app=[Runtime.InteropServices.Marshal]::GetActiveObject($ProgID)}catch{$app=New-Object -ComObject $ProgID}
$app.Visible=$true
function Wait-DrawingIdle {
 param([string]$Expected)
 for($j=0;$j -lt $WaitSeconds;$j++){
  try{
   if($app.GetAcadState().IsQuiescent -and (!$Expected -or $app.ActiveDocument.FullName -eq $Expected)){return}
  }catch{}
  Start-Sleep -Seconds 1
 }
 throw "AutoCAD not ready for $Expected"
}
function Find-DrawingObjects {
 param($Drawing)
 $dim=$null;$cell=$null;$circle=$null;$count=0;$all=@()
 foreach($e in $Drawing.ModelSpace){
  switch($e.ObjectName){
   'AcDbRotatedDimension' {
    $all+=$e
    if($e.TextOverride -match $DimensionPattern){$dim=$e;$count++}
   }
   'AcDbText' {if($e.TextString -eq $CellText){$cell=$e}}
   'AcDbCircle' {if(!$circle -or $circle.Radius -lt $e.Radius){$circle=$e}}
  }
 }
 if($count -ne 1 -or !$cell -or !$circle){throw 'Need a unique length dimension, an editable value and a circle'}
 return @{dim=$dim;cell=$cell;circle=$circle;all=$all}
}
Wait-DrawingIdle ''
$test=$null
try{
 $null=$app.Documents.Open($copy,$false)
 Wait-DrawingIdle $copy
 $test=$app.ActiveDocument
 if($test.ReadOnly -or $test.FullName -ne $copy){throw 'Check document identity and write access'}
 $items=Find-DrawingObjects $test
 foreach($e in $items.all){$e.TextOverride=$e.TextOverride;$e.Update()}
 $test.Regen(1)
 $dim=$items.dim;$cell=$items.cell;$circle=$items.circle
 if($null -eq $dim.Measurement -or [math]::Abs($dim.Measurement-$ExpectedLength) -gt 0.00001){throw 'Wrong length'}
 $lower=$dim.ToleranceLowerLimit;$upper=$dim.ToleranceUpperLimit;$radius=$circle.Radius
 $count=$items.all.Count
 if(Test-Path -LiteralPath $outputFile){throw 'Output already exists'}
 $test.SaveAs($outputFile,64)
 Wait-DrawingIdle $outputFile
 if($test.FullName -ne $outputFile){throw 'SaveAs failed'}
 # Uncommitted edit probe. Never save this probe.
 $dim.ToleranceLowerLimit=$lower+.01
 $circle.Radius=$radius+.01
 $cell.TextString='EDIT_CHECK'
 $dim.ScaleEntity([double[]]@(0,0,0),(($ExpectedLength+.1)/$ExpectedLength))
 $test.Regen(1)
 if($cell.TextString -ne 'EDIT_CHECK' -or [math]::Abs($circle.Radius-$radius-.01) -gt .00001 -or [math]::Abs($dim.Measurement-$ExpectedLength-.1) -gt .00001 -or [math]::Abs($dim.ToleranceLowerLimit-$lower-.01) -gt .00001){throw 'Editing check failed'}
}finally{
 if($test -and ($test.FullName -eq $copy -or $test.FullName -eq $outputFile)){$test.Close($false)}
}
$reopened=$null
try{
 Wait-DrawingIdle ''
 $null=$app.Documents.Open($outputFile,$false)
 Wait-DrawingIdle $outputFile
 $reopened=$app.ActiveDocument
 if($reopened.ReadOnly -or $reopened.FullName -ne $outputFile){throw 'Reopen failed'}
 $again=Find-DrawingObjects $reopened
 if($again.all.Count -ne $count -or $null -eq $again.dim.Measurement -or [math]::Abs($again.dim.Measurement-$ExpectedLength) -gt .00001 -or [math]::Abs($again.circle.Radius-$radius) -gt .00001 -or [math]::Abs($again.dim.ToleranceLowerLimit-$lower) -gt .00001 -or [math]::Abs($again.dim.ToleranceUpperLimit-$upper) -gt .00001){throw 'Reopen values differ'}
 if((Get-FileHash -LiteralPath $inputFile).Hash -ne $hash){throw 'Input changed'}
 $summary=[pscustomobject]@{AutoCAD=$app.Version;DWG=[IO.Path]::GetFileName($outputFile);Dimensions=$count;Length=$again.dim.Measurement;Upper=$upper;Lower=$lower;Entities=$reopened.ModelSpace.Count;ReopenedWritable=$true;ProbePassed=$true;SHA256=''}
}finally{
 if($reopened -and $reopened.FullName -eq $outputFile){$reopened.Close($false)}
}
$summary.SHA256=(Get-FileHash -LiteralPath $outputFile).Hash
$summary | ConvertTo-Json -Compress