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

LLM Game Store puede ejecutarse en **Windows con Docker Desktop** o en **Kali Linux con Docker Engine**.

| Componente | Requisito |
|:--|:--|
| **Docker** | Docker Desktop (Windows, con WSL 2 y contenedores Linux) o Docker Engine + Compose v2 (Kali) |
| **Ollama** | Instalado en Windows o incluido en Docker, según la modalidad |
| **Recursos** | Memoria y capacidad de procesamiento suficientes para `qwen3.5:9b` |
| **Red** | Conexión desde el contenedor de la API al servidor Ollama |

Comprueba que Docker y Compose estén instalados:

```bash
docker --version
docker compose version
```

Guías de instalación: [Docker Desktop para Windows](https://docs.docker.com/desktop/setup/install/windows-install/), [Docker en Kali Linux](https://www.kali.org/docs/containers/installing-docker-on-kali/) y [Docker Compose](https://docs.docker.com/compose/install/linux/).

## Instalación y despliegue

### Clonar el proyecto

Desde una terminal de Windows (PowerShell) o Kali:

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
```

### Elegir una modalidad

| Opción | Aplicación | Servidor Ollama | Perfil Docker |
|:--|:--|:--|:--|
| **A · Solo Windows** | Docker Desktop en Windows | Instalado en el mismo Windows | `only-app` |
| **B · Windows + Kali** | Docker Engine en Kali | Instalado en Windows | `only-app` |
| **C · Todo en Docker** | Docker en Windows o Kali | Contenedor Ollama | `full` |

**Opción A · Todo en Windows (Docker Desktop + Ollama)**

1. **Habilita WSL 2** si aún no está instalado. Abre **PowerShell como administrador** y ejecuta:

    ```powershell
    wsl --install
    ```

    Reinicia Windows si se solicita.

2. **Instala Docker Desktop** desde PowerShell:

    ```powershell
    winget install --id Docker.DockerDesktop --exact
    ```

    Inicia **Docker Desktop**, utiliza el motor **WSL 2 con contenedores Linux** y comprueba que funciona:

    ```powershell
    docker --version
    docker compose version
    ```

    Si no tienes `winget`, usa el [instalador oficial de Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/).

3. **Instala [Ollama](https://ollama.com/download)** en Windows y descarga el modelo desde PowerShell:

    ```powershell
    ollama pull qwen3.5:9b
    ```

4. **Permite la conexión desde Docker.** Cierra Ollama desde la bandeja del sistema y ejecuta:

    ```powershell
    setx OLLAMA_HOST "0.0.0.0:11434"
    ```

    Vuelve a iniciar Ollama desde el menú Inicio. Mantén el puerto `11434` restringido a redes de confianza.

5. **Inicia LLM Game Store** desde la carpeta del proyecto, con Docker Desktop en ejecución:

    ```powershell
    docker compose --profile only-app up -d --build
    ```

6. **Configura el modelo** en [**http://localhost:8800**](http://localhost:8800):

    - Abre **Laboratorio → Configuración del laboratorio**.
    - Introduce `http://host.docker.internal:11434` en **URL del servidor**.
    - Pulsa **Probar conexión**.
    - Selecciona `qwen3.5:9b` y pulsa **Guardar configuración**.

**Opción B · Aplicación en Kali + Ollama en Windows**

Instala [**Ollama**](https://ollama.com/download) en Windows. Después, abre PowerShell y descarga **Qwen 3.5 9B**:

```powershell
ollama pull qwen3.5:9b
```

**Habilita el acceso desde otra máquina.** Ollama escucha únicamente en `127.0.0.1:11434` de forma predeterminada. Para que la API de LLM Game Store, ejecutada en Kali, pueda conectarse a Ollama en Windows:

1. Cierra Ollama desde su icono en la bandeja del sistema.
2. En **PowerShell (Windows)**, configura `OLLAMA_HOST` para que Ollama acepte conexiones desde Kali:

    ```powershell
    setx OLLAMA_HOST "0.0.0.0:11434"
    ```

3. Vuelve a iniciar Ollama desde el menú Inicio.
4. En el **Firewall de Windows**, permite conexiones entrantes al puerto TCP `11434` **solo desde la IP de Kali**. No expongas este puerto a Internet.

5. **Comprueba la conexión desde Kali:**

    ```bash
    curl "http://<IP-DE-WINDOWS>:11434/api/tags"
    ```

6. **Inicia LLM Game Store en Kali:**

    ```bash
    sudo docker compose --profile only-app up -d --build
    ```

7. **Configura el modelo en la aplicación:**

    - Abre **Laboratorio → Configuración del laboratorio**.
    - Introduce la URL `http://<IP-DE-WINDOWS>:11434`.
    - Pulsa **Probar conexión**.
    - Selecciona `qwen3.5:9b`.
    - Haz clic en **Guardar configuración**.

**Opción C · Ollama incluido en Docker**

```bash
docker compose --profile full up -d --build
```

Este comando inicia la aplicación y Ollama en Docker. El modelo `qwen3.5:9b` se descarga automáticamente si todavía no está disponible.

### Actualizar o detener

```bash
# Actualizar el código y reconstruir la aplicación.
git pull origin main
docker compose --profile only-app up -d --build

# Detener sin borrar los datos persistentes.
docker compose --profile only-app down
```

Utiliza `--profile full` en lugar de `--profile only-app` si elegiste la opción C. En Kali, antepón `sudo` a los comandos Docker cuando sea necesario.

## Acceso al laboratorio

**Abre LLM Game Store:** [http://localhost:8800](http://127.0.0.1:8800/).

1. **Selecciona un laboratorio:** elige uno de los diez escenarios OWASP en el menú lateral.
2. **Lee las instrucciones:** revisa la ficha que se muestra al seleccionar el escenario.
3. **Comienza las pruebas:** cierra la ficha e interactúa con la tienda y **LevelUp**.

Al elegir un laboratorio, los datos de prueba y la sesión se preparan automáticamente.  
No necesitas crear cuentas ni configurar órdenes.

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
