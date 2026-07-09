import requests
import json

# API endpoint
url = "https://api.semoa-payments.ovh/dev-v3/orders"

# Your Bearer token
bearer_token = "<YOUR_TOKEN_HERE>"

# Headers
headers = {
    "Authorization": f"Bearer {bearer_token}",
    "Content-Type": "application/json"
}

# Body payload (required fields only)
payload = {
    "amount": 100,  # Amount to be paid
    "currency": "FCFA",
    "client": {
        "phone": "+22890112783"
    },
    "gateway": {
        "reference": "e2daf18d-b8d8-42b7-ac42-e3ab8bdb95c1"
    }
}

# Make the POST request
response = requests.post(url, headers=headers, data=json.dumps(payload))

# Check the response
if response.status_code == 200:
    data = response.json()
    print("Order created successfully!")
    print("Order Reference:", data.get("order_reference"))
    print("Bill URL:", data.get("bill_url"))
    print("Payment State:", data.get("state"))
else:
    print("Error creating order:", response.status_code, response.text)