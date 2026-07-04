import requests
import time
import sys

# Create a sample CSV
csv_content = """Date,Merchant,Amount,Currency
2023-10-01,AMAZON,500.00,INR
2023-10-02,UBER,300.00,INR
"""
with open("test.csv", "w") as f:
    f.write(csv_content)

# 1. Upload CSV
print("Uploading CSV...")
url = "http://localhost:8000/jobs/upload"
with open("test.csv", "rb") as f:
    files = {"file": ("test.csv", f, "text/csv")}
    response = requests.post(url, files=files)

if response.status_code != 202:
    print(f"Failed to upload: {response.text}")
    sys.exit(1)

data = response.json()
job_id = data.get("job_id")
print(f"Upload successful. Job ID: {job_id}")

# 2. Poll Status
print("Polling status...")
status_url = f"http://localhost:8000/jobs/{job_id}/status"
job_url = f"http://localhost:8000/jobs/{job_id}"

max_retries = 20
for _ in range(max_retries):
    resp = requests.get(status_url)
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
        print(f"Failed to fetch status: {resp.status_code}")
    time.sleep(2)
else:
    print("Timeout waiting for job completion.")
    sys.exit(1)

# 3. Fetch full job details
print("Fetching full job details...")
resp = requests.get(job_url)
if resp.status_code == 200:
    job_details = resp.json()
    print("Job Details:")
    print(job_details)
else:
    print(f"Failed to fetch job details: {resp.text}")
    sys.exit(1)

print("Verification complete.")
