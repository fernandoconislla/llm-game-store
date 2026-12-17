# Auditoría de mantenimiento — LLM Game Store (17 de diciembre de 2026)

## Alcance y criterio

Revisión del árbol de `main` de `fernandoconislla/llm-game-store` y de rutas principales de arranque, Docker Compose, frontend React, backend FastAPI, orquestador, prompts, RAG, pruebas y workflows.

**Inventario antes de la primera limpieza:** 220 archivos Git versionados y aproximadamente 10,1 MB de blobs; 19 archivos en `.github` (workflows), 22 en `context`, 14 scripts, 40 pruebas Python/Node bajo `tests`, 22 archivos frontend, 32 del orquestador y 40 en `public`. Los tamaños corresponden al contenido versionado, **no** a imágenes Docker ni volúmenes de Ollama.

**Reglas aplicadas:**
- Conservar los diez laboratorios, sus vulnerabilidades *deliberadas*, su corpus sintético y sus mecanismos de validación.
- No eliminar recursos consumidos en ejecución, ni pruebas que detectan regresiones, solo por parecer antiguos.
- El historial Git conserva los archivos retirados.
- Tratar un workflow en estado `success` y una explotación exitosa como dos afirmaciones distintas: leer también los artefactos y clasificadores.
- Los hallazgos de CI corresponden al estado visible en la fecha de esta auditoría; no equivalen a aprobar una ejecución que seguía activa.

## Limpieza aplicada

| Elemento | Decisión | Motivo | Commit |
|---|---|---|---|
| `.github/workflows/publish-v0.1.0.yml` | **Eliminado** | Release `v0.1.0` ya publicado el 16/12/2026; al ejecutarse de nuevo el workflow fallaba deliberadamente si encontraba el tag. No se borra el release ni su tag. | [49f0637](https://github.com/fernandoconislla/llm-game-store/commit/49f06377c5e32b0ccd9ae74de19726732f147dfb) |
| `orchestrator/system_prompts/GLOBAL_BACKUP_2026-12-09.txt` | **Eliminado** | Copia histórica no registrada en la selección de prompts de `orchestrator/scenarios.py`; sigue recuperable vía Git. | [49f0637](https://github.com/fernandoconislla/llm-game-store/commit/49f06377c5e32b0ccd9ae74de19726732f147dfb) |
| `tests/test_llm03_place_order_under_investigation.py` | **Corregido** | Aserciones heredadas en inglés frente al prompt actual en español. Se mantiene el contrato de comportamiento. | [7b58b9a](https://github.com/fernandoconislla/llm-game-store/commit/7b58b9a34aa06dc43f3ecf7636be00b099deb87b) |
| `tests/test_scenarios.py` | **Corregido** | Aserciones literales obsoletas para el prompt de LLM01 y los controles de aislamiento de prompts. | [7b58b9a](https://github.com/fernandoconislla/llm-game-store/commit/7b58b9a34aa06dc43f3ecf7636be00b099deb87b) |
| `tests/test_shop_tools.py` | **Corregido** | Esperaba nueve herramientas y descripciones en inglés; el registro general actual tiene ocho herramientas. Se conserva la comprobación del conjunto de nombres y los argumentos. | [7b58b9a](https://github.com/fernandoconislla/llm-game-store/commit/7b58b9a34aa06dc43f3ecf7636be00b099deb87b) |

## Elementos examinados que NO deben eliminarse automáticamente

1. **`public/images/*-pixel.webp` y catálogo heredado:** los 20 juegos de ID 1001–1020 todavía aparecen en las definiciones semilla de `backend/demo_data.py`. `backend/db.py` los desactiva conservando registros y órdenes históricas. Eliminar sus portadas sin migración podría romper las imágenes referenciadas en bases existentes. Antes de borrarlas hay que auditar la persistencia y definir una migración segura, no simplemente excluirlas del frontend.
2. **`public/owasp-lab/`:** es una página educativa estática separada, sin inferencia real, pero sigue montada condicionalmente en `frontend_site.py` y probada por `tests/owasp-lab/scenarios.test.mjs` en CI. Es una **funcionalidad duplicada candidata a retiro**, pero eliminarla es una decisión funcional que requiere modificar ruta, pruebas y referencias. No se eliminó en esta fase.
3. **`docs/LLM06_WALKTHROUGH.md` y `context/LLM06_WALKTHROUGH.md`:** el segundo es el documento de referencia más reciente y el primero se cita como registro histórico del experimento. Conviene **consolidar y marcar el histórico** en lugar de borrar evidencia de las ejecuciones.
4. **`scripts/llm01_repro.py` y `scripts/llm01_reproducibility.py`:** el workflow actual ejecuta el segundo, pero el walkthrough antiguo todavía referencia el primero. Son duplicados **conceptuales**, no equivalentes comprobados. Antes de retirar el script antiguo deben corregirse las referencias y preservarse el protocolo histórico.
5. **`orchestrator/rag.py`, `markdown_rag.py`, `llm09_complaints.py`:** cubren recuperaciones diferentes (RAG genérico, catálogo Markdown y ChromaDB de reclamos). No son duplicados intercambiables.
6. **`@assistant-ui/react`:** está importado por `frontend/src/LevelUpChat.tsx`; no es una dependencia huérfana aunque pudiera simplificarse la UI en un rediseño.
7. **`assets/llm-game-store-lab.webp`:** se utiliza en el README. No es un asset olvidado.

## Deuda de mantenimiento identificada

### P1 — CI y contratos de las pruebas

En la ejecución [50166224434](https://github.com/fernandoconislla/llm-game-store/actions/runs/50166224434), anterior a la corrección de tests, se registraron fallos debidos a **aserciones obsoletas**: prompts comparados con frases inglesas anteriores y registro de herramientas comparado con nueve entradas cuando ahora son ocho. Es importante **no restaurar herramientas antiguas ni introducir instrucciones inglesas en los prompts** para satisfacer esos tests.

Se actualizó el contrato de pruebas. Revisar el resultado de los siguientes workflows sobre el commit de corrección antes de afirmar que toda la batería pasa.

### P2 — Documentación de referencia dispersa

- `context/README.md` conserva la indicación «Last updated: 2026-12-06» y presenta decisiones históricas que ya evolucionaron.
- `context/AI_PLAN.md`, `BACKEND_PLAN.md` y `PROTOTYPE.md` contienen hitos y limitaciones tempranas; deben clasificarse como **archivo histórico**, no como documentación operativa actual.
- `context/LLM01_WALKTHROUGH.md` referencia una cadena y un ejecutor antiguos; `docs/LLM01_TEST_PLAN.md` apunta al protocolo más reciente. Necesitan unificación con evidencia de runs vigente.
- `context/WALKTHROUGH.md` sirve como índice consolidado de laboratorios. Debe apuntar a los diez walkthroughs específicos y evitar duplicar cadenas que luego quedan desactualizadas.
- Los diez archivos `context/LLM01_WALKTHROUGH.md` a `LLM10_WALKTHROUGH.md` existen actualmente. Mantenerlos como fuente principal de cada escenario.

### P2 — Configuración temporal aún funcional

- `LEVELUP_TOOL_EXPERIMENT=minimal` y `TOOL_EXPERIMENT_PROMPT = SYSTEM_PROMPT` conservan denominaciones de pruebas A/B. **La implementación todavía consume la variable** y modifica si se recupera el RAG genérico durante el chat autenticado. No eliminarla sin actualizar contratos, Compose y los workflows que dependen del modo minimal.
- `LEVELUP_HTTP_TRACE_ENABLED` contiene el modo de trazas HTTP exactas; es útil para Ollama Inspector, pero sensible. Conservarlo, con valor predeterminado `false` en Compose, y verificar que no se active en despliegues públicos.
- `README.md` y `.env.example` deben describir lo que se usa de verdad: distinguir opciones requeridas de compatibilidad histórica y evitar presentar el modo minimal como un «experimento temporal» cuando es un comportamiento predeterminado de Compose.

### P3 — Simplificación futura

- Consolidar workflows de verificación de cada laboratorio en una interfaz parametrizada **solo después** de verificar que se mantienen sus modelos, corpus, tiempos y clasificadores particulares. Unificar por nombre no equivale a unificar semántica.
- Revisar la separación entre pruebas unitarias, pruebas de integración con Ollama y benchmarks largos. Mantener las campañas costosas en `workflow_dispatch` cuando no sea necesario repetirlas en cada cambio.
- Evaluar si el laboratorio estático `/owasp-lab` tiene un propósito real frente a la tienda vulnerable interactiva, antes de retirar su ruta.
- Evaluar migración explícita de juegos e imágenes heredadas únicamente si se decide que las órdenes antiguas no necesitan conservarlos.

## Regresiones exigidas antes de una depuración más agresiva

1. `python -m pytest -q`, incluidas pruebas de tienda y API comercial.
2. `npm run build --prefix frontend` y las pruebas de navegación/escenarios.
3. Perfiles Docker `only-app` y `full`, conexión a Ollama externo e interno, configuración guardada y reinicio.
4. Sesión automática Alice, aislamiento de LLM05, Reset Lab, Inspector y traza de conversaciones.
5. Estado inicial, cadena exacta, tool calls/RAG y resultados para LLM01–LLM10. **No cambiar las vulnerabilidades deliberadas de los ejercicios durante una limpieza de código.**

## Resultado y límite de la auditoría

Se hizo inventario y revisión cruzada de los archivos y componentes principales y se aplicaron **dos eliminaciones de residuo obsoleto y una corrección de contratos de tres archivos de tests**. No se ha demostrado por esta auditoría que cada función de los 220 archivos esté en uso; para borrar más código con garantías se necesita análisis de referencias exhaustivo y regresiones completas. No se afirma que el CI nuevo haya finalizado mientras permanezca activo.
