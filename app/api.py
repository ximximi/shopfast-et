"""API REST de ShopFast  --  Hito 3."""
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field


class Interaccion(BaseModel):
    """Cuerpo de POST /v1/interacciones (validado por pydantic: tipo solo puede ser vista, carrito o compra)."""
    usuario_id: int = Field(ge=1, examples=[12])
    producto_id: int = Field(ge=1, examples=[40])
    tipo: Literal["vista", "carrito", "compra"]


class BackendLocal:
    """Usa el modelo dentro del mismo proceso (para probar sin Docker)."""
    nombre = "local"

    def __init__(self):
        from app.modelo import Recomendador
        self.m = Recomendador.cargar()

    def invocar(self, entrada):
        return self.m.invocar(entrada)


class BackendHttp:
    """Llama al contenedor del modelo por red (asi funciona en Docker y asi funcionaria con SageMaker)."""
    nombre = "http"

    def __init__(self, url):
        self.url = url.rstrip("/")

    def invocar(self, entrada):
        import requests
        r = requests.post(f"{self.url}/invocations", json=entrada, timeout=2)
        if r.status_code == 404:
            raise KeyError(entrada)
        r.raise_for_status()
        return r.json()


def percentil(vals, p):
    """percentil([10, 20, 30, 40], 95) -> el valor bajo el cual queda el 95 % de las mediciones."""
    if not vals:
        return 0.0
    v = sorted(vals)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 1)


def crear_app(backend, api_key, limite_por_minuto=100):
    app = FastAPI(
        title="API de recomendaciones ShopFast",
        version="1.0.0",
        description="Recomienda productos por usuario y busca productos similares.",
    )
    est = {
        "ok": 0,
        "e4": 0,
        "e5": 0,
        "lat": deque(maxlen=2000),
        "inter": deque(maxlen=1000),
        "ventanas": defaultdict(deque),
    }

    # ================= AYUDANTE YA HECHO =================
    def consultar(entrada: dict):
        t0 = time.perf_counter()
        try:
            res = backend.invocar(entrada)
        except KeyError:
            est["e4"] += 1
            raise HTTPException(404, "Producto desconocido.")
        except Exception:  # noqa: BLE001
            est["e5"] += 1
            raise HTTPException(502, "El modelo no respondio.")
        ms = (time.perf_counter() - t0) * 1000
        est["lat"].append(ms)
        est["ok"] += 1
        return {**res, "latencia_ms": round(ms, 1)}

    # ================= ETAPA 1: salud =================
    @app.get("/salud", tags=["operacion"])
    def salud():
        return {"estado": "ok", "backend": backend.nombre}

    # ================= ETAPAS 2 y 7: seguridad + limite por minuto =================
    def autenticar(request: Request):
        clave = request.headers.get("x-api-key", "")
        if not clave or not secrets.compare_digest(clave.encode(), api_key.encode()):
            est["e4"] += 1
            raise HTTPException(401, "Falta la clave X-API-Key o es incorrecta.")

        v = est["ventanas"][clave]
        ahora = time.time()
        while v and ahora - v[0] > 60:
            v.popleft()
        if len(v) >= limite_por_minuto:
            est["e4"] += 1
            raise HTTPException(429, "Demasiadas solicitudes.", headers={"Retry-After": "60"})
        v.append(ahora)

    # ================= ETAPA 3: recomendaciones por usuario =================
    @app.get(
        "/v1/recomendaciones/{usuario_id}",
        tags=["recomendaciones"],
        dependencies=[Depends(autenticar)],
        summary="Top de productos para un usuario (usuario nuevo = mas vendidos)",
    )
    def recomendaciones(usuario_id: int, n: int = Query(10, ge=1, le=50)):
        return consultar({"usuario_id": usuario_id, "n": n})

    # ================= ETAPA 4: productos similares =================
    @app.get(
        "/v1/productos/{producto_id}/similares",
        tags=["recomendaciones"],
        dependencies=[Depends(autenticar)],
        summary="Productos similares a uno dado",
    )
    def similares(producto_id: int, n: int = Query(5, ge=1, le=50)):
        return consultar({"producto_id": producto_id, "n": n})

    # ================= ETAPA 5: interacciones =================
    @app.post(
        "/v1/interacciones",
        status_code=201,
        tags=["interacciones"],
        dependencies=[Depends(autenticar)],
        summary="Registra una vista, carrito o compra",
    )
    def registrar(i: Interaccion):
        est["inter"].append(i.model_dump())
        return {"registrada": True, "total_guardadas": len(est["inter"])}

    # ================= ETAPA 6: metricas =================
    @app.get(
        "/v1/metricas",
        tags=["operacion"],
        dependencies=[Depends(autenticar)],
        summary="Contadores operativos y percentiles de latencia",
    )
    def metricas():
        lat = list(est["lat"])
        total = est["ok"] + est["e4"] + est["e5"]
        return {
            "solicitudes_ok": est["ok"],
            "errores_4xx": est["e4"],
            "errores_5xx": est["e5"],
            "tasa_error": (est["e4"] + est["e5"]) / total if total > 0 else 0.0,
            "interacciones_guardadas": len(est["inter"]),
            "latencia_ms": {
                "p50": percentil(lat, 50),
                "p95": percentil(lat, 95),
                "p99": percentil(lat, 99),
            },
        }

    return app


def crear_app_desde_entorno():
    """Lee la configuracion de variables de entorno (asi se configura en Docker, sin tocar el codigo)."""
    b = os.getenv("BACKEND", "local")
    backend = BackendHttp(os.environ["MODELO_URL"]) if b == "http" else BackendLocal()
    return crear_app(backend, os.environ["API_KEY"], int(os.getenv("LIMITE_POR_MINUTO", "100")))