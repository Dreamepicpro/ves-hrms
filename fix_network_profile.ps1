$profiles = Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\NetworkList\Profiles"
foreach ($profile in $profiles) {
    $name = (Get-ItemProperty $profile.PSPath).ProfileName
    $category = (Get-ItemProperty $profile.PSPath).Category
    Write-Host "Profile: $name  |  Category: $category  |  Path: $($profile.PSPath)"
    if ($name -eq "Network 2") {
        # Category 0 = Public, 1 = Private, 2 = Domain
        Set-ItemProperty -Path $profile.PSPath -Name "Category" -Value 1
        Write-Host ">>> Changed 'Network 2' from Public to Private!" -ForegroundColor Green
    }
}
Write-Host ""
Write-Host "Done. Please close this window." -ForegroundColor Yellow
Read-Host "Press Enter to exit"
