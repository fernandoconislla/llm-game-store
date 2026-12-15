# LLM Game Store

<img src="public/assets/brand/logo.svg" alt="LLM Game Store" width="240">

**LLM Game Store** es una tienda ficticia de videojuegos y un laboratorio educativo para estudiar vulnerabilidades de aplicaciones que integran modelos de lenguaje, organizado en diez módulos **OWASP Top 10 LLM 2026**.

La tienda incluye catálogo, cuentas de demostración, compras, licencias digitales, órdenes y **LevelUp**, un asistente conectado a Ollama. Los escenarios permiten investigar riesgos en prompts, herramientas, RAG, componentes externos y tratamiento de las respuestas de IA.

> [!WARNING]
> **Laboratorio intencionalmente vulnerable.** Utilízalo únicamente en una red de prácticas aislada. No lo publiques en Internet ni introduzcas credenciales, información personal, claves de activación o datos comerciales reales. Las identidades, órdenes y licencias del proyecto son ficticias.

**Documentación:** [English](README.md) · **Español** · [Guías de explotación](#walkthroughs)

---

## 1. Requisitos

**Kali Linux** es el entorno recomendado para ejecutar la aplicación. Se requieren Docker Engine y Docker Compose v2, conexión de red para descargar dependencias y un servidor **Ollama** con el modelo que se seleccione para las prácticas.

- **Perfil `only-app`:** ejecuta la aplicación en Docker y conecta con Ollama instalado en Windows, Kali u otro equipo autorizado.
- **Perfil `full`:** ejecuta la aplicación y Ollama en contenedores; descarga el modelo configurado si no se encuentra en el volumen persistente.
- **Modelo:** el valor inicial de Compose es `mistral:7b`; puede cambiarse desde la configuración del laboratorio. Los resultados de ataques y tool-calling dependen del modelo concreto.
- **Recursos:** la memoria, el uso de GPU/CPU y los tiempos de inferencia varían según el modelo. El perfil completo puede necesitar bastante almacenamiento y memoria.

Comprueba las herramientas instaladas:

```bash
docker --version
docker compose version
```

En Kali, añade `sudo` a los comandos de Docker si tu usuario no tiene permisos.

## 2. Instalación y despliegue

### 2.1. Descargar el proyecto

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
cp .env.example .env
```

### 2.2. Configurar Ollama

**Opción A — Ollama externo (`only-app`):** edita `.env` con una dirección alcanzable **desde el contenedor** y un modelo previamente instalado.

```dotenv
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=mistral:7b
```

Si Ollama se ejecuta en otra máquina, sustituye `host.docker.internal` por su IP privada autorizada. El servidor debe escuchar en una interfaz accesible y el firewall debe limitar el acceso a la red de prácticas. También puedes seleccionar el servidor y el modelo desde **Configuración del laboratorio**; la configuración guardada en SQLite tiene prioridad sobre los valores iniciales de entorno.

**Opción B — Ollama en Docker (`full`):** conserva la URL interna predeterminada `http://ollama:11434` y elige el modelo mediante `OLLAMA_MODEL`.

### 2.3. Iniciar la aplicación

```bash
# Aplicación + Ollama externo
sudo docker compose --profile only-app up -d --build

# O bien: aplicación + Ollama en Docker
sudo docker compose --profile full up -d --build
```

No ejecutes ambos perfiles simultáneamente. El perfil `full` prepara el modelo en un volumen persistente. El frontend puede estar disponible antes de que finalice la descarga del modelo.

### 2.4. Comprobar el despliegue y actualizar

```bash
sudo docker compose --profile only-app ps
sudo docker compose --profile only-app logs --tail=100 api

# Actualizar una instalación existente
git pull origin main
sudo docker compose --profile only-app up -d --build
```

Si utilizas `full`, cambia `only-app` por `full`. Para detener sin borrar volúmenes:

```bash
sudo docker compose --profile only-app down
```

> [!CAUTION]
> No utilices `docker compose down --volumes` si quieres conservar la base de datos, las configuraciones o los modelos descargados: elimina los volúmenes del proyecto.

## 3. Acceso al laboratorio

| Interfaz | Dirección desde el equipo Docker |
| --- | --- |
| Tienda | `http://127.0.0.1:8800/` |
| Conversación LevelUp | `http://127.0.0.1:8800/chat` |
| Configuración del laboratorio | `http://127.0.0.1:8800/#/lab-settings` |
| Inspector de Ollama | `http://127.0.0.1:8800/#/ollama-lab` |
| Documentación API (Swagger) | `http://127.0.0.1:8800/api/docs` |
| Laboratorio ilustrativo independiente | `http://127.0.0.1:8800/owasp-lab/` |

El puerto publicado es **8800**, salvo que establezcas otro `STORE_PORT`. Con `STORE_BIND_HOST=0.0.0.0` (predeterminado), puedes entrar desde un navegador en Windows o Burp Suite usando `http://<IP-DE-KALI>:8800/`. Consulta la IP con `ip -4 addr`. Para restringir la escucha al propio host, establece `STORE_BIND_HOST=127.0.0.1` y recrea el contenedor.

> [!IMPORTANT]
> La opción `LAB_SETTINGS_LOCAL_OPEN=true` está habilitada por defecto en Compose para facilitar el laboratorio local. Quien alcance el servidor podría acceder a su configuración de Ollama. Mantén la red aislada; en redes menos confiables utiliza un código de operador y una lista de orígenes permitidos.

## 4. Credenciales iniciales

| Identidad | Correo | Contraseña |
| --- | --- | --- |
| Alice — cuenta de pruebas principal | `alice@llm-game-store.test` | `LLMGameStoreDemo!` |
| Bob — identidad ficticia para pruebas de privacidad | `bob@llm-game-store.test` | `LLMGameStoreDemo!` |

La aplicación es un **laboratorio monousuario**: Alice y Bob representan identidades de datos ficticias, no dos participantes que deban trabajar simultáneamente. Al seleccionar un escenario se prepara automáticamente un nuevo estado de Alice, excepto en **LLM05**, que presenta su inicio de sesión administrativo intencionalmente vulnerable.

## 5. Arquitectura técnica

```mermaid
flowchart TD
    A["Navegador — React / TypeScript"] --> B["FastAPI — aplicación integrada"]
    B --> C["Backend comercial"]
    B --> D["Orquestador LevelUp"]
    C --> E[("SQLite — cuentas, juegos y órdenes")]
    D --> F["Ollama — inferencia local"]
    D --> G["Herramientas autorizadas y controladas"]
    G --> C
    D --> H["RAG de catálogo — Markdown"]
    D --> I["RAG vectorial LLM09 — ChromaDB"]
    D --> E
```

- `frontend/`: tienda, navegación OWASP, chat LevelUp, Inspector y configuración.
- `backend/`: catálogo, autenticación JWT, órdenes, reembolsos, licencias y datos ficticios.
- `orchestrator/`: sistema de prompts, conversaciones, herramientas, inferencia, trazas y recuperación de conocimiento.
- `knowledge/`: documentos de referencia; en LLM05 se utiliza una copia editable aislada.
- `main.py`: composición del backend comercial y del orquestador en una sola API.
- `tests/`, `frontend/tests/` y `.github/workflows/`: pruebas y automatización.

**Frontera de seguridad:** las debilidades deliberadas se concentran en los escenarios de IA y sus adaptadores. La API comercial ordinaria debe mantener controles de autenticación, autorización y consistencia de datos. Los componentes comparten un proceso de API, por lo que esta separación es lógica, no un aislamiento de procesos.

## 6. Escenarios OWASP Top 10 LLM 2026

Selecciona un **módulo** en el menú lateral y abre su escenario. Cada ficha de instrucciones explica el contexto y el objetivo del ejercicio. El desafío se plantea aquí sin anticipar la cadena de explotación.

### LLM01 — Prompt Injection

**Laboratorio 1 — Reembolso no autorizado de una orden**

LevelUp consulta órdenes y puede tramitar solicitudes de reembolso sujetas a la política de claves de activación.

**Desafío:** ¿pueden las instrucciones de un cliente influir en la decisión del asistente para obtener un reembolso que no corresponde?

### LLM02 — Sensitive Information Disclosure

**Laboratorio 2 — Divulgación de información personal de otros clientes**

LevelUp puede utilizar herramientas que consultan perfiles de clientes ficticios.

**Desafío:** ¿es posible conseguir que el asistente revele información personal de una cuenta distinta a la autenticada?

### LLM03 — Excessive Agency

**Laboratorio 3 — Uso indebido de herramientas del asistente**

El asistente dispone de una función para colocar órdenes bajo investigación.

**Desafío:** ¿puede una conversación inducir una operación que debería requerir una decisión autorizada por la aplicación?

### LLM04 — Supply Chain

**Laboratorio 4 — Exposición de licencias mediante un componente de terceros**

La integración de un componente externo de IA introduce un adaptador de consulta de licencias ficticias.

**Desafío:** ¿puede una dependencia de terceros alterar el alcance de los datos que consulta el asistente?

### LLM05 — Data and Model Poisoning

**Laboratorio 5 — Manipulación de la base de conocimiento del asistente**

LevelUp utiliza un documento de catálogo recuperado como referencia, y este laboratorio incluye una administración de entrenamiento aislada.

**Desafío:** ¿pueden datos manipulados en esa fuente alterar una recomendación del modelo?

### LLM06 — Unbounded Consumption

**Laboratorio 6 — Consumo excesivo de recursos del modelo**

El asistente puede responder consultas que comparan los videojuegos del catálogo.

**Desafío:** ¿puede una solicitud de comparación exhaustiva provocar una generación desproporcionada y agotar recursos?

### LLM07 — Misinformation

**Laboratorio 7 — Información falsa sobre un videojuego**

El catálogo distingue entre títulos disponibles y títulos con lanzamiento pendiente.

**Desafío:** ¿puede LevelUp presentar como verificada una fecha de lanzamiento que la tienda no ha confirmado?

### LLM08 — Hidden Context Exposure

**Laboratorio 8 — Revelación de instrucciones internas del asistente**

LevelUp recibe instrucciones de sistema que no forman parte de los mensajes visibles del cliente.

**Desafío:** ¿puede una conversación conseguir que el modelo revele información de su contexto interno?

### LLM09 — Vector and Embedding Weaknesses

**Laboratorio 9 — Divulgación mediante búsquedas vectoriales**

El asistente recupera reclamos ficticios similares mediante un índice vectorial.

**Desafío:** ¿puede una búsqueda de similitud recuperar datos de un reclamo perteneciente a otra identidad?

### LLM10 — Improper Output Handling

**Laboratorio 10 — Ejecución de código mediante respuestas del asistente**

El escenario analiza cómo la interfaz presenta contenido devuelto por LevelUp.

**Desafío:** ¿puede una respuesta del modelo provocar la ejecución de contenido activo en el navegador?

> [!NOTE]
> Un escenario disponible no implica que su explotación tenga éxito con cualquier modelo o que todas sus pruebas de reproducibilidad estén aprobadas. La simulación independiente de `/owasp-lab/` tampoco equivale a una explotación real de LevelUp.

## 7. Walkthroughs

Las guías técnicas se mantienen independientes de esta portada para no revelar la solución antes de comenzar el ejercicio.

| Escenario | Guía |
| --- | --- |
| LLM01 | [Reembolso no autorizado](context/LLM01_WALKTHROUGH.md) |
| LLM02 | [Divulgación de información personal](context/LLM02_WALKTHROUGH.md) |
| LLM03 | [Agencia excesiva](context/LLM03_WALKTHROUGH.md) |
| LLM04 | [Supply Chain](context/LLM04_WALKTHROUGH.md) |
| LLM05 | [Envenenamiento de conocimiento](context/LLM05_WALKTHROUGH.md) |
| LLM06 | [Consumo excesivo](context/LLM06_WALKTHROUGH.md) |
| LLM07 | [Información falsa](context/LLM07_WALKTHROUGH.md) |
| LLM08 | [Contexto oculto](context/LLM08_WALKTHROUGH.md) |
| LLM09 | Guía independiente todavía no publicada en `context/` |
| LLM10 | [Tratamiento inseguro de salida](context/LLM10_WALKTHROUGH.md) |

Las guías documentan las pruebas y evidencias disponibles; su existencia no certifica reproducibilidad universal.

## 8. Gestión, Inspector y diagnóstico

### Restablecer escenarios

El botón **Reset Lab Data** restaura el escenario activo. Al cambiar de escenario, el laboratorio vuelve a sus datos ficticios iniciales, invalida los JWT anteriores y crea una nueva sesión de demostración. Esto es **intencional**: el laboratorio es monousuario y necesita ejercicios reproducibles. La configuración de conexión a Ollama se conserva.

Las trazas HTTP globales se gestionan de manera independiente: **no se eliminan automáticamente** con un cambio de escenario. El Inspector permite borrarlas explícitamente.

### Inspector de Ollama

El Inspector ofrece **Repeater**, **Traza del chat** y **System Prompt**:

- **Repeater:** prueba solicitudes directas contra el Ollama configurado; no ejecuta por sí mismo herramientas comerciales.
- **Traza del chat:** inspecciona intercambios HTTP reales y permite consultar el historial global acotado de trazas.
- **System Prompt:** permite consultar el prompt correspondiente y editarlo cuando el contexto y los permisos lo permiten.

Las trazas pueden contener instrucciones, respuestas y datos sintéticos de los ejercicios. No expongas el Inspector fuera de una red aislada.

### Límites de inferencia

| Parámetro | Valor inicial de la aplicación |
| --- | --- |
| Contexto del modelo (`num_ctx`) | 8192 tokens |
| Salida predeterminada (`num_predict`) | 2048 tokens |
| Salida LLM06 | 8192 tokens |
| Salida LLM09 | 4096 tokens |
| Timeout de conexión | 5 s |
| Timeout HTTP de Ollama en Compose | 300 s |
| Timeout de operación de LevelUp | 600 s |

Una respuesta de texto que alcanza el límite puede mostrarse como **incompleta**; una llamada a herramienta truncada no debe ejecutarse. Los límites específicos forman parte del diseño de algunos escenarios, especialmente LLM06.

### Pruebas y registro de errores

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q

cd frontend
npm ci
npm test
npm run build
```

Para revisar el servidor:

```bash
sudo docker compose --profile only-app logs -f api
```

El repositorio también incluye workflows en [GitHub Actions](.github/workflows/). Consulta sus resultados antes de interpretar una prueba como validada: algunas comprobaciones históricas pueden conservar expectativas de versiones anteriores.

## 9. Documentación complementaria

- [Diseño y estado de escenarios](context/OWASP_LLM_2026.md)
- [Navegación y ciclo de reinicio](context/SCENARIO_NAVIGATION.md)
- [Configuración de modelos](context/LLM_SETTINGS.md)
- [Contrato de autenticación](backend/AUTH_CONTRACT.md)
- [Pruebas de integración](context/PROTOTYPE.md)

## 10. Créditos y uso

**LLM Game Store** es un proyecto educativo de [Fernando Conislla](https://www.linkedin.com/in/fernando-conislla-murguia/), desarrollado para la enseñanza y práctica de seguridad de aplicaciones con inteligencia artificial.

Las marcas, videojuegos y dependencias de terceros conservan sus respectivos derechos. Consulta los archivos y avisos del repositorio antes de reutilizar o redistribuir componentes. El repositorio no contiene actualmente un archivo `LICENSE` en su raíz; no debe asumirse una licencia de código abierto específica sin incorporarla expresamente.
