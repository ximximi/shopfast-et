# Informe técnico · ShopFast

Integrantes: ____________________   Fecha: __________

Escribe de 2 a 6 líneas por punto. Claro y corto vale más que largo y vago. Entre paréntesis está el indicador que se evalúa.

## 1.1 Introducción y objetivos (IE1, IE2)
- Problema de ShopFast y meta del proyecto:
- Stakeholders (quién y qué necesita):
- Restricciones (tiempo de respuesta, disponibilidad, presupuesto):
- ¿Por qué tu solución responde al objetivo del negocio?

## 1.2 Contexto y alcance (IE9, IE21)
*(Aquí va tu API REST: lista las 5 rutas y para qué sirve cada una.)*
- **Diagrama C4 nivel 1** (usuarios y sistemas externos):
- Interfaces externas y flujo general de datos:

## 1.3 Estrategia de solución (IE11, IE2)
- Arquitectura elegida y por qué:
- Alternativas que descartaste (mínimo 1) y por qué:
- Principios de diseño aplicados (escalabilidad, flexibilidad, seguridad, observabilidad, confiabilidad):

## 1.4 Bloques de construcción (IE9)
- **C4 nivel 2** (contenedores): dibuja los 4 de tu `docker-compose.yml` y explica en una línea qué hace cada uno
- *(Opcional, puntos extra)* **C4 nivel 3** (componentes de la API):

## 1.5 Runtime y despliegue (IE17, IE13, IE7)
- Qué pasa, paso a paso, cuando un cliente pide recomendaciones:
- Cómo se balancea y qué pasa si una réplica se cae:
- Pipeline CI/CD: qué hace cada etapa:

## 1.6 Recursos y conceptos clave (IE4, IE9, IE15)
- ¿Por qué CPU y no GPU para este modelo?
- Dimensionamiento medido (tabla del Hito 5) y conclusión:
- Seguridad aplicada (clave de API, HTTPS, límite de solicitudes):
- Monitoreo (métricas, logs, dashboard):

## 1.7 Decisiones y calidad (IE11, IE2)
- Tres decisiones clave y su justificación:
- Requisitos de calidad y cómo los mediste (latencia, disponibilidad, seguridad):

## 1.8 Integración y resultados (IE19, IE21)
- Cómo se desplegaría el modelo en SageMaker (`/ping`, `/invocations`):
- Tabla de costos de las dos opciones (con los supuestos fijos del Hito 7) y cuál eliges:
- Cómo se comunican los servicios y cómo viajan los datos de forma segura:

## 1.9 Riesgos y referencias (IE23)
| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| | | | |
| | | | |
| | | | |

Limitaciones honestas (datos inventados, métricas optimistas, qué **no** pudiste probar):

Referencias (APA):
