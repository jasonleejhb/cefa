import subprocess
import os

ps_script = """
$dao = New-Object -ComObject DAO.DBEngine.120
$db = $dao.OpenDatabase('C:\\Apps\\CEFA\\Serenity v3.56.accdb')
$linked = @()
foreach ($td in $db.TableDefs) {
    if (-not ($td.Name -like 'MSys*' -or $td.Name -like '~*')) {
        if ($td.Connect -ne '') {
            $linked += [PSCustomObject]@{
                Name = $td.Name
                Connect = $td.Connect
                Source = $td.SourceTableName
                Fields = ($td.Fields | ForEach-Object { $_.Name }) -join ','
            }
        }
    }
}
$db.Close()
$linked | ConvertTo-Json -Depth 3 | Out-File -FilePath 'C:\\Apps\\CEFA\\Dev\\linked_tables.json' -Encoding utf8
Write-Host "Exported $($linked.Count) linked tables info to linked_tables.json"
"""

with open("temp_linked.ps1", "w", encoding="utf-8") as f:
    f.write(ps_script)

res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "temp_linked.ps1"], capture_output=True, text=True)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)

if os.path.exists("temp_linked.ps1"):
    os.remove("temp_linked.ps1")
