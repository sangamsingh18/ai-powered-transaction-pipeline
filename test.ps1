$csvContent = @"
Date,Merchant,Amount,Currency
2023-10-01,AMAZON,500.00,INR
2023-10-02,UBER,300.00,INR
"@
$csvContent | Out-File -FilePath test.csv -Encoding ascii

Write-Host "Uploading CSV..."
$response = Invoke-RestMethod -Uri 'http://localhost:8000/jobs/upload' -Method Post -Form @{ file = Get-Item -Path 'test.csv' }
$jobId = $response.job_id
Write-Host "Upload successful. Job ID: $jobId"

Write-Host "Polling status..."
$maxRetries = 20
$completed = $false

for ($i = 0; $i -lt $maxRetries; $i++) {
    $statusResponse = Invoke-RestMethod -Uri "http://localhost:8000/jobs/$jobId/status"
    $status = $statusResponse.status
    Write-Host "Current status: $status"
    
    if ($status -eq 'completed') {
        Write-Host "Job completed successfully!"
        $completed = $true
        break
    }
    elseif ($status -eq 'failed') {
        Write-Host "Job failed!"
        exit 1
    }
    
    Start-Sleep -Seconds 2
}

if (-not $completed) {
    Write-Host "Timeout waiting for job completion."
    exit 1
}

Write-Host "Fetching full job details..."
$jobDetails = Invoke-RestMethod -Uri "http://localhost:8000/jobs/$jobId"
$jobDetails | ConvertTo-Json -Depth 5
Write-Host "Verification complete."
