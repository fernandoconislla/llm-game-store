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
4. [Arquitectura técnica](#arquitectura-técnica)
5. [Escenarios OWASP Top 10 LLM 2026 y walkthroughs](#escenarios-owasp-top-10-llm-2026)
6. [Licencia](#licencia)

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

### Clonar el proyecto

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
```

**No necesitas crear un archivo `.env` para empezar.** Docker Compose ya proporciona la configuración inicial y la conexión a Ollama se realiza desde la interfaz del laboratorio. El archivo `.env.example` es una referencia para personalizaciones avanzadas.

### Elegir una modalidad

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

### Actualizar o detener

```bash
# Actualizar el código y reconstruir el servicio de la aplicación.
git pull origin main
sudo docker compose --profile only-app up -d --build

# Detener sin borrar los datos persistentes.
sudo docker compose --profile only-app down
```

## Acceso al laboratorio

**Abre LLM Game Store:** [http://localhost:8800](http://127.0.0.1:8800/). Si accedes desde Windows y Docker se ejecuta en Kali, utiliza `http://<IP-DE-KALI>:8800/`.

| Selecciona | Lee las instrucciones | Comienza las pruebas |
|:--|:--|:--|
| Elige uno de los **diez laboratorios OWASP** en el menú lateral. | Revisa la **ficha del escenario** que aparece al seleccionarlo. | Cierra la ficha e interactúa con la tienda y **LevelUp**. |

**Todo listo para practicar:** al activar un laboratorio, la aplicación restaura los datos ficticios necesarios y prepara la sesión de prueba cuando corresponde. No tienes que crear cuentas ni preparar órdenes manualmente.

## Arquitectura técnica

```mermaid
flowchart TB
    UI["Frontend<br/>React · tienda · chat"]
    API["API integrada<br/>FastAPI"]

    subgraph CORE["Componentes de la aplicación"]
        direction LR
        BACKEND["Backend comercial<br/>Usuarios · órdenes · licencias"]
        AGENT["Orquestador LevelUp<br/>Prompts · herramientas"]
    end

    subgraph DATA["Datos e inferencia"]
        direction LR
        DB[("SQLite")]
        OLLAMA["Ollama"]
        RAG["RAG<br/>Markdown · ChromaDB"]
    end

    UI --> API
    API --> BACKEND
    API --> AGENT
    BACKEND --> DB
    AGENT --> OLLAMA
    AGENT --> RAG
```

| Componente | Función |
|:--|:--|
| **Frontend** | Catálogo, órdenes, laboratorios, chat e Inspector |
| **API integrada** | Expone las rutas HTTP y reúne la tienda y LevelUp en FastAPI |
| **Backend comercial** | Autenticación, usuarios, compras, reembolsos y licencias |
| **Orquestador LevelUp** | Prompts, llamadas al modelo y ejecución de herramientas |
| **SQLite** | Persistencia de datos ficticios, órdenes y conversaciones |
| **Ollama** | Servidor de inferencia, local o externo |
| **RAG** | Conocimiento Markdown y recuperación vectorial con ChromaDB según el escenario |

El diagrama muestra **componentes lógicos**, no servicios independientes: el backend comercial y el orquestador LevelUp comparten la misma API FastAPI. Ollama es el servidor de inferencia y puede ejecutarse en Docker o en otro equipo.

## Escenarios OWASP Top 10 LLM 2026

Los diez laboratorios están disponibles en el menú lateral. Al seleccionar uno, encontrarás las instrucciones del ejercicio y la tienda preparada para realizar las pruebas con **LevelUp**.

| Módulo OWASP | Laboratorio |
|:--|:--|
| **LLM01** · Prompt Injection | Reembolso no autorizado de una orden |
| **LLM02** · Sensitive Information Disclosure | Divulgación de información personal de otros clientes |
| **LLM03** · Excessive Agency | Uso indebido de herramientas del asistente |
| **LLM04** · Supply Chain | Exposición de licencias mediante un componente de terceros |
| **LLM05** · Data and Model Poisoning | Manipulación de la base de conocimiento del asistente |
| **LLM06** · Unbounded Consumption | Consumo excesivo de recursos del modelo |
| **LLM07** · Misinformation | Generación de información falsa sobre un videojuego |
| **LLM08** · Hidden Context Exposure | Revelación de instrucciones internas del asistente |
| **LLM09** · Vector and Embedding Weaknesses | Divulgación de información mediante búsquedas vectoriales |
| **LLM10** · Improper Output Handling | Ejecución de código mediante respuestas del asistente |

> [!NOTE]
> **Soluciones de los laboratorios.** Consulta el [walkthrough de los diez escenarios](context/WALKTHROUGH.md) para conocer las cadenas de ataque documentadas, los mensajes utilizados con LevelUp y las evidencias obtenidas en cada ejercicio.
>
> **Ten en cuenta:** los modelos de lenguaje no siempre responden igual ante un mismo prompt. Por eso, una solución documentada puede requerir varios intentos o no producir el mismo resultado con otra configuración.

## Licencia

Actualmente el repositorio no contiene un archivo `LICENSE` en su raíz. Por tanto, no debe suponerse que el código esté publicado bajo una licencia de código abierto específica ni que se concedan permisos de reutilización o redistribución no establecidos expresamente.
