# Нагрузка на backend для дашбордов и проверки алертов (Windows PowerShell)
# Три клиента: хороший, средний и плохой, каждый в обе модели
# Запуск: powershell -File scripts/monitoring_load.ps1 [-Minutes 3]
param([int]$Minutes = 3)

$base = '{"LIMIT_BAL":50000,"SEX":2,"EDUCATION":2,"MARRIAGE":1,"AGE":35,"PAY_0":2,"PAY_2":2,"PAY_3":0,"PAY_4":0,"PAY_5":0,"PAY_6":0,"BILL_AMT1":46000,"BILL_AMT2":45000,"BILL_AMT3":44000,"BILL_AMT4":40000,"BILL_AMT5":38000,"BILL_AMT6":36000,"PAY_AMT1":0,"PAY_AMT2":1500,"PAY_AMT3":1500,"PAY_AMT4":1500,"PAY_AMT5":1500,"PAY_AMT6":1500}'
$pays = "PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"
$amts = "PAY_AMT1", "PAY_AMT2", "PAY_AMT3", "PAY_AMT4", "PAY_AMT5", "PAY_AMT6"

$good = $base | ConvertFrom-Json
$good.LIMIT_BAL = 500000; $good.AGE = 40
foreach ($k in $pays) { $good.$k = -1 }
foreach ($k in $amts) { $good.$k = 20000 }

$mid = $base | ConvertFrom-Json
$mid.LIMIT_BAL = 150000; $mid.PAY_0 = 0; $mid.PAY_2 = 0; $mid.PAY_AMT1 = 3000

$bad = $base | ConvertFrom-Json
$bad.LIMIT_BAL = 20000
foreach ($k in $pays) { $bad.$k = 3 }
foreach ($k in $amts) { $bad.$k = 0 }

$clients = @($good, $mid, $bad) | ForEach-Object { $_ | ConvertTo-Json -Compress }

# Без keep-alive: после ответа 500 PowerShell иначе ломает следующий запрос
$end = (Get-Date).AddMinutes($Minutes)
$ok = 0; $fail = 0
while ((Get-Date) -lt $end) {
    foreach ($c in $clients) {
        foreach ($path in "predict", "v2/predict") {
            try {
                Invoke-RestMethod -Method Post -Uri "http://localhost:8000/$path" -ContentType "application/json" -Body $c -DisableKeepAlive | Out-Null
                $ok++
            } catch { $fail++ }
        }
    }
    Start-Sleep -Milliseconds 200
}
Write-Host "Load finished: ok $ok, errors $fail"
