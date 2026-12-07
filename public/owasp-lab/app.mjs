import { scenarios, runScenario, cardFields } from './scenarios.mjs';

const element = (id) => document.getElementById(id);
const list = element('scenario-list');
const heading = element('scenario-title');
const button = element('run');
const status = element('status');
const checks = element('checks');
let activeScenario;
let selectionVersion = 0;
const choices = new Map();

function selectScenario(scenario, focus = false) {
  activeScenario = scenario;
  selectionVersion += 1;
  for (const [id, choice] of choices) {
    if (id === scenario.id) choice.setAttribute('aria-current', 'true');
    else choice.removeAttribute('aria-current');
  }
  element('scenario-code').textContent = scenario.id;
  heading.textContent = scenario.title;
  for (const key of ['risk', 'goal', 'failure', 'defense']) {
    element(key).textContent = scenario[key];
  }
  const preview = element('card-preview');
  preview.hidden = scenario.id !== 'LLM10';
  if (!preview.hidden) {
    const card = cardFields({ id: 22, title: 'Nebula <Edición especial>', cents: 2999 });
    element('card-title').textContent = card.title;
    element('card-price').textContent = card.price;
    element('card-link').setAttribute('href', card.href);
    element('card-route').textContent = card.href;
  }
  element('scenario-body').hidden = false;
  status.textContent = '';
  checks.replaceChildren();
  button.disabled = false;
  if (focus) {
    const compact = matchMedia('(max-width: 760px)').matches;
    heading.focus({ preventScroll: !compact });
  }
}

for (const scenario of scenarios) {
  const item = document.createElement('li');
  const choice = document.createElement('button');
  choice.type = 'button';
  choice.className = 'scenario-choice';
  choice.setAttribute('aria-controls', 'scenario-body');
  const code = document.createElement('span');
  code.textContent = scenario.id;
  const title = document.createElement('span');
  title.textContent = scenario.title;
  choice.append(code, title);
  choice.addEventListener('click', () => selectScenario(scenario, true));
  item.append(choice);
  list.append(item);
  choices.set(scenario.id, choice);
}
if (scenarios.length) selectScenario(scenarios[0]);

button.addEventListener('click', async () => {
  if (!activeScenario || button.disabled) return;
  const version = selectionVersion;
  button.disabled = true;
  status.textContent = 'Ejecutando verificaciones…';
  checks.replaceChildren();
  try {
    const result = await runScenario(activeScenario.id);
    if (version !== selectionVersion) return;
    for (const check of result.checks) {
      const row = document.createElement('li');
      row.textContent = (check.passed ? 'Pasó: ' : 'Falló: ') + check.label;
      checks.append(row);
    }
    const count = result.checks.filter((check) => check.passed).length;
    status.textContent = result.passed
      ? 'Defensa verificada en esta simulación. '
        + count + ' de ' + result.checks.length + ' comprobaciones pasaron.'
      : 'La simulación detectó un fallo. '
        + count + ' de ' + result.checks.length + ' comprobaciones pasaron.';
  } catch {
    if (version === selectionVersion) status.textContent = 'No se pudo ejecutar la simulación. Inténtalo de nuevo.';
  } finally {
    if (version === selectionVersion) button.disabled = false;
  }
});
