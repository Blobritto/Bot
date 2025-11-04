"""
Test EXACTLY as shown in ProjectX documentation
Using contract STRING "CON.F.US.MNQ.Z25"
"""

import json
import requests
from datetime import datetime, timedelta

print("="*70)
print("TESTING EXACTLY FROM DOCUMENTATION")
print("="*70)
print()

# Load config
with open("config.json", "r") as f:
    config = json.load(f)

# Authenticate
from utils.token_manager import TokenManager
username = config.get("USERNAME")
api_key = config.get("API_KEY")
token_mgr = TokenManager(username, api_key)
token = token_mgr.get_access_token()

print(f"✓ Authenticated\n")

# Get contract from config
contract_string = config.get("contractId", "CON.F.US.MNQ.Z25")
print(f"Contract: {contract_string}\n")

# Build request EXACTLY like documentation
url = "https://api.topstepx.com/api/History/retrieveBars"

now = datetime.utcnow()
start_time = now - timedelta(hours=4)

# EXACT payload from documentation (uses STRING contractId!)
payload = {
    "contractId": contract_string,          # STRING not integer!
    "live": False,
    "startTime": start_time.isoformat() + "Z",
    "endTime": now.isoformat() + "Z",
    "unit": 2,                              # 2 = Minute  
    "unitNumber": 1,                        # 1-minute bars
    "limit": 100,
    "includePartialBar": False
}

headers = {
    "Authorization": f"Bearer {token}",
    "accept": "text/plain",                 # Like in docs
    "Content-Type": "application/json"
}

print("Request:")
print(f"  URL: {url}")
print(f"  Method: POST")
print()
print("Payload:")
print(json.dumps(payload, indent=2))
print()
print("Sending request...")
print()

response = requests.post(
    url,
    json=payload,
    headers=headers,
    timeout=30
)

print(f"Response Status: {response.status_code}")
print()

if response.status_code == 200:
    data = response.json()
    
    print("Response:")
    print(json.dumps(data, indent=2)[:500])
    print()
    
    if data.get("success"):
        bars = data.get("bars", [])
        print("="*70)
        print(f"✓✓✓ SUCCESS! Received {len(bars)} bars!")
        print("="*70)
        print()
        
        if bars:
            print("First bar:")
            first_bar = bars[0]
            print(f"  Time: {first_bar.get('t')}")
            print(f"  Open: {first_bar.get('o')}")
            print(f"  High: {first_bar.get('h')}")
            print(f"  Low: {first_bar.get('l')}")
            print(f"  Close: {first_bar.get('c')}")
            print(f"  Volume: {first_bar.get('v')}")
            print()
            
            print("Last bar:")
            last_bar = bars[-1]
            print(f"  Time: {last_bar.get('t')}")
            print(f"  Close: {last_bar.get('c')}")
            print()
            
            # Quick brick conversion test
            brick_size = config.get("renko_brick_size", 5.0)
            bricks = []
            
            first_close = bars[0]["c"]
            last_brick = round(first_close / brick_size) * brick_size
            bricks.append(last_brick)
            
            for bar in bars:
                high = bar["h"]
                low = bar["l"]
                
                while high >= last_brick + brick_size:
                    last_brick += brick_size
                    bricks.append(last_brick)
                
                while low <= last_brick - brick_size:
                    last_brick -= brick_size
                    bricks.append(last_brick)
            
            print(f"Converted to {len(bricks)} Renko bricks")
            print(f"  Range: {bricks[0]:.2f} to {bricks[-1]:.2f}")
            print()
            print("="*70)
            print("✓ API WORKS! Can fetch historical data!")
            print("="*70)
    else:
        print("❌ API returned success=false")
        print(f"  Error: {data.get('errorMessage')}")
        
else:
    print(f"❌ HTTP {response.status_code}")
    try:
        error_data = response.json()
        print("Error response:")
        print(json.dumps(error_data, indent=2))
    except:
        print(f"Response text: {response.text[:500]}")

print()