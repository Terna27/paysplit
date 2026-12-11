from uuid import uuid4
import httpx
import pytest
from app.providers.virtual_account import BASE, GatewayError, reserve


@pytest.mark.parametrize("case", ["create", "retry", "pending", "wrong_owner", "unauthorized", "timeout"])
def test_virtual_account(case):
    owner = uuid4()
    ref = "ps_" + owner.hex
    writes = []

    def respond(request):
        if request.url.path == "/v1/product":
            return httpx.Response(200, json={"success": True, "data": {"mode":"Test","keyKind":"Secret"}})
        if case == "unauthorized":
            return httpx.Response(401, json={"success": False})
        if case == "timeout":
            raise httpx.ReadTimeout("timeout")
        if request.method == "GET":
            assert request.url.path == "/v1/virtual-accounts/" + ref
            if case == "create":
                return httpx.Response(404, json={"error":{"code":"not_found"}})
        else:
            writes.append(request.headers["Idempotency-Key"])
        data = {"reference": ref, "id":"provider-id", "mode":"Test", "currency":"NGN",
                "customer":{"externalId":"other" if case == "wrong_owner" else str(owner)},
                "status":"Pending" if case == "pending" else "Active",
                "accounts":[{"bankName":"Example", "accountNumber":"0000000000"}]}
        return httpx.Response(200, json={"success":True,"data":data})

    with httpx.Client(base_url=BASE + "/", transport=httpx.MockTransport(respond)) as api:
        if case in ("wrong_owner", "unauthorized", "timeout"):
            with pytest.raises(GatewayError):
                reserve(api, owner, "Bvn", "22222222222")
        else:
            result = reserve(api, owner, "Bvn", "22222222222")
            assert result["status"] == ("pending" if case == "pending" else "active")
            assert result["provider_reference"] == "provider-id"
    assert writes == (["reserve-" + ref] if case == "create" else [])
