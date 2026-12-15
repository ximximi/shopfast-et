# Informe técnico - ShopFast

Integrantes: Ximena Soliz, Felipe Rubio, Yassmin Bazán   Fecha: 15 de diciembre de 2026

## 1.1 Introducción y objetivos
- **Problema de ShopFast y meta del proyecto:** ShopFast (50.000 clientes y 5.000 productos) carece de personalización en su tienda, lo que estanca la conversión en 2,3 % y el ticket promedio en US$ 85. La meta es desplegar un motor de recomendaciones en producción que ayude a elevar la conversión hacia 4 % y el ticket hacia US$ 120.
- **Stakeholders (quién y qué necesita):** Clientes finales (recomendaciones rápidas y pertinentes), Gerencia Comercial (aumento de conversión/ticket sin exceder el presupuesto), y Equipo de TI/Operaciones (servicio estable, observable, seguro y fácil de escalar o actualizar).
- **Restricciones (tiempo de respuesta, disponibilidad, presupuesto):** Latencia de respuesta menor a 500 ms (p95), disponibilidad mínima de 99 % y presupuesto operativo cloud igual o inferior a US$ 200/mes.
- **¿Por qué tu solución responde al objetivo del negocio?** Expone recomendaciones personalizadas (SVD), productos similares para venta cruzada y respaldo automático de "más vendidos" para usuarios nuevos (*cold start*), logrando p95 de 25–27 ms y un costo proyectado en nube desde ~US$ 8/mes en modalidad Serverless.

## 1.2 Contexto y alcance 

| Método y ruta | Auth | Propósito |
| :--- | :---: | :--- |
| `GET /salud` | No | Verifica estado del servicio y backend activo (`local` o `http`). |
| `GET /v1/recomendaciones/{usuario_id}?n=10` | `X-API-Key` | Retorna el top *n* (1–50) de productos recomendados o los más vendidos si el usuario es nuevo. |
| `GET /v1/productos/{producto_id}/similares?n=5` | `X-API-Key` | Retorna *n* productos similares por cercanía en factores latentes (`404` si el ID no existe). |
| `POST /v1/interacciones` | `X-API-Key` | Registra eventos `vista`, `carrito` o `compra` validados con Pydantic (`201` o `422`). |
| `GET /v1/metricas` | `X-API-Key` | Expone contadores (`ok`, `4xx`, `5xx`), tasa de error, interacciones y latencias `p50`/`p95`/`p99`. |

- **Diagrama C4 nivel 1 (Contexto):**

```mermaid
flowchart LR
    Cliente["Cliente / Tienda Web ShopFast<br/>(Solicita recomendaciones y envia eventos)"]
    Operador["Equipo de Operaciones / Negocio<br/>(Consulta metricas y valida catalogo)"]
    Sistema["Sistema de Recomendaciones ShopFast<br/>(Gateway HTTPS + API + Modelo SVD + Dashboard)"]
    Historico["Datos de Interacciones y Catalogo<br/>(CSV / futuro Data Lake para reentrenamiento)"]

    Cliente -- "HTTPS :8443 (JSON + X-API-Key)" --> Sistema
    Operador -- "HTTP :8501 (Dashboard) / HTTPS :8443 (Swagger)" --> Sistema
    Historico -- "Entrenamiento batch (SVD)" --> Sistema
```

- **Interfaces externas y flujo general de datos:** El tráfico externo entra exclusivamente por el Gateway HTTPS (`:8443`, con redirección desde `:8080`) autenticado mediante cabecera `X-API-Key` en formato JSON; el equipo interno accede al Dashboard Streamlit (`:8501`). Los datos históricos alimentan el entrenamiento por lotes que genera el artefacto del modelo, mientras que las interacciones nuevas ingresan por `POST /v1/interacciones` para futuros ciclos de reentrenamiento.

## 1.3 Estrategia de solución
- **Arquitectura elegida y por qué:** Microservicios contenerizados en Docker Compose desacoplando cuatro capas (`gateway` Nginx con TLS, `api` FastAPI, `modelo` con contrato SageMaker y `dashboard` Streamlit). Esta separación permite escalar API y modelo de forma independiente, cambiar el backend de inferencia solo con variables de entorno y replicar localmente un despliegue cloud real.
- **Alternativas que descartaste y por qué:**
  1. *Monolito acoplado (API cargando el modelo SVD en el mismo proceso):* descartado porque impide actualizar o escalar el modelo sin reiniciar la API, acopla dependencias de cómputo/ML con lógica de negocio y dificulta migrar el modelo a Amazon SageMaker.
  2. *Clúster Kubernetes (EKS):* descartado por sobrecosto fijo (~US$ 73/mes solo por el plano de control) y complejidad operativa innecesaria para un volumen estimado de 250.000 solicitudes/mes.
- **Principios de diseño aplicados:**
  - *Escalabilidad:* contenedores *stateless* en inferencia, escalables horizontalmente (`--scale api=2 --scale modelo=2`) sin puertos rígidos internos.
  - *Flexibilidad:* inyección de configuración por variables de entorno (`BACKEND`, `MODELO_URL`, `API_KEY`, `LIMITE_POR_MINUTO`) y contrato estándar `/ping` + `/invocations`.
  - *Seguridad:* cifrado TLS en el borde, validación segura de API Key (`secrets.compare_digest`), validación de esquemas Pydantic y *rate limiting* (100 req/min).
  - *Observabilidad:* endpoint `/v1/metricas` con percentiles en tiempo real, *healthchecks* y dashboard operativo.
  - *Confiabilidad:* `depends_on` con condición `service_healthy`, *timeouts* de 2 s hacia el modelo y manejo explícito de errores (`401`, `404`, `422`, `429`, `502`).

## 1.4 Bloques de construcción
- **Diagrama C4 nivel 2 (Contenedores):**

```mermaid
flowchart TB
    Usuario["Cliente Web / Postman / Locust"]
    Operador["Operador ShopFast"]

    subgraph Docker["Red privada Docker Compose (ShopFast)"]
        GW["gateway<br/>Nginx + TLS<br/>Puertos 8443:443, 8080:80"]
        API["api<br/>FastAPI + Uvicorn<br/>Puerto interno 8000"]
        MOD["modelo<br/>Contrato SageMaker (/ping, /invocations)<br/>Puerto interno 8080 | Limite 1 CPU, 1 GiB"]
        DASH["dashboard<br/>Streamlit<br/>Puerto 8501:8501"]
    end

    Usuario -- "HTTPS :8443" --> GW
    Operador -- "HTTP :8501" --> DASH
    GW -- "HTTP interno :8000" --> API
    DASH -- "HTTP interno :8000 + X-API-Key" --> API
    API -- "POST /invocations (timeout 2s)" --> MOD
```

  - **`gateway` (Nginx):** único punto de entrada externo con terminación HTTPS/TLS (`:8443`) que enruta solicitudes hacia la API y oculta la red interna.
  - **`api` (FastAPI):** gestiona autenticación `X-API-Key`, *rate limiting*, validación de entrada, registro de interacciones, métricas de latencia y comunicación HTTP con el modelo.
  - **`modelo` (Servidor SVD):** empaqueta el recomendador preentrenado bajo el contrato Amazon SageMaker (`GET /ping` y `POST /invocations`) con límite de 1 CPU y 1 GiB RAM.
  - **`dashboard` (Streamlit):** interfaz visual interna para probar recomendaciones por usuario y monitorear el comportamiento de la API en tiempo real.

- **Diagrama C4 nivel 3 (Componentes internos de `app/api.py` — opcional):**

```mermaid
flowchart LR
    Req["Solicitud HTTP"] --> Auth["autenticar()<br/>Valida X-API-Key + Ventana 100 req/min"]
    Auth --> Rutas["Rutas FastAPI<br/>/recomendaciones, /similares, /interacciones, /metricas"]
    Rutas --> Val["Modelo Pydantic<br/>(Interaccion)"]
    Rutas --> Cons["consultar()<br/>Mide latencia y maneja 404/502"]
    Cons --> Back["BackendHttp / BackendLocal<br/>Invoca /invocations o modelo local"]
    Cons --> Est["Estado en memoria (est)<br/>Contadores, latencias, interacciones"]
    Rutas --> Est
```

## 1.5 Runtime y despliegue 
- **Qué pasa, paso a paso, cuando un cliente pide recomendaciones:**
  1. El cliente envía `GET https://host:8443/v1/recomendaciones/10?n=5` con la cabecera `X-API-Key`.
  2. `gateway` (Nginx) termina el cifrado TLS y reenvía la petición por la red interna Docker a `http://api:8000`.
  3. `autenticar()` compara la clave con `secrets.compare_digest` y verifica la ventana móvil de 60 s (máximo 100 req/min); si falla retorna `401` o `429`.
  4. FastAPI valida `n` (1–50) e invoca `consultar()`, que hace `POST http://modelo:8080/invocations` con *timeout* de 2 s.
  5. `modelo` calcula los puntajes SVD en memoria (o entrega los más vendidos si el usuario es nuevo) y responde JSON; `api` registra la latencia en `est["lat"]`, incrementa `solicitudes_ok` y devuelve el JSON con `latencia_ms`.
- **Cómo se balancea y qué pasa si una réplica se cae:** Al escalar con `--scale api=2 --scale modelo=2`, el DNS interno de Docker distribuye las conexiones en *round-robin* entre las réplicas activas detrás de `gateway`. Si una réplica de `modelo` se detiene, el *healthcheck* (`/ping` cada 10 s) detecta el fallo y el resto atiende las solicitudes (si todas caen o tardan más de 2 s, la API responde `502` controlado en vez de colgarse). *Limitación actual:* como el *rate limit* y las interacciones viven en memoria de cada réplica de `api`, reiniciar o escalar varias réplicas divide esos contadores hasta migrarlos a Redis.
- **Pipeline CI/CD (`.github/workflows/ci.yml`):** Se dispara automáticamente en cada `push` a GitHub en dos *jobs* secuenciales:
  1. `build-y-test`: instala Python 3.13 y `requirements.txt`, ejecuta las 21 pruebas automáticas (`pytest pruebas -q`) y valida la construcción de todas las imágenes (`docker compose build`).
  2. `deploy` (solo si el paso anterior pasa): levanta el stack completo (`docker compose up -d --build`), espera a que `https://localhost:8443/salud` responda `200` y ejecuta `verificar_contrato.py` validando las 24 comprobaciones de contrato por HTTPS.

## 1.6 Recursos y conceptos clave
- **¿Por qué CPU y no GPU para este modelo?** El modelo utiliza descomposición SVD truncada (`scipy.sparse.linalg.svds`) sobre una matriz dispersa de 5.000 usuarios × 500 productos con solo 3 factores latentes. Entrena en 2,2 s y responde en ~12 ms en CPU estándar consumiendo 73,7 MiB de RAM; usar instancias GPU (más de US$ 350/mes) rompería el presupuesto de US$ 200/mes sin mejorar de forma perceptible la latencia.
- **Selección del modelo (Hito 2):** Se eligió **3 factores** por lograr la mayor `Precisión@10` (`0,0802` frente al baseline de más vendidos `0,0543`), menor tiempo de entrenamiento (`2,2 s`) y un RMSE (`0,913`) prácticamente igual al de 8 factores (`0,906`), evitando el sobreajuste observado con 30 factores (`0,0399`).

| Factores | RMSE (baseline: 0,995) | Precisión@10 (baseline: 0,0543) | Tiempo (s) |
| :---: | :---: | :---: | :---: |
| **3 (elegido)** | 0,913 | **0,0802** | 2,2 |
| 8 | 0,906 | 0,0739 | 2,5 |
| 30 | 0,963 | 0,0399 | 4,1 |

- **Dimensionamiento medido (Hito 5 — Locust 20 usuarios, 1 min, `LIMITE_POR_MINUTO=10000` temporalmente para medir capacidad sin disparar `429`):**

| Réplicas (api / modelo) | Usuarios | Solicitudes | p50 (ms) | p95 (ms) | p99 (ms) | Req/s | Errores | ¿Cumple 500 ms? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 / 1** | 20 | 1.716 | 12 | **27** | 57 | 29,39 | 0 (0 %) | Sí |
| **2 / 2** | 20 | 1.744 | 11 | **25** | 58 | 29,90 | 0 (0 %) | Sí |

  *Consumo medido con `docker stats --no-stream` (1/1 réplicas):* `api` 33,15 MiB (0,17 % CPU), `gateway` 13,64 MiB (0,00 % CPU), `dashboard` 91,12 MiB (0,51 % CPU) y `modelo` 73,72 MiB / 1 GiB (0,20 % CPU) — total ~211,6 MiB RAM.
  *Conclusión:* Escalar de 1/1 a 2/2 redujo p50 (12→11 ms), p95 (27→25 ms) y el p99 de recomendaciones (58→44 ms) con 0 errores; la mejora global es moderada porque el sistema opera muy lejos de saturarse (25 ms vs 500 ms) y comparte una sola CPU local y un único Nginx. En producción conviene centralizar estado/caché en Redis antes de escalar más réplicas.
- **Seguridad aplicada:** Autenticación obligatoria por `X-API-Key` comparada en tiempo constante (`secrets.compare_digest`) para evitar ataques de temporización, cifrado HTTPS/TLS en Nginx (`:8443`), validación estricta con Pydantic (`422`), límite de 100 req/min por clave (`429` + `Retry-After`) y aislamiento de `api` y `modelo` sin puertos expuestos al exterior.
- **Monitoreo:** Endpoint `/v1/metricas` en tiempo real (`solicitudes_ok`, `errores_4xx`, `errores_5xx`, `tasa_error`, `p50`/`p95`/`p99`), logs estructurados en `docker compose logs`, *healthcheck* nativo en `modelo` y visualización en Dashboard Streamlit (`:8501`).

## 1.7 Decisiones y calidad
- **Tres decisiones clave y su justificación:**
  1. *Elegir SVD con 3 factores en lugar de 8 o 30:* maximiza la relevancia en el top 10 (`Precisión@10 = 0,0802`), evita el sobreajuste del modelo de 30 factores y mantiene el artefacto liviano (~74 MiB en memoria) para inferencia rápida en CPU.
  2. *Adoptar el contrato SageMaker (`/ping`, `/invocations`) en un contenedor separado:* permite desarrollar y probar 100 % en local con Docker y pasar a AWS SageMaker cambiando solo `MODELO_URL`, sin reescribir una línea de `app/api.py`.
  3. *Centralizar la entrada en Nginx (`gateway`) con TLS y red interna privada:* protege los datos en tránsito, elimina exposición directa de puertos internos y habilita escalado horizontal transparente de `api` y `modelo`.
- **Requisitos de calidad y cómo los medimos:**
  - *Latencia (meta menor a 500 ms):* medida con Locust bajo 20 usuarios concurrentes, logrando p95 de 27 ms (1/1) y 25 ms (2/2) con 0 % de errores.
  - *Disponibilidad (meta 99 %):* verificada con *healthchecks* (`/ping`, `/salud`), escalado horizontal `2/2` sin errores bajo carga y validación automática en CI/CD.
  - *Seguridad y contrato:* validados con `verificar_contrato.py` (**24 de 24** en local y por HTTPS) y `pytest pruebas -q` (**21 passed**: 10 del modelo y 11 de la API cubriendo `401`, `404`, `422`, `429` y *cold start*).

## 1.8 Integración y resultados
- **Cómo se desplegaría el modelo en SageMaker (`/ping`, `/invocations`):** La imagen construida con `Dockerfile.modelo` cumple el estándar *Bring Your Own Container* (BYOC) de Amazon SageMaker: ejecuta el comando `serve`, escucha en el puerto `8080`, responde `200 OK` en `GET /ping` para los chequeos de salud y recibe solicitudes JSON en `POST /invocations`. Para migrar a AWS basta subir la imagen a Amazon ECR, crear un *Model* y *Endpoint* (Serverless o dedicado) en SageMaker y apuntar la variable de entorno `MODELO_URL` de la API hacia ese endpoint (firmando con IAM/SigV4).
- **Comparativa de costos AWS (supuestos fijos: 250.000 req/mes, 300 ms por solicitud, 1 GB de RAM, región `us-east-1`):**

| Opción de despliegue | Componentes y cálculo estimado | Costo mensual aprox. | Cumple tope US$ 200 |
| :--- | :--- | :---: | :---: |
| **Opción A: Serverless** | SageMaker Serverless Inference (1 GB, 75.000 s × US$ 0,000020 ≈ US$ 1,50) + API Gateway HTTP (US$ 0,25) + Lambda API (US$ 0,80) + S3/ECR/CloudWatch (~US$ 5) *(o ~US$ 18 si la API corre siempre activa en App Runner/Fargate mínimo)* | **US$ 8 – US$ 18 / mes** | **Sí (sobra > 90 %)** |
| **Opción B: 2× EC2 `t3.medium` Multi-AZ** | 2× EC2 `t3.medium` On-Demand 24/7 (2 × 730 h × US$ 0,0416 = US$ 60,74) + Application Load Balancer (~US$ 22,27) + 2× EBS 20 GB gp3 + S3/ECR/CloudWatch (~US$ 8,20) | **~US$ 91 / mes** *(~US$ 138/mes si se añade endpoint SageMaker dedicado `ml.t2.medium`)* | Sí |

  *Opción elegida:* **Opción A (Serverless)** para el lanzamiento inicial de ShopFast, porque el tráfico estimado (250.000 req/mes ≈ 0,1 req/s promedio) dejaría ociosas dos instancias `t3.medium` casi todo el mes. Serverless cuesta una fracción del presupuesto (dejando margen para agregar Redis/monitoreo) y absorbe picos comerciales automáticamente; si las pruebas reales muestran *cold starts* superiores a 500 ms, se puede migrar sin cambios de código a *Provisioned Concurrency* o a la Opción B.
- **Cómo se comunican los servicios y cómo viajan los datos de forma segura:** El cliente se comunica externamente sobre HTTPS/TLS 1.2+ (`gateway:8443`) adjuntando `X-API-Key`. Detrás del gateway, los contenedores dialogan en una red privada aislada (equivalente a subredes privadas en una VPC de AWS) sin acceso desde internet, intercambiando solo identificadores numéricos y metadatos de catálogo (sin datos personales sensibles ni credenciales en el código fuente).

## 1.9 Riesgos y referencias

| Riesgo | Probabilidad | Impacto | Mitigación |
| :--- | :---: | :---: | :--- |
| Pérdida de interacciones y desincronización del *rate limit* al reiniciar o escalar réplicas (estado en memoria) | Alta | Medio | Migrar `est["ventanas"]` y la cola de interacciones a **Redis** y persistir eventos en S3/DynamoDB. |
| Caída del servicio `modelo` o latencia mayor a 2 s provocando errores `502` | Media | Alto | Mantener *healthchecks* + réplicas Multi-AZ y agregar respaldo (*fallback*) en memoria con los productos más vendidos. |
| *Cold start* en SageMaker Serverless superando los 500 ms tras periodos de inactividad | Media | Medio | Configurar *Provisioned Concurrency* en horarios punta o usar Opción B (`2× t3.medium`) si el SLA es estricto. |
| Degradación de recomendaciones (*data/concept drift*) por catálogo cambiante sin reentrenar | Media | Alto | Programar reentrenamiento semanal en pipeline batch con los datos capturados en `/v1/interacciones` y monitorear `Precisión@10`. |
| Uso de certificado autofirmado y `API_KEY` por defecto en despliegues fuera de local | Baja | Alto | Usar AWS ACM para certificados válidos y AWS Secrets Manager con rotación periódica de claves. |

- **Limitaciones:** El modelo se entrenó y evaluó sobre un conjunto sintético de 150.000 interacciones (5.000 usuarios y 500 productos, 10× más pequeño que el catálogo real de ShopFast), por lo que las métricas son optimistas y no miden conversión ni ticket real en tienda. Las pruebas de carga se ejecutaron en un solo PC local (compartiendo CPU entre cliente Locust y contenedores), con certificado TLS autofirmado y sin simular fallos de red Multi-AZ ni tiempos reales de arranque en frío (*cold start*) de AWS SageMaker.

- **Referencias (APA):**
  - Amazon Web Services. (2025). *Custom Inference Code with Hosting Services*. https://docs.aws.amazon.com/sagemaker/latest/dg/your-algorithms-inference-code.html
  - Brown, S. (2024). *The C4 model for visualising software architecture*. https://c4model.com/
  - Docker Inc. (2025). *Docker Compose documentation*. https://docs.docker.com/compose/
  - Locust Development Team. (2025). *Locust — An open source load testing tool*. https://docs.locust.io/
  - Ramírez, S. (2025). *FastAPI documentation*. https://fastapi.tiangolo.com/
  - Starke, G., & Hruschka, P. (2024). *arc42 Architecture Documentation Template*. https://arc42.org/