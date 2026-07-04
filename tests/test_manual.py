import sys
import time
import httpx

print("Starting E2E upload test")

csv_content = b"Date,Merchant,Amount,Currency,txn_id,account_id,status,category,notes\n2023-10-01,AMAZON,500.00,INR,tx_1,acc_1,COMPLETED,,Test note\n2023-10-02,UBER,300.00,INR,tx_2,acc_1,COMPLETED,,Another note\n"

# 1. Upload
print("Uploading CSV...")
with httpx.Client(base_url="http://localhost:8000") as client:
    files = {"file": ("test.csv", csv_content, "text/csv")}
    resp = client.post("/jobs/upload", files=files)
    
    if resp.status_code != 202:
        print(f"Failed to upload: {resp.text}")
        sys.exit(1)
        
    data = resp.json()
    job_id = data.get("job_id")
    print(f"Upload successful. Job ID: {job_id}")

    # 2. Poll Status
    print("Polling status...")
    max_retries = 20
    for _ in range(max_retries):
        resp = client.get(f"/jobs/{job_id}/status")
        if resp.status_code == 200:
            status_data = resp.json()
            status = status_data.get("status")
            print(f"Current status: {status}")
            if status == "completed":
                print("Job completed successfully!")
                break
            elif status == "failed":
                print(f"Job failed! Response: {status_data}")
                sys.exit(1)
        else:
            print(f"Failed to fetch status: {resp.status_code} {resp.text}")
        time.sleep(2)
    else:
        print("Timeout waiting for job completion.")
        sys.exit(1)

    # 3. Fetch details
    print("Fetching full job details...")
    resp = client.get(f"/jobs/{job_id}/results")
    if resp.status_code == 200:
        job_details = resp.json()
        print("Job Details:")
        print(job_details)
        print("Verification complete.")
        sys.exit(0)
    else:
        print(f"Failed to fetch job details: {resp.text}")
        sys.exit(1)
