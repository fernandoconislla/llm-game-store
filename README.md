<h1 align="center">
  <img src="public/assets/brand/logo-walkthrough.svg" alt="LLM Game Store" width="420">
</h1>

**LLM Game Store** es una aplicación de comercio electrónico intencionalmente vulnerable, diseñada para practicar la identificación, explotación y el análisis de vulnerabilidades de seguridad en aplicaciones que integran modelos de lenguaje, de acuerdo con **OWASP Top 10 LLM 2026**.

Simula una tienda en línea de videojuegos con autenticación, catálogo de productos, compras, pedidos, licencias digitales y reclamos de clientes. Incorpora **LevelUp**, un asistente de inteligencia artificial conectado a **Ollama**, que utiliza instrucciones de sistema, herramientas y recuperación aumentada de conocimiento (RAG) para interactuar con la tienda.

> **Advertencia:** Esta aplicación contiene vulnerabilidades intencionales. Ejecútala únicamente en entornos de laboratorio controlados y aislados. No la expongas a Internet ni utilices datos reales de clientes, credenciales, claves de activación o pagos.


![Vista del laboratorio LLM Game Store en Kali Linux, con el catálogo de videojuegos, los módulos OWASP y el asistente LevelUp](assets/llm-game-store-lab.webp)

*Vista del laboratorio: tienda, escenarios OWASP y conversación con LevelUp.*

---

## Índice del README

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

### 1. Clonar el proyecto

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
```

**No necesitas crear un archivo `.env` para empezar.** Docker Compose ya proporciona la configuración inicial y la conexión a Ollama se realiza desde la interfaz del laboratorio. El archivo `.env.example` es una referencia para personalizaciones avanzadas.

### 2. Elegir una modalidad

| Perfil | Se ejecuta en Docker | Servidor de inferencia |
|:--|:--|:--|
| **`only-app`** | Tienda, API, LevelUp y componentes RAG | Ollama existente en Windows, Kali u otro equipo |
| **`full`** | Todo lo anterior **más Ollama** | Contenedor Ollama del proyecto; prepara el modelo configurado |

**Opción A · Ollama externo (recomendada cuando Ollama funciona en Windows)**

Inicia la aplicación, sin editar archivos de configuración:

```bash
sudo docker compose --profile only-app up -d --build
```

Después, desde la interfaz de LLM Game Store:

1. Abre **Laboratorio → Configuración del laboratorio**.
2. En **URL del servidor**, introduce `http://<IP-DE-WINDOWS>:11434` (IP real del equipo donde está Ollama).
3. Selecciona **Probar conexión**. La aplicación consultará la versión del servidor y los modelos disponibles.
4. Elige uno de los modelos instalados.
5. Pulsa **Guardar configuración**. La URL y el modelo se conservarán en SQLite y se reutilizarán en las siguientes sesiones, incluso tras reiniciar el contenedor.

La tienda puede iniciarse antes de configurar Ollama; hasta entonces, el chat generativo no estará disponible. La conexión se establece **desde el contenedor de la API**: Ollama debe escuchar en una interfaz accesible y el firewall de Windows debe permitir únicamente el tráfico de la red de prácticas.

Si Ollama está instalado en el propio host Kali, puedes indicar `http://host.docker.internal:11434`. Ese alias apunta al **host Docker (Kali)**, no automáticamente a Windows cuando Kali se ejecuta en una máquina virtual.

> [!TIP]
> **No es necesario repetir esta configuración en cada despliegue.** Los ajustes guardados prevalecen sobre los valores iniciales de Docker Compose. Para cambiar de modelo o servidor, utiliza esta misma pantalla.

**Opción B · Ollama incluido en Docker**

```bash
sudo docker compose --profile full up -d --build
```

Sin `.env`, este perfil usa la URL interna `http://ollama:11434` y prepara el modelo predeterminado `qwen3.5:9b` si todavía no está descargado. Puedes cambiar el servidor o modelo efectivo desde **Configuración del laboratorio**, pero si quieres que Docker descargue automáticamente otro modelo, define `OLLAMA_MODEL` antes de iniciar el perfil.

Elige **un perfil**. Si cambias desde `full` a `only-app`, detén primero el contenedor Ollama del perfil anterior. La tienda puede estar accesible antes de que el modelo termine de prepararse.

**¿Cuándo utilizar `.env`?** Solo cuando necesites personalizar parámetros del despliegue, por ejemplo `STORE_PORT`, `STORE_BIND_HOST`, `LAB_SETTINGS_SECRET`, `LAB_SETTINGS_LOCAL_OPEN` o los valores iniciales `OLLAMA_BASE_URL` y `OLLAMA_MODEL`. En ese caso, sí puedes ejecutar `cp .env.example .env` y editarlo. Nunca publiques secretos ni direcciones privadas del laboratorio.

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

**La tienda funciona, pero LevelUp no responde.** Ve a **Laboratorio → Configuración del laboratorio**, pulsa **Probar conexión**, selecciona un modelo instalado y guarda los ajustes. Verifica que el servidor Ollama sea accesible desde el contenedor. Revisa el Inspector y los logs de la API.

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
