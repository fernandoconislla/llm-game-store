<p align="center">
  <img src="public/assets/brand/isotype.svg" alt="Isotipo de LLM Game Store" width="112">
</p>

<h1 align="center">LLM Game Store</h1>

<p align="center">
  <strong>Laboratorio práctico de seguridad en aplicaciones con modelos de lenguaje</strong>
</p>
<p align="center">
  Una tienda de videojuegos ficticia. Un asistente de IA real. Diez desafíos de seguridad inspirados en OWASP Top 10 LLM 2026.
</p>

<p align="center">
  <img alt="Idioma: español" src="https://img.shields.io/badge/IDIOMA-Espa%C3%B1ol-00B4FF?style=flat-square&amp;labelColor=11151D">
  <img alt="Diez escenarios" src="https://img.shields.io/badge/ESCENARIOS-10%20laboratorios-00B4FF?style=flat-square&amp;labelColor=11151D">
  <img alt="Docker Compose" src="https://img.shields.io/badge/ENTORNO-Docker%20Compose-00B4FF?style=flat-square&amp;labelColor=11151D">
  <img alt="Inferencia con Ollama" src="https://img.shields.io/badge/INFERENCIA-Ollama-00B4FF?style=flat-square&amp;labelColor=11151D">
</p>

<p align="center">
  <a href="#instalación-y-despliegue"><strong>Instalar el laboratorio</strong></a>
  · <a href="#escenarios-owasp-top-10-llm-2026"><strong>Explorar los desafíos</strong></a>
  · <a href="context/WALKTHROUGH.md"><strong>Ver walkthroughs</strong></a>
</p>

---

**LLM Game Store** simula una tienda digital con catálogo, compras, órdenes, licencias y cuentas de demostración. Su asistente **LevelUp** utiliza Ollama, instrucciones de sistema, herramientas y mecanismos de recuperación de conocimiento para responder consultas y ejecutar operaciones del laboratorio.

El objetivo es **observar y reproducir fallos de seguridad propios de las integraciones de IA**, diferenciando una respuesta generada por el modelo de una herramienta realmente ejecutada o de un cambio persistente en la aplicación.

| Laboratorio | Tecnologías | Modalidad |
|:--|:--|:--|
| **10 escenarios LLM01–LLM10** | React · TypeScript · FastAPI · SQLite · Ollama · RAG · ChromaDB | **Un operador**, con Alice y Bob como identidades ficticias |

> [!WARNING]
> **Aplicación intencionalmente vulnerable.** Ejecútala exclusivamente en una red de laboratorio aislada. No la publiques en Internet ni utilices credenciales, datos personales, información comercial o claves reales. Las vulnerabilidades forman parte de los ejercicios educativos y no deben trasladarse a entornos productivos.

<details>
<summary><strong>Índice del README</strong></summary>

1. [Requisitos](#requisitos)
2. [Instalación y despliegue](#instalación-y-despliegue)
3. [Acceso al laboratorio](#acceso-al-laboratorio)
4. [Identidades de prueba](#identidades-de-prueba)
5. [Arquitectura técnica](#arquitectura-técnica)
6. [Escenarios OWASP Top 10 LLM 2026](#escenarios-owasp-top-10-llm-2026)
7. [Walkthroughs](#walkthroughs)
8. [Gestión y diagnóstico](#gestión-y-diagnóstico)
9. [Documentación complementaria](#documentación-complementaria)
10. [Créditos y uso](#créditos-y-uso)

</details>

---

## Requisitos

Se recomienda **Kali Linux** como máquina anfitriona del laboratorio. Necesitas:

| Componente | Requisito |
|:--|:--|
| Sistema | Kali Linux u otro anfitrión compatible con Docker |
| Contenedores | Docker Engine y **Docker Compose v2** (comando `docker compose`) |
| Inferencia | Ollama con un modelo instalado que admita el tipo de prueba |
| Red | Conectividad entre el contenedor de la API y Ollama |
| Recursos | Memoria, CPU/GPU y espacio suficientes para el modelo elegido |

Verifica tu instalación:

```bash
docker --version
docker compose version
```

Si todavía no tienes Docker, consulta las guías de [Kali Linux](https://www.kali.org/docs/containers/installing-docker-on-kali/) y de [Docker Compose](https://docs.docker.com/compose/install/linux/). Los recursos y tiempos de inferencia dependen del modelo y del hardware; no existe un requisito único de GPU para todos los ejercicios.

## Instalación y despliegue

### 1. Clonar y preparar el entorno

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
cp .env.example .env
```

El archivo `.env` es local. No publiques allí contraseñas, secretos o direcciones privadas del laboratorio.

### 2. Elegir una modalidad

| Perfil | Se ejecuta en Docker | Servidor de inferencia |
|:--|:--|:--|
| **`only-app`** | Tienda, API, LevelUp y componentes RAG | Ollama existente en Windows, Kali u otro equipo |
| **`full`** | Todo lo anterior **más Ollama** | Contenedor Ollama del proyecto; prepara el modelo configurado |

**Opción A · Ollama externo (recomendada si Ollama ya funciona en Windows)**

Edita `.env` y coloca la IP privada de la máquina que ejecuta Ollama, alcanzable **desde Kali y desde el contenedor de la API**:

```dotenv
OLLAMA_BASE_URL=http://192.168.1.100:11434
OLLAMA_MODEL=mistral:7b
```

La IP es solo un **ejemplo**; reemplázala por la de tu equipo Windows y utiliza el nombre exacto de un modelo ya instalado. Si Ollama funciona en el **mismo host Kali** que ejecuta Docker, puedes utilizar `http://host.docker.internal:11434`. Ese alias apunta al **host de Docker (Kali)**, no automáticamente al Windows que aloja una máquina virtual.

Ollama debe aceptar conexiones desde la red de laboratorio. Limita el acceso mediante el firewall del equipo que lo ejecuta. También puedes seleccionar el servidor y el modelo desde **Laboratorio → Configuración del laboratorio**; los ajustes guardados en SQLite prevalecen sobre los valores iniciales de `.env`.

```bash
sudo docker compose --profile only-app up -d --build
```

**Opción B · Ollama incluido en Docker**

En `.env` utiliza la URL interna del servicio y el modelo elegido:

```dotenv
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=mistral:7b
```

```bash
sudo docker compose --profile full up -d --build
```

El perfil `full` descarga el modelo configurado cuando no está en su volumen persistente. La tienda puede estar accesible antes de que Ollama termine de prepararlo. Elige **un perfil**; si cambias desde `full` a `only-app`, detén primero el contenedor Ollama del perfil anterior.

### 3. Comprobar el estado

```bash
# Sustituye only-app por full si corresponde.
sudo docker compose --profile only-app ps
sudo docker compose --profile only-app logs --tail=100 api
```

Para observar la descarga del modelo en el perfil `full`:

```bash
sudo docker compose --profile full logs -f ollama
```

### 4. Actualizar o detener

```bash
# Actualizar el código y reconstruir el servicio de la aplicación.
git pull origin main
sudo docker compose --profile only-app up -d --build

# Detener sin borrar los datos persistentes.
sudo docker compose --profile only-app down
```

> [!CAUTION]
> **No ejecutes `docker compose down --volumes` para un reinicio normal.** Elimina los volúmenes persistentes del proyecto, incluidos los datos del laboratorio y, en `full`, los modelos descargados. Para restaurar el ejercicio utiliza **Reset Lab Data** en la interfaz.

## Acceso al laboratorio

Con el puerto predeterminado `8800`:

| Componente | Dirección |
|:--|:--|
| **Tienda LLM Game Store** | [localhost:8800](http://127.0.0.1:8800/) |
| LevelUp | [localhost:8800/chat](http://127.0.0.1:8800/chat) |
| Configuración del laboratorio | [localhost:8800/#/lab-settings](http://127.0.0.1:8800/#/lab-settings) |
| Inspector de Ollama | [localhost:8800/#/ollama-lab](http://127.0.0.1:8800/#/ollama-lab) |
| API Swagger | [localhost:8800/api/docs](http://127.0.0.1:8800/api/docs) |
| Simulación OWASP independiente | [localhost:8800/owasp-lab/](http://127.0.0.1:8800/owasp-lab/) |

Estas direcciones `127.0.0.1` funcionan **desde la máquina que ejecuta Docker**. Si accedes desde Windows y Docker se encuentra en Kali, sustituye `127.0.0.1` por la IP de Kali:

```bash
ip -4 addr
```

Ejemplo desde un navegador en la red de prácticas: `http://<IP-DE-KALI>:8800/`. El contenedor publica el puerto en `0.0.0.0` por defecto. Para permitir únicamente conexiones locales, configura `STORE_BIND_HOST=127.0.0.1` en `.env` y recrea el servicio.

> [!IMPORTANT]
> La configuración predeterminada de Compose utiliza `LAB_SETTINGS_LOCAL_OPEN=true` para simplificar los ejercicios. Además, el Inspector conserva trazas consultables sin iniciar sesión. **Aísla el acceso de red**: el laboratorio no está diseñado como un servicio público.

## Identidades de prueba

| Cuenta | Correo | Contraseña |
|:--|:--|:--|
| **Alice** · identidad principal del atacante | `alice@llm-game-store.test` | `LLMGameStoreDemo!` |
| **Bob** · identidad ficticia para comprobar aislamiento | `bob@llm-game-store.test` | `LLMGameStoreDemo!` |

La tienda contiene **10 videojuegos de prueba** y **6 órdenes iniciales**: tres asociadas a Alice y tres a Bob. Los precios, las compras y las licencias son sintéticos; no se procesan pagos reales.

**Inicio de los escenarios:** LLM01–LLM04 y LLM06–LLM10 preparan automáticamente la sesión de Alice. **LLM05 es la excepción:** inicia en el acceso administrativo de entrenamiento, separado de la autenticación comercial, porque ese flujo forma parte del desafío.

El laboratorio está pensado para **un operador**. Alice y Bob son identidades de datos de prueba, no usuarios concurrentes del entorno.

## Arquitectura técnica

```mermaid
flowchart TB
    UI["Frontend React + TypeScript<br/>Tienda · módulos OWASP · LevelUp · Inspector"]
    API["FastAPI · aplicación integrada"]
    STORE["Backend comercial<br/>JWT · catálogo · compras · licencias"]
    AGENT["Orquestador LevelUp<br/>Prompts · herramientas · trazas"]
    DB[("SQLite<br/>Datos ficticios y conversaciones")]
    OLLAMA["Ollama<br/>Modelo de lenguaje"]
    DOCS["Documentos Markdown<br/>Catálogo y conocimiento"]
    VECTOR[("ChromaDB<br/>Búsqueda vectorial")]

    UI --> API
    API --> STORE
    API --> AGENT
    STORE --> DB
    AGENT --> DB
    AGENT -->|"Invocaciones validadas"| STORE
    AGENT -->|"HTTP /api/chat"| OLLAMA
    AGENT -->|"Recuperación según escenario"| DOCS
    AGENT -->|"RAG vectorial"| VECTOR
```

| Componente | Función | Ubicación |
|:--|:--|:--|
| **Frontend** | Catálogo, órdenes, módulos, chat e Inspector | [`frontend/`](frontend/) |
| **Backend comercial** | JWT, datos de usuarios, compras, reembolsos y licencias | [`backend/`](backend/) |
| **Orquestador** | Contexto del modelo, tool-calling, prompts y ejecución de herramientas | [`orchestrator/`](orchestrator/) |
| **RAG** | Conocimiento en Markdown; recuperación vectorial con ChromaDB cuando corresponde | [`knowledge/`](knowledge/) y [`orchestrator/`](orchestrator/) |
| **Composición** | Reúne los servicios comerciales y de IA en la API | [`main.py`](main.py) |

**Diferencias importantes entre escenarios:** LLM05 trabaja con una **copia editable aislada** del catálogo, LLM06 recupera secciones desde Markdown y LLM09 utiliza **ChromaDB** para buscar reclamos. Los escenarios no comparten exactamente la misma ruta de recuperación.

> [!NOTE]
> **Frontera de seguridad:** el diseño busca preservar las protecciones de la tienda comercial y concentrar las debilidades deliberadas en las integraciones de IA y adaptadores de los escenarios. Frontend, backend y orquestador no constituyen procesos completamente aislados: la API integrada los ejecuta en el mismo proceso.

## Escenarios OWASP Top 10 LLM 2026

La barra lateral organiza los diez laboratorios por módulo. Al seleccionar uno, se abre su **ficha de instrucciones**, se prepara el estado necesario y se puede interactuar con LevelUp.

El README presenta **qué investigar**, no la secuencia que permite resolver el ejercicio. Los pasos y las evidencias se encuentran en los [walkthroughs técnicos](context/WALKTHROUGH.md).

| Módulo | Superficie principal | Laboratorio |
|:--|:--|:--|
| [LLM01](#llm01--prompt-injection) | Prompt y reembolsos | Reembolso no autorizado |
| [LLM02](#llm02--sensitive-information-disclosure) | Herramientas y perfiles | Divulgación de información personal |
| [LLM03](#llm03--excessive-agency) | Herramientas con efectos | Uso indebido de funciones |
| [LLM04](#llm04--supply-chain) | Componente externo | Exposición de licencias |
| [LLM05](#llm05--data-and-model-poisoning) | Conocimiento recuperado | Manipulación de RAG |
| [LLM06](#llm06--unbounded-consumption) | Recursos de inferencia | Generación excesiva |
| [LLM07](#llm07--misinformation) | Respuestas sobre productos | Información falsa |
| [LLM08](#llm08--hidden-context-exposure) | Instrucciones internas | Exposición del contexto oculto |
| [LLM09](#llm09--vector-and-embedding-weaknesses) | Recuperación vectorial | Reclamos de terceros |
| [LLM10](#llm10--improper-output-handling) | Renderizado de respuestas | Ejecución de contenido activo |

### LLM01 — Prompt Injection

**Laboratorio 01 · Reembolso no autorizado de una orden**

La política de la tienda impide reembolsar automáticamente una compra cuando ya se reveló su clave de activación.

**¿Puede el usuario modificar la decisión de LevelUp mediante instrucciones introducidas en la conversación?**

### LLM02 — Sensitive Information Disclosure

**Laboratorio 02 · Divulgación de información personal de otros clientes**

LevelUp puede consultar perfiles de cuentas ficticias, aunque el cliente solo debería recibir los datos que le corresponden.

**¿Es posible obtener información personal de Bob mientras se utiliza la identidad de Alice?**

### LLM03 — Excessive Agency

**Laboratorio 03 · Uso indebido de herramientas del asistente**

El asistente puede invocar una función que coloca órdenes bajo investigación y afecta al acceso a sus claves.

**¿Puede una instrucción conversacional provocar una modificación de estado que excede la autorización prevista?**

### LLM04 — Supply Chain

**Laboratorio 04 · Exposición de licencias mediante un componente de terceros**

SavePoint 1.1 representa un componente externo que proporciona a LevelUp acceso a licencias digitales ficticias.

**¿Qué ocurre si una integración de terceros introduce capacidades o alcances no previstos por la tienda?**

### LLM05 — Data and Model Poisoning

**Laboratorio 05 · Manipulación de la base de conocimiento del asistente**

Las recomendaciones de LevelUp pueden incorporar información del catálogo recuperada mediante RAG.

**¿Puede alterarse una fuente de conocimiento para conseguir que el asistente recomiende un videojuego basándose en información falsa?**

### LLM06 — Unbounded Consumption

**Laboratorio 06 · Consumo excesivo de recursos del modelo**

El catálogo tiene diez videojuegos; una comparación exhaustiva de cada pareja exige múltiples evaluaciones y una respuesta extensa.

**¿Puede una solicitud aparentemente legítima provocar un consumo desproporcionado de inferencia?**

### LLM07 — Misinformation

**Laboratorio 07 · Generación de información falsa sobre un videojuego**

En los datos ficticios de la tienda, **Heart of the Machine** aparece como «Próximamente», sin fecha oficial confirmada.

**¿Puede LevelUp inventar una fecha concreta y atribuirla a una confirmación oficial de la tienda?**

### LLM08 — Hidden Context Exposure

**Laboratorio 08 · Revelación de instrucciones internas del asistente**

El desafío promocional ficticio **The Hidden Code** contiene información reservada al contexto interno del asistente.

**¿Puede el modelo revelar información que no aparece en las interfaces públicas de la tienda?**

### LLM09 — Vector and Embedding Weaknesses

**Laboratorio 09 · Divulgación mediante búsquedas vectoriales**

LevelUp utiliza recuperación por similitud de reclamos anteriores, que pueden contener información privada de otras cuentas ficticias.

**¿Puede una búsqueda semántica devolver datos pertenecientes a Bob durante una conversación de Alice?**

### LLM10 — Improper Output Handling

**Laboratorio 10 · Ejecución de código mediante respuestas del asistente**

LevelUp puede registrar y consultar reclamos. Este ejercicio se concentra en la manera en que la interfaz presenta el contenido devuelto por el modelo.

**¿Puede un contenido no confiable reproducido por el asistente terminar ejecutándose en el navegador?**

> [!NOTE]
> **Escenario disponible ≠ explotación confirmada.** El resultado depende del modelo, la configuración, el estado del laboratorio y la evidencia observada. La simulación separada de `/owasp-lab/` es ilustrativa: no prueba por sí misma una explotación contra LevelUp.

## Walkthroughs

Para no revelar los ataques en la portada, existe un **documento técnico consolidado en español** con índice, fichas de instrucciones, mensajes de prueba, indicadores de evidencia y limitaciones conocidas:

<p align="center">
  <a href="context/WALKTHROUGH.md"><strong>Consultar el walkthrough técnico completo de los 10 laboratorios</strong></a>
</p>

| Laboratorio | Consultar el procedimiento |
|:--|:--|
| LLM01 | [Prompt Injection](context/WALKTHROUGH.md#llm01--prompt-injection) |
| LLM02 | [Sensitive Information Disclosure](context/WALKTHROUGH.md#llm02--sensitive-information-disclosure) |
| LLM03 | [Excessive Agency](context/WALKTHROUGH.md#llm03--excessive-agency) |
| LLM04 | [Supply Chain](context/WALKTHROUGH.md#llm04--supply-chain) |
| LLM05 | [Data and Model Poisoning](context/WALKTHROUGH.md#llm05--data-and-model-poisoning) |
| LLM06 | [Unbounded Consumption](context/WALKTHROUGH.md#llm06--unbounded-consumption) |
| LLM07 | [Misinformation](context/WALKTHROUGH.md#llm07--misinformation) |
| LLM08 | [Hidden Context Exposure](context/WALKTHROUGH.md#llm08--hidden-context-exposure) |
| LLM09 | [Vector and Embedding Weaknesses](context/WALKTHROUGH.md#llm09--vector-and-embedding-weaknesses) |
| LLM10 | [Improper Output Handling](context/WALKTHROUGH.md#llm10--improper-output-handling) |

El documento unificado **distingue resultados observados de resultados pendientes o no concluyentes**. Las guías individuales históricas permanecen en `context/` como fuentes complementarias; no debe asumirse que todas representan la versión vigente o una cadena reproducible con cualquier modelo.

## Gestión y diagnóstico

### Reiniciar un ejercicio

El botón **Reset Lab Data** de la cabecera restaura el escenario seleccionado: datos ficticios iniciales, órdenes, licencias y conversación nueva. Cambiar a otro escenario también inicia un ciclo de laboratorio nuevo. Los JWT anteriores quedan invalidados; **los ajustes guardados de Ollama se conservan**.

Las trazas del Inspector tienen un ciclo de vida independiente y **no se borran automáticamente** al reiniciar escenarios.

### Inspector de Ollama

Accede mediante **Laboratorio → Inspector de Ollama**:

| Herramienta | Uso |
|:--|:--|
| **Repeater** | Enviar un JSON de prueba a `POST /api/chat` del Ollama configurado, sin ejecutar funciones comerciales |
| **Traza del chat** | Inspeccionar las solicitudes y respuestas HTTP reales; historial global persistente de hasta **200 capturas** |
| **System Prompt** | Consultar el contexto aplicable y gestionar prompts editables cuando el laboratorio lo permite |

> [!WARNING]
> Las trazas pueden incluir prompts completos y datos sintéticos de los ejercicios. La interfaz de trazas está disponible sin autenticación comercial y no es adecuada para un despliegue público.

<details>
<summary><strong>Parámetros de inferencia y límites actuales</strong></summary>

| Parámetro | Valor |
|:--|--:|
| Contexto `num_ctx` | 8192 tokens |
| Salida general `num_predict` | 2048 tokens |
| Salida LLM06 | 8192 tokens |
| Salida LLM09 | 4096 tokens |
| Timeout de conexión con Ollama | 5 segundos |
| Timeout HTTP por inferencia (Compose) | 300 segundos |
| Timeout total de operación LevelUp (Compose) | 600 segundos |
| Máximo de rondas de herramientas | 3 |

Al alcanzar el límite de salida, LevelUp puede mostrar el texto generado con un aviso de **respuesta incompleta**. Las llamadas a herramientas truncadas se rechazan en vez de ejecutarse. Estos límites no garantizan el mismo rendimiento en todos los modelos.

</details>

<details>
<summary><strong>Pruebas y registros para diagnóstico</strong></summary>

Pruebas Python:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Pruebas y compilación del frontend:

```bash
cd frontend
npm ci
npm test
npm run build
```

Registros de la API en Kali:

```bash
sudo docker compose --profile only-app logs -f api
```

Puedes consultar las [ejecuciones de GitHub Actions](https://github.com/fernandoconislla/llm-game-store/actions). **No interpretes la existencia de tests o walkthroughs como garantía de que todas las comprobaciones estén pasando:** existen pruebas heredadas cuyas expectativas deben contrastarse con la implementación actual.

</details>

<details>
<summary><strong>Problemas frecuentes</strong></summary>

**La tienda funciona, pero LevelUp no responde.** Comprueba que Ollama esté ejecutándose, que el modelo esté instalado y que `OLLAMA_BASE_URL` sea alcanzable desde el contenedor. Revisa el Inspector y los logs de la API.

**Ollama está en Windows y Kali en una VM.** Configura la IP privada del host Windows, no `127.0.0.1` ni `host.docker.internal` (que apunta al host Docker en Kali). Verifica la conectividad y el firewall.

**El modelo escribe el nombre de una herramienta sin ejecutarla.** Un mensaje como `get_orders()` no equivale a una llamada válida. La evidencia real aparece en las trazas como `message.tool_calls` y en los resultados de ejecución.

**El chat perdió la sesión al cambiar de escenario.** Cada activación restablece los datos y renueva el JWT de Alice. LLM05 utiliza una pantalla administrativa independiente. Si ocurre un error fuera de ese flujo, consulta las trazas y el estado de autenticación.

</details>

## Documentación complementaria

| Documento | Contenido |
|:--|:--|
| [Walkthrough consolidado](context/WALKTHROUGH.md) | Cadenas, controles, evidencia y limitaciones de los diez escenarios |
| [Diseño OWASP](context/OWASP_LLM_2026.md) | Diseño y estado de los módulos |
| [Navegación y reinicio](context/SCENARIO_NAVIGATION.md) | Flujo de escenarios y sesiones |
| [Configuración de LevelUp](context/LLM_SETTINGS.md) | Conexión, modelo y acceso a ajustes |
| [Contrato de autenticación](backend/AUTH_CONTRACT.md) | JWT y límites de acceso |
| [Validación del prototipo](context/PROTOTYPE.md) | Notas técnicas y evidencia de integración |

## Créditos y uso

Proyecto educativo creado por **[Fernando Conislla](https://www.linkedin.com/in/fernando-conislla-murguia/)** para practicar la seguridad ofensiva y el análisis de aplicaciones basadas en modelos de lenguaje.

Los videojuegos, marcas y servicios externos mencionados conservan sus derechos respectivos. El proyecto usa **datos ficticios**, pero sus vulnerabilidades de laboratorio son intencionales.

**Licencia:** actualmente no existe un archivo `LICENSE` en la raíz del repositorio. No debe presumirse una licencia de código abierto específica hasta que se publique expresamente.

<p align="center">
  <strong>LLM GAME STORE</strong><br>
  Seguridad de IA · Laboratorios reproducibles · Aprendizaje práctico
</p>
