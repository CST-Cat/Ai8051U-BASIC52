param(
 [ValidateSet('terminal','suite')][string]$Mode = 'terminal',
 [string]$Label = 'littlec-01',
 [double]$Timeout = 20
)
$ErrorActionPreference = 'Stop'
$all = @(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')
if ($all.Count -ne 1) { throw "Expected exactly one Ai8051U application HID; found $($all.Count)" }
$path='\\?\'+($all[0].InstanceId -replace '\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}'
python -B -u "$PSScriptRoot\host.py" "$path" --mode "$Mode" --label "$Label" --timeout "$Timeout"
exit $LASTEXITCODE
