import subprocess
import os

ps_script = """
$dao = New-Object -ComObject DAO.DBEngine.120
$db = $dao.OpenDatabase('C:\\Apps\\CEFA\\Serenity v3.56.accdb')
Write-Host "Total TableDefs: $($db.TableDefs.Count)"
$linked = @()
$local = @()
foreach ($td in $db.TableDefs) {
    if ($td.Name -notmatch '^MSys' -and $td.Name -notmatch '^~') {
        if ($td.Connect -ne '') {
            $linked += "$($td.Name)||$($td.Connect)||$($td.SourceTableName)"
        } else {
            $local += $td.Name
        }
    }
}
$db.Close()
Write-Host "LINKED_COUNT:$($linked.Count)"
foreach ($l in $linked) {
    Write-Host "LINKED:$l"
}
Write-Host "LOCAL_COUNT:$($local.Count)"
foreach ($loc in $local) {
    Write-Host "LOCAL:$loc"
}
"""

with open("temp_inspect.ps1", "w", encoding="utf-8") as f:
    f.write(ps_script)

res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "temp_inspect.ps1"], capture_output=True, text=True)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)

if os.path.exists("temp_inspect.ps1"):
    os.remove("temp_inspect.ps1")
