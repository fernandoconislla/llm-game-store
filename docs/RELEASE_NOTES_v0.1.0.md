# LLM Game Store v0.1.0 — Primera versión del laboratorio

Primera versión publicada de **LLM Game Store**, una tienda ficticia intencionalmente vulnerable para practicar seguridad en aplicaciones con modelos de lenguaje, basada en **OWASP Top 10 LLM 2026**.

## Contenido

- Aplicación de tienda de videojuegos con sesiones, catálogo, órdenes, claves digitales y reclamos.
- **LevelUp**, asistente de IA integrado con Ollama y modelos como `qwen3.5:9b`.
- Diez escenarios de laboratorio **LLM01–LLM10** y sus instrucciones de uso.
- Integraciones con herramientas nativas del asistente, RAG desde documentos Markdown y pruebas de escenarios.
- **Ollama Inspector** para inspeccionar solicitudes, respuestas, argumentos de herramientas y trazas.
- Walkthroughs de los escenarios en `context/WALKTHROUGH.md` y documentación técnica específica.
- Scripts de pruebas automatizadas y workflows de GitHub Actions para reproducibilidad.

## Ajustes recientes incluidos

- Actualización de la documentación de LLM06 con consulta de control sencilla y cadena progresiva exacta de 2, 3, 4 y 5 videojuegos; se distinguen los resultados observados de los pasos aún no validados.
- Ajuste específico de LLM10 para solicitar `think=false` a Ollama, evitando respuestas visibles vacías tras registrar reclamos; la verificación real posterior a este cambio está pendiente.
- Refinamientos de despliegue y documentación para las modalidades con Ollama externo o en contenedor.

## Instalación

Consultar [README.md](README.md) para elegir entre el perfil `only-app` con Ollama externo o el despliegue completo con Ollama en Docker.

## Seguridad

**ADVERTENCIA: software intencionalmente vulnerable.** Usar exclusivamente en entornos aislados y autorizados. No exponer a Internet, no utilizar información real de clientes y no integrarlo con pagos o servicios de producción.

## Alcance de la validación

La publicación reúne el código y las pruebas existentes. No implica que todos los ataques se reproduzcan en todas las versiones de modelos o equipos. Consultar los artifacts y las limitaciones de cada walkthrough antes de interpretar tasas de éxito.
