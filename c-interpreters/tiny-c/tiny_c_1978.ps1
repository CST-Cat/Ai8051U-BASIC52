param([switch]$Test)
$ErrorActionPreference = 'Stop'
$all = @(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')
if ($all.Count -ne 1) {throw "Expected exactly one Ai8051U application HID; found $($all.Count)"}
$path='\\?\'+($all[0].InstanceId -replace '\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}'
if ($Test) { python -B -u "$PSScriptRoot\console.py" "$path" --test }
else { python -B -u "$PSScriptRoot\console.py" "$path" }
exit $LASTEXITCODE
