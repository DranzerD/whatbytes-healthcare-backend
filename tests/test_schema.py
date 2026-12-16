from django.urls import reverse
from drf_spectacular.validation import validate_schema


def test_public_schema_has_exact_operations_and_security(client):
    response = client.get(reverse("schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    schema = response.json()
    validate_schema(schema)
    paths = schema["paths"]
    expected = {
        "/api/auth/register/": {"post": "201"},
        "/api/auth/login/": {"post": "200"},
        "/api/auth/token/refresh/": {"post": "200"},
        "/api/patients/": {"get": "200", "post": "201"},
        "/api/patients/{id}/": {"get": "200", "put": "200", "delete": "204"},
        "/api/doctors/": {"get": "200", "post": "201"},
        "/api/doctors/{id}/": {"get": "200", "put": "200", "delete": "204"},
        "/api/mappings/": {"get": "200", "post": "201"},
        "/api/mappings/{id}/": {"get": "200", "delete": "204"},
    }
    assert paths.keys() == expected.keys()
    for route, methods in expected.items():
        assert paths[route].keys() == methods.keys()
        for method, code in methods.items():
            operation = paths[route][method]
            assert code in operation["responses"]
            if code == "204":
                assert "content" not in operation["responses"][code]
            if "{id}" in route:
                path_input = [item for item in operation["parameters"] if item["in"] == "path"]
                assert len(path_input) == 1 and path_input[0]["schema"]["type"] == "integer"
            if route.startswith("/api/auth/"):
                assert all(not requirement for requirement in operation.get("security", []))
            else:
                assert operation["security"] == [{"jwtAuth": []}]

    schemes = schema["components"]["securitySchemes"]
    assert schemes["jwtAuth"]["scheme"] == "bearer"
    components = schema["components"]["schemas"]
    for name in ("RegistrationRequest", "LoginRequest"):
        email = components[name]["properties"]["email"]
        assert email["format"] == "email" and email["maxLength"] == 254
    assert "password" in components["RegistrationRequest"]["properties"]
    assert "password" not in components["Registration"]["properties"]
    assert "password" not in components["TokenPairResponse"]["properties"]

    for route in ("/api/patients/", "/api/doctors/", "/api/mappings/", "/api/mappings/{id}/"):
        body = paths[route]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        assert body["type"] == "array"

    mapping = paths["/api/mappings/{id}/"]
    for method, meaning in (("get", "Patient ID"), ("delete", "Mapping ID")):
        assert mapping[method]["parameters"][0]["description"] == meaning
    assert components["MappingInputRequest"]["properties"]["patient"]["type"] == "integer"
    assert components["MappingInputRequest"]["properties"]["doctor"]["type"] == "integer"
    details = components["Mapping"]["properties"]["doctor_details"]
    assert {"$ref": "#/components/schemas/Doctor"} in details.get("allOf", [details])


def test_public_swagger_page(client):
    response = client.get(reverse("swagger-ui"))
    assert response.status_code == 200
    assert b"swagger-ui-bundle.js" in response.content
    assert b"/api/schema/" in response.content
