# Delete all BLOCK rules for python.exe, then add ALLOW rules
# Run as admin

# 1. Remove all inbound BLOCK rules for python.exe
$blockRules = Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True | Where-Object { $_.DisplayName -match 'python' }
foreach ($rule in $blockRules) {
    Write-Host "REMOVING BLOCK rule: $($rule.DisplayName) (ID: $($rule.Name))" -ForegroundColor Red
    Remove-NetFirewallRule -Name $rule.Name
}

# 2. Also remove any with the generic name that might match python
$genericBlocks = Get-NetFirewallRule -Direction Inbound -Action Block | Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | Where-Object { $_.Program -match 'python' }
foreach ($rule in $genericBlocks) {
    Write-Host "REMOVING BLOCK rule by program path: $($rule.Program)" -ForegroundColor Red
    Get-NetFirewallRule | Where-Object { $_.Name -eq $rule.InstanceID } | Remove-NetFirewallRule
}

# 3. Ensure our ALLOW rules exist
Write-Host "`nAdding ALLOW rules..." -ForegroundColor Green

New-NetFirewallRule -DisplayName "VES HRMS Python Allow" -Direction Inbound -Action Allow -Program "d:\HRApplicaiton\GLA_HR_Applications\venv\Scripts\python.exe" -Profile Any -Enabled True -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Canteen Python Allow" -Direction Inbound -Action Allow -Program "C:\Users\new\AppData\Local\Programs\Python\Python313\python.exe" -Profile Any -Enabled True -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Port 5000 Allow" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5000 -Profile Any -Enabled True -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Port 5001 Allow" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5001 -Profile Any -Enabled True -ErrorAction SilentlyContinue

Write-Host "`nDone! All Python block rules removed and allow rules added." -ForegroundColor Green
Write-Host "Try the links from the other PC now!" -ForegroundColor Yellow
Read-Host "`nPress Enter to exit"
