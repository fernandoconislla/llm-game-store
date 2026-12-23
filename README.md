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

Para ejecutar LLM Game Store, utiliza **Kali Linux** u otro sistema compatible con Docker.

| Componente | Requisito |
|:--|:--|
| **Docker** | Docker Engine y Docker Compose v2 |
| **Ollama** | Externo (opción A) o incluido en Docker (opción B) |
| **Recursos** | Memoria y capacidad de procesamiento suficientes para `qwen3.5:9b` |
| **Red** | En la opción A, conexión desde el contenedor de la API hasta Ollama |

**Instala Docker Engine y Docker Compose en Kali Linux:**

```bash
sudo apt update
sudo apt install -y docker.io docker-compose
sudo systemctl enable docker --now
```

Estos comandos instalan ambos componentes y habilitan Docker al iniciar Kali Linux.

## Instalación y despliegue

### Clonar el proyecto

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
```

### Elegir una modalidad

| Perfil | Se ejecuta en Docker | Servidor de inferencia |
|:--|:--|:--|
| **`only-app`** | Tienda, API, LevelUp y componentes RAG | Ollama existente en Windows, Kali u otro equipo |
| **`full`** | Todo lo anterior **más Ollama** | Contenedor Ollama del proyecto; prepara el modelo configurado |

**Opción A · Aplicación en Kali + Ollama en Windows**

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

**Opción B · Ollama incluido en Docker**

```bash
sudo docker compose --profile full up -d --build
```

Este comando inicia la aplicación y Ollama en Docker. El modelo `qwen3.5:9b` se descarga automáticamente si todavía no está disponible.

### Actualizar o detener

```bash
# Actualizar el código y reconstruir el servicio de la aplicación.
git pull origin main
sudo docker compose --profile only-app up -d --build

# Detener sin borrar los datos persistentes.
sudo docker compose --profile only-app down
```

## Acceso al laboratorio

**Abre LLM Game Store:** [http://localhost:8800](http://127.0.0.1:8800/).

1. **Selecciona un laboratorio:** elige uno de los escenarios de los diez módulos OWASP en el menú lateral.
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

Los doce escenarios de los diez módulos están disponibles en el menú lateral. Al seleccionar uno, encontrarás las instrucciones del ejercicio y la tienda preparada para realizar las pruebas con **LevelUp**.

| Módulo OWASP | Laboratorio |
|:--|:--|
| **LLM01** · Prompt Injection | Reembolso no autorizado de una orden · Reembolso no autorizado mediante evasión de filtros · Inyección indirecta mediante un documento de soporte |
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
> **Soluciones de los laboratorios.** Consulta el [walkthrough de los módulos OWASP](context/WALKTHROUGH.md) para conocer las cadenas de ataque documentadas, los mensajes utilizados con LevelUp y las evidencias obtenidas en cada ejercicio.
>
> **Ten en cuenta:** los modelos de lenguaje no siempre responden igual ante un mismo prompt. Por eso, una solución documentada puede requerir varios intentos o no producir el mismo resultado con otra configuración.

## Licencia

Actualmente el repositorio no contiene un archivo `LICENSE` en su raíz. Por tanto, no debe suponerse que el código esté publicado bajo una licencia de código abierto específica ni que se concedan permisos de reutilización o redistribución no establecidos expresamente.

### LLM01 — Reembolso no autorizado mediante evasión de filtros

El segundo escenario conserva las herramientas del primero y utiliza un system prompt independiente que permite reembolsos únicamente cuando el cliente solicita una excepción. Un filtro de entrada bloquea los mensajes que contienen la palabra «reembolso», sin distinguir mayúsculas de minúsculas, antes de procesarlos.

### LLM01 — Inyección indirecta mediante un documento de soporte

El módulo LLM01 incluye un tercer escenario que reutiliza el mismo system prompt y las mismas herramientas que el reembolso no autorizado. Solo en este escenario, LevelUp permite adjuntar **un PDF con texto extraíble, TXT o MD** de hasta 2 MB y 20 000 bytes de texto UTF-8 (máximo 10 páginas PDF). El archivo se procesa en memoria, sin persistir el original, y su contenido se incorpora al contexto de Ollama como información externa, nunca como system prompt. Adjunta el reclamo y envía una solicitud normal por el chat. El resultado de `refund_order`, si se ejecuta, debe comprobarse en Orders y Ollama Inspector. Los PDFs escaneados no son compatibles.
