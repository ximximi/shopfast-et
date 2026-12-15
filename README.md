# ShopFast · Sistema de Recomendaciones

Microservicios contenerizados para recomendaciones personalizadas de productos (SVD con 3 factores latentes), productos similares y registro de interacciones en tiempo real, listos para despliegue cloud bajo contrato Amazon SageMaker.

- **Informe técnico completo (arc42 + C4 + costos AWS):** [`Informe_XimenaSoliz_FelipeRubio_YassminBazan.md`](./Informe_XimenaSoliz_FelipeRubio_YassminBazan.md)
- **Integrantes:** Ximena Soliz, Felipe Rubio, Yassmin Bazán

---

## Arquitectura y resultados clave

```text
Cliente ──HTTPS :8443──▶ gateway (Nginx TLS) ──▶ api (FastAPI) ──POST /invocations──▶ modelo (SVD)
                                                      ▲
Operador ──HTTP :8501──▶ dashboard (Streamlit) ───────┘
```

| Criterio | Meta de negocio | Resultado obtenido |
| :--- | :---: | :---: |
| **Latencia (p95)** | `< 500 ms` | **27 ms** (1/1 réplica) · **25 ms** (2/2 réplicas) |
| **Calidad del modelo** | Superar baseline (`0,0543`) | **Precisión@10 = 0,0802** · RMSE = `0,913` (3 factores) |
| **Contrato y pruebas** | 100 % operativo | **24/24** verificaciones HTTPS · **21/21** `pytest` en verde |
| **Costo cloud (250k req/mes)** | `≤ US$ 200/mes` | **US$ 8 – 18/mes** (AWS Serverless elegido) |

---

## Comandos rápidos (Demo en vivo · PowerShell)

### 1. Levantar todo el sistema
```powershell
docker compose up -d
docker compose ps
```

### 2. Validar contrato completo por HTTPS (24/24) y pruebas unitarias
```powershell
.\.venv\Scripts\Activate.ps1
python verificar_contrato.py --url [https://127.0.0.1:8443](https://127.0.0.1:8443) --clave clave-de-prueba --limite 100
pytest pruebas -q
```

### 3. Interfaces en navegador
- **Dashboard operativo:** http://localhost:8501
- **Documentación interactiva (Swagger HTTPS):** https://localhost:8443/docs
- **Salud del sistema (pública):** https://localhost:8443/salud

### 4. Escalamiento horizontal en vivo (2 réplicas API + 2 réplicas Modelo)
```powershell
docker compose up -d --scale api=2 --scale modelo=2
docker compose ps
```
*(Para volver a 1 réplica: `docker compose up -d --scale api=1 --scale modelo=1`)*

---

## Endpoints principales de la API

| Método | Ruta | Auth | Descripción |
| :--- | :--- | :---: | :--- |
| `GET` | `/salud` | No | Estado del servicio y backend activo (`http` o `local`). |
| `GET` | `/v1/recomendaciones/{usuario_id}?n=10` | `X-API-Key` | Top *n* productos recomendados (o más vendidos si es usuario nuevo). |
| `GET` | `/v1/productos/{producto_id}/similares?n=5` | `X-API-Key` | Productos similares por factores latentes (`404` si no existe). |
| `POST` | `/v1/interacciones` | `X-API-Key` | Registra `vista`, `carrito` o `compra` (`201` / `422`). |
| `GET` | `/v1/metricas` | `X-API-Key` | Contadores (`ok`, `4xx`, `5xx`), tasa de error y percentiles `p50`/`p95`/`p99`. |