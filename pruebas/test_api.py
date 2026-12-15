"""Pruebas automaticas de la API de ShopFast (Hito 5).  pytest pruebas -q"""
import pytest
from fastapi.testclient import TestClient

from app.api import BackendLocal, crear_app

H = {"X-API-Key": "k"}


@pytest.fixture(scope="module")
def c():
    return TestClient(crear_app(BackendLocal(), "k", limite_por_minuto=1000))


def test_salud_responde_sin_clave(c):
    assert c.get("/salud").status_code == 200


def test_recomendaciones_devuelve_10_productos(c):
    j = c.get("/v1/recomendaciones/10", headers=H).json()
    assert len(j["recomendaciones"]) == 10


def test_sin_clave_da_401(c):
    assert c.get("/v1/recomendaciones/10").status_code == 401


def test_clave_incorrecta_da_401(c):
    assert c.get("/v1/recomendaciones/10", headers={"X-API-Key": "otra"}).status_code == 401


def test_parametro_n_devuelve_cantidad_solicitada(c):
    r = c.get("/v1/recomendaciones/10?n=3", headers=H)
    assert r.status_code == 200
    assert len(r.json()["recomendaciones"]) == 3


def test_usuario_nuevo_recibe_mas_vendidos(c):
    conocido = c.get("/v1/recomendaciones/10", headers=H).json()
    r = c.get("/v1/recomendaciones/999999", headers=H)
    assert r.status_code == 200
    nuevo = r.json()
    assert len(nuevo["recomendaciones"]) == 10
    assert nuevo["origen"] != conocido["origen"]


def test_producto_inexistente_da_404(c):
    assert c.get("/v1/productos/999999/similares", headers=H).status_code == 404


def test_interaccion_valida_da_201(c):
    r = c.post(
        "/v1/interacciones",
        headers=H,
        json={"usuario_id": 12, "producto_id": 40, "tipo": "compra"},
    )
    assert r.status_code == 201
    assert r.json()["registrada"] is True


def test_interaccion_invalida_da_422(c):
    r = c.post(
        "/v1/interacciones",
        headers=H,
        json={"usuario_id": 12, "producto_id": 40, "tipo": "favorito"},
    )
    assert r.status_code == 422


def test_metricas_devuelve_latencias_y_contadores(c):
    r = c.get("/v1/metricas", headers=H)
    assert r.status_code == 200
    j = r.json()
    assert "solicitudes_ok" in j and "tasa_error" in j
    assert {"p50", "p95", "p99"} <= set(j["latencia_ms"].keys())


def test_superar_limite_por_minuto_da_429():
    cliente_limitado = TestClient(crear_app(BackendLocal(), "k", limite_por_minuto=3))
    for _ in range(3):
        assert cliente_limitado.get("/v1/recomendaciones/10", headers=H).status_code == 200
    assert cliente_limitado.get("/v1/recomendaciones/10", headers=H).status_code == 429