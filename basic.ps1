$ErrorActionPreference='Stop'
$id=(Get-PnpDevice -PresentOnly|Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*'|Select -First 1).InstanceId
if(!$id){throw 'BASIC USB device not found'}
$path='\\?\'+($id -replace '\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}'
python -u "$PSScriptRoot\src\win_basic.py" "$path"
