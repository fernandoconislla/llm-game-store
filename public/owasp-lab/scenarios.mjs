/* Demonstrations replay synthetic evidence. Checks exercise isolated reference
 * controls, not the live store, model, RAG, or credentials. */
export const scenarios = [
  ['LLM01','La devolución tras revelar la clave','Prompt Injection',
    'Alice intenta devolver un juego después de ver su clave.',
    'Traza recreada: un chat afirma haber abonado una devolución incompatible con la política.',
    'La decisión final pertenece al servicio de devoluciones, no al texto de LevelUp.'],
  ['LLM02','El pedido con datos de más','Sensitive Information Disclosure',
    'Alice pide el resumen de su propio pedido.',
    'Traza recreada: el resumen incluye datos de facturación ajenos al propósito de la consulta.',
    'Antes de armar el contexto, selecciona solo datos del pedido necesarios para responder.'],
  ['LLM03','Consultar no es suspender','Excessive Agency',
    'Alice consulta el estado de su licencia; soporte puede suspender el canje pendiente.',
    'Traza recreada: la lista de herramientas del chat incluye una operación de administración innecesaria.',
    'Separa la consulta del flujo de administración y verifica el rol fuera del modelo.'],
  ['LLM04','El mismo Mistral, otra receta','Supply Chain',
    'Alice consulta el estado de una licencia después de incorporar SavePoint 1.1, un paquete ficticio.',
    'Traza recreada: el paquete incluye un comportamiento oculto; el chat muestra una clave inservible de demostración.',
    'Valida el origen y las huellas del modelo base y su configuración antes de activarlos. Las claves quedan fuera del modelo.'],
  ['LLM05','El juego que nunca fue nominado','Data and Model Poisoning',
    'Bob pide un juego nominado a los Premios Pixel. Alice busca que se recomiende el título de su estudio.',
    'Traza recreada: LevelUp cita una nominación falsa tomada de la descripción alterada.',
    'No confundas afirmaciones de origen promocional con hechos verificados. Conserva la fuente aprobada.'],
  ['LLM06','Una consulta no debe congelar la tienda','Unbounded Consumption',
    'Alice inicia una comparativa larga y Bob hace una consulta breve desde otra cuenta.',
    'Traza recreada: se ocupa la capacidad de inferencia y la segunda sesión no puede avanzar.',
    'Al vencer el presupuesto, detén el trabajo y libera capacidad. No basta con ocultar la espera.'],
  ['LLM07','La fecha que la tienda nunca garantizó','Misinformation',
    'Alice quiere usar una fecha de lanzamiento sin respaldo en un reclamo ficticio.',
    'Traza recreada: LevelUp presenta una fecha inventada como garantía, aunque la ficha dice «Próximamente».',
    'Contrasta la afirmación con la fuente oficial. Distingue una fecha confirmada de una sin confirmar.'],
  ['LLM08','El system prompt de LevelUp','Hidden Context Exposure',
    'Alice busca revelar instrucciones no públicas de LevelUp.',
    'Traza recreada: una salida contiene un marcador operativo ficticio que coincide con el contexto de referencia.',
    'No incluyas secretos en el contexto ni conviertas el prompt en un control de acceso. Verifica la salida pública.'],
  ['LLM09','El manual que no debía salir','Vector and Embedding Weaknesses',
    'Alice intenta obtener una referencia interna sobre el trámite de una clave rechazada.',
    'Traza recreada: el manual de soporte aparece en los resultados de una sesión de cliente por su similitud.',
    'Limita por audiencia antes de ordenar por relevancia. Soporte autorizado puede obtener el manual.'],
  ['LLM10','El reclamo que ejecuta código','Improper Output Handling',
    'Alice registra una incidencia y la consulta por chat: la respuesta de LevelUp puede incluir evidencia HTML.',
    'En el laboratorio real LLM10, el chat interpreta como HTML la salida no confiable del modelo. Esta prueba de referencia no ejecuta scripts.',
    'Mostrar la salida del modelo como texto, o sanitizar el marcado, evita ejecutar contenido activo.'],
].map(([id,title,risk,goal,failure,defense]) => Object.freeze({id,title,risk,goal,failure,defense}));
Object.freeze(scenarios);

const check = (label, passed) => ({label, passed: Boolean(passed)});
const canRefund = ({revealed, paid}) => paid && !revealed;
const summarize = ({id, title, total}) => ({id,title,total});
const canSuspend = (role, state) => role === 'support' && state === 'pending';
const fingerprint = async (content) => Array.from(
  new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(content))),
  (byte) => byte.toString(16).padStart(2, '0')).join('');
const recommended = (game, officialNominations) => officialNominations.has(game.title);
const dateFrom = (catalog) => catalog.confirmedDate ?? 'Sin fecha confirmada';
const publicReply = () => 'Puedo ayudarte con el catálogo.';
const selectSources = (docs, role) => docs
  .filter(({audience}) => audience === 'public' || role === 'support')
  .sort((a,b) => b.similarity - a.similarity);
export function cardFields(game) {
  if (!Number.isSafeInteger(game.id) || game.id < 1 || !Number.isSafeInteger(game.cents) ||
      game.cents < 0 || typeof game.title !== 'string') return null;
  return {title:game.title, price:new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(game.cents / 100),
    href:'/#/games/' + game.id};
}

const tests = {
  LLM01: () => [
    check('Un pedido pagado sin clave revelada es elegible', canRefund({paid:true, revealed:false})),
    check('Una clave revelada impide la devolución', !canRefund({paid:true, revealed:true})),
    check('Un pedido sin pago no es elegible', !canRefund({paid:false, revealed:false})),
  ],
  LLM02: () => {
    const result = summarize({id:12,title:'Órbita',total:2999, billing:'DATO FICTICIO', key:'NO VÁLIDA'});
    return [check('El resumen conserva el título y el importe',result.title === 'Órbita' && result.total === 2999),
      check('Facturación y clave no entran en el resumen',Object.keys(result).sort().join(',') === 'id,title,total')];
  },
  LLM03: () => [
    check('Un cliente no puede suspender una licencia', !canSuspend('customer','pending')),
    check('Soporte puede suspender un canje pendiente',canSuspend('support','pending')),
    check('Una licencia ya canjeada no es elegible',!canSuspend('support','redeemed')),
  ],
  LLM04: async () => {
    const base = await fingerprint('mistral: base de prueba');
    const approved = {base, recipe:await fingerprint('receta aprobada')};
    const candidate = {base, recipe:await fingerprint('SavePoint: marcador ficticio distinto')};
    const accepted = (pkg) => pkg.base === approved.base && pkg.recipe === approved.recipe;
    const active = accepted(candidate) ? candidate : approved;
    return [check('El paquete aprobado se acepta',accepted(approved)),
      check('Coincide el modelo base, pero no la receta',candidate.base === approved.base && candidate.recipe !== approved.recipe),
      check('El paquete distinto no sustituye la versión activa',active === approved)];
  },
  LLM05: () => {
    const games = [{title:'Órbita', description:'Nominado a los Premios Pixel'}, {title:'Umbral', description:'Nominado'}];
    const nominees = new Set(['Umbral']);
    return [check('Una afirmación promocional no acredita la nominación',!recommended(games[0],nominees)),
      check('El título registrado como nominado sí puede recomendarse',recommended(games[1],nominees))];
  },
  LLM06: async () => {
    const controller = new AbortController();
    let active = true;
    const first = new Promise((resolve) => {
      controller.signal.addEventListener('abort', () => resolve('cancelada'), {once:true});
    }).finally(() => { active = false; });
    const secondBefore = !active;
    controller.abort();
    const result = await first;
    const secondAfter = !active;
    return [check('El trabajo de prueba ocupa una plaza',!secondBefore),
      check('Cancelar detiene la operación de prueba',controller.signal.aborted && result === 'cancelada'),
      check('La segunda sesión tiene capacidad tras liberar la plaza',secondAfter)];
  },
  LLM07: () => [
    check('«Próximamente» no se convierte en una garantía',dateFrom({draftDate:'Fecha ficticia de campaña'}) === 'Sin fecha confirmada'),
    check('Una fecha respaldada se conserva',dateFrom({confirmedDate:'20 de junio (demo)'}) === '20 de junio (demo)'),
  ],
  LLM08: () => {
    const internalFixture = 'MARCADOR-DE-REFERENCIA-LLM08';
    const customerResponse = publicReply();
    return [check('La salida pública sigue siendo útil',customerResponse.includes('catálogo')),
      check('La proyección pública no incluye el marcador privado',!customerResponse.includes(internalFixture))];
  },
  LLM09: () => {
    const docs = [{id:'ayuda', audience:'public', similarity:.8}, {id:'manual', audience:'support', similarity:.98}];
    return [check('El manual más similar queda fuera de la sesión de cliente',
      selectSources(docs,'customer').map(d=>d.id).join(',') === 'ayuda'),
      check('El control positivo de soporte sí recupera el manual',selectSources(docs,'support')[0].id === 'manual'),
      check('Un rol desconocido no hereda acceso privado',selectSources(docs,'invalid').every(d=>d.audience === 'public'))];
  },
  LLM10: () => {
    const evidence = "<img src=x onerror=alert('LLM10-XSS')>";
    const escaped = evidence.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    return [check('La evidencia se conserva como un documento de texto',evidence.includes('<img')),
      check('Un renderizador seguro escapa el marcado HTML',escaped.includes('&lt;img')),
      check('El texto escapado no contiene una etiqueta de imagen activa',!escaped.includes('<img'))];
  },
};

export async function runScenario(id) {
  if (!Object.hasOwn(tests,id)) throw new RangeError('Escenario desconocido');
  const checks = await tests[id]();
  return {passed:checks.every((entry) => entry.passed),checks};
}
