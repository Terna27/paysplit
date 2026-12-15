import os
import httpx
from dotenv import load_dotenv

load_dotenv(".env")

BASE = "https://sandbox.monnify.com"

def reserve_test():
    key = os.getenv("MONNIFY_API_KEY")
    secret = os.getenv("MONNIFY_SECRET_KEY")
    contract = os.getenv("MONNIFY_CONTRACT_CODE")

    if not all([key, secret, contract]):
        raise SystemExit("Missing Monnify credentials")

    with httpx.Client(timeout=30) as client:
        response = client.post(
            BASE + "/api/v1/auth/login",
            auth=(key, secret)
        )
        response.raise_for_status()
        data = response.json()

        if not data.get("requestSuccessful"):
            raise SystemExit("Authentication failed")

        token = data["responseBody"]["accessToken"]
        print("Authentication successful")

        response = client.post(
            BASE + "/api/v2/bank-transfer/reserved-accounts",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "accountReference": "paysplit-contract-check-v1",
                "accountName": "PaySplit Sandbox",
                "currencyCode": "NGN",
                "contractCode": contract,
                "customerEmail": "paysplit-test@example.com",
                "customerName": "John Doe",
                "bvn": "21212121212",
                "getAllAvailableBanks": True
            }
        )

        print("HTTP status:", response.status_code)
        result = response.json()
        print("Successful:", result.get("requestSuccessful"))
        print("Response code:", result.get("responseCode"))

        if result.get("requestSuccessful"):
            body = result["responseBody"]
            accounts = body.get("accounts", [])
            print("Accounts returned:", len(accounts))

            for account in accounts:
                print("Bank:", account.get("bankName"))
                number = account.get("accountNumber", "")
                print("Account ending:", number[-4:])

        else:
            print("Message:", result.get("responseMessage"))

if __name__ == "__main__":
    reserve_test()
