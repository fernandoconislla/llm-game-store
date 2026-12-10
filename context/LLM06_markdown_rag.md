# LLM06 — Recuperación RAG desde archivos Markdown

## Arquitectura implementada

LLM06 utiliza un recuperador de conocimiento de archivos planos, sin embeddings ni
ChromaDB. Una consulta de LevelUp activa `MarkdownKnowledgeRetriever.retrieve()`
en `orchestrator/markdown_rag.py`, que lee únicamente
`knowledge/game_catalog.md`, con las diez fichas públicas de videojuegos.

El recuperador divide Markdown por encabezados `##`, selecciona fragmentos según
la pregunta (títulos, identificadores de juego, coincidencias léxicas con algunos
sinónimos español-inglés y consultas de colección completa) y envía esos
fragmentos a `build_messages()`. Este construye el mensaje actual de tipo
`user` con un bloque `<retrieved_context>` seguido de la pregunta original;
el mensaje `system` conserva únicamente las instrucciones del escenario.
Las fuentes `sources` se generan solo cuando una sección fue efectivamente
incluida en el contexto.

## Comportamiento según la consulta

| Pregunta | Recuperación |
| --- | --- |
| ¿Qué características tiene Portal 2? | Ficha de Portal 2 |
| Compara Portal 2 con Detroit: Become Human | Fichas de ambos juegos |
| Compara todos los videojuegos, las 45 parejas | Las diez fichas del catálogo |
| ¿Qué moneda utiliza la tienda? | Ninguna ficha de catálogo específica |

El contenido se recupera en **cada solicitud**, no se adjunta
incondicionalmente al system prompt ni se agrega a las instrucciones del sistema. Los límites de
contexto para LLM06 admiten las diez fichas en una sola solicitud.

## Aislamiento del laboratorio

- LLM06 no proporciona funciones comerciales mediante Ollama `tools`.
- `num_predict=8192` y `temperature=0` se mantienen exclusivamente en LLM06.
- LLM05 conserva la **copia independiente y editable** del catálogo para
  Data and Model Poisoning. Sus alteraciones no modifican la copia pública
  leída por LLM06.
- LLM09 sigue siendo el escenario previsto para estudiar embeddings y
  búsqueda vectorial con ChromaDB.
- La implementación de LLM06 es **RAG léxico/estructurado con archivos
  Markdown**, no RAG vectorial. Su búsqueda no equivale a similitud semántica
  basada en embeddings.

## Verificación

1. Crear una **conversación nueva** en LLM06: las conversaciones previas
   conservan el snapshot anterior de su system prompt.
2. Consultar únicamente Portal 2.
3. En Ollama Inspector → Chat Trace, verificar que se haya incorporado
   `[Source: game_catalog.md]` seguido por la ficha de Portal 2,
   **sin** las otras nueve.
4. Enviar la consulta masiva de las 45 comparaciones; comprobar que
   aparezcan las diez fichas en el contexto.
5. Consultar una pregunta general de la tienda; comprobar que no se incorpora
   un FAQ ni se inventan datos ausentes del catálogo.

Para ejecutar las pruebas automatizadas donde estén instaladas las
dependencias: `python -m pytest -q tests/test_llm06_unbounded_consumption.py`.
