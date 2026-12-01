// LoRA Lab - painel
'use strict';

const S = {
  projects: [], characters: [], studio: {}, paths: {}, settings: {},
  pid: null, project: null, lore: [], pages: [], context: null,
  sub: 'overview', doc: { lore: null, pagina: null }, editing: { lore: false, pagina: false },
  charForm: null, step: 1, lora: null, jobTimer: null,
};

// ------------------------------------------------------------ utilidades
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Lab': '1' }, body: JSON.stringify(body),
  };
  let r, data;
  try {
    r = await fetch(path, opt);
    data = await r.json();
  } catch (e) {
    throw new Error('O servidor do Lab não respondeu. Ele está aberto?');
  }
  if (!r.ok || data.ok === false) throw new Error(data.message || `Erro ${r.status}`);
  return data;
}

function toast(msg, err) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast show' + (err ? ' err' : '');
  clearTimeout(t._h);
  t._h = setTimeout(() => (t.className = 'toast'), err ? 6000 : 2600);
}

async function run(fn, btn) {
  if (btn) btn.disabled = true;
  try { return await fn(); } catch (e) { toast(e.message, true); } finally { if (btn) btn.disabled = false; }
}

function ago(ts) {
  if (!ts) return '';
  const s = Date.now() / 1000 - ts;
  if (s < 60) return 'agora';
  if (s < 3600) return `há ${Math.floor(s / 60)} min`;
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`;
  return new Date(ts * 1000).toLocaleDateString('pt-BR');
}

function fmtChars(n) {
  n = n || 0;
  return n < 1000 ? `${n} caracteres` : `${(n / 1000).toFixed(n < 10000 ? 1 : 0).replace('.', ',')} mil caracteres`;
}

function copyText(text) {
  navigator.clipboard.writeText(text).then(() => toast('Copiado.'), () => toast('Não consegui copiar.', true));
}

function openModal(title, html) {
  $('modal-title').textContent = title;
  $('modal-body').innerHTML = html;
  $('modal').style.display = 'flex';
}
function closeModal() { $('modal').style.display = 'none'; }

function readAsDataURL(file) {
  return new Promise((ok, fail) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = fail;
    r.readAsDataURL(file);
  });
}

function openFolder(where) {
  run(() => api('/api/open', { where, project: S.pid }));
}

// markdown simples, com [[links]] entre páginas de lore e fichas
function md(src) {
  const lines = esc(src || '').split('\n');
  let out = [], list = false, para = [];
  const flush = () => { if (para.length) { out.push('<p>' + para.join('<br>') + '</p>'); para = []; } };
  const inline = s => s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\*([^*]+)\*/g, '<i>$1</i>')
    .replace(/\[\[([^\]]+)\]\]/g, (m, name) => {
      const hit = findLink(name);
      return `<span class="wl${hit ? '' : ' missing'}" data-link="${name}" title="${hit ? 'Abrir' : 'Não existe ainda: clique para criar'}">${name}</span>`;
    });
  for (const raw of lines) {
    const l = raw.trimEnd();
    const h = l.match(/^(#{1,3}) (.*)/);
    const li = l.match(/^\s*[-*] (.*)/);
    if (h) { flush(); if (list) { out.push('</ul>'); list = false; } out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); }
    else if (li) { flush(); if (!list) { out.push('<ul>'); list = true; } out.push('<li>' + inline(li[1]) + '</li>'); }
    else if (l.startsWith('&gt; ')) { flush(); out.push('<blockquote>' + inline(l.slice(5)) + '</blockquote>'); }
    else if (!l.trim()) { flush(); if (list) { out.push('</ul>'); list = false; } }
    else { if (list) { out.push('</ul>'); list = false; } para.push(inline(l)); }
  }
  flush();
  if (list) out.push('</ul>');
  return out.join('\n');
}

function plain(s) { return String(s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim(); }

function findLink(name) {
  const n = plain(name);
  const doc = S.lore.find(d => plain(d.title) === n) || S.pages.find(d => plain(d.title) === n);
  if (doc) return { kind: S.lore.includes(doc) ? 'lore' : 'pagina', id: doc.id };
  // nome inteiro, apelido ou primeiro nome ('Ana' acha 'Ana Silva'), como no preparo do dataset
  const first = c => { const p = plain(c.name).split(/\s+/); return p.length > 1 && p[0].length >= 3 ? p[0] : ''; };
  const c = S.characters.find(c => plain(c.name) === n || first(c) === n || (c.aliases || []).some(a => plain(a) === n));
  return c ? { kind: 'char', id: c.id } : null;
}

document.addEventListener('click', e => {
  const wl = e.target.closest('.wl');
  if (!wl) return;
  const name = wl.dataset.link;
  const hit = findLink(name);
  if (!hit) {
    showSub('lore');
    newDoc('lore', name);
  } else if (hit.kind === 'char') {
    showSub('characters');
    editCharacter(hit.id);
  } else {
    showSub(hit.kind === 'lore' ? 'lore' : 'pages');
    openDoc(hit.kind, hit.id);
  }
});

// ------------------------------------------------------------ estado geral
async function loadState() {
  const d = await api('/api/state');
  S.projects = d.projects; S.characters = d.characters; S.studio = d.studio; S.paths = d.paths;
  S.settings = d.settings || {};
  applySettings();
  const chip = $('studio-chip');
  chip.textContent = d.studio.online ? '● Studio conectado' : '● Studio fechado';
  chip.className = 'chip ' + (d.studio.online ? 'on' : 'off');
  chip.title = d.studio.online ? `IA pelo AI Studio em ${d.studio.url}`
    : `Abra o AI Studio (${d.studio.url}) para usar o assistente e o auxiliar de páginas. O resto funciona sem ele.`;
  renderProjectList();
}

function applySettings() {
  const cfg = S.settings || {};
  const name = cfg.lab_name || 'LoRA Lab';
  document.title = name;
  if ($('lab-brand-name')) $('lab-brand-name').textContent = '🎨 ' + name;
  if ($('lp-input') && cfg.input_path_hint) $('lp-input').placeholder = 'ex.: ' + cfg.input_path_hint;
  document.querySelectorAll('.drive-path-hint').forEach(el => {
    el.textContent = cfg.drive_path_hint || 'datasets/processed';
  });
  document.querySelectorAll('.notebook-path-hint').forEach(el => {
    el.textContent = cfg.notebook_path || 'notebooks/Treinar_LoRA_Colab.ipynb';
  });
}

function openSettings() {
  const cfg = S.settings || {};
  openModal('Configurações do Lab', `
    <div class="form-grid">
      <label>Nome do painel<input id="cfg-name" value="${esc(cfg.lab_name || '')}" maxlength="80"></label>
      <label>Trigger padrão de estilo<input id="cfg-trig" value="${esc(cfg.default_style_trigger || 'my_style')}" maxlength="40"></label>
      <label>Sufixo padrão de personagem<input id="cfg-suffix" value="${esc(cfg.character_trigger_suffix ?? '_char')}" maxlength="20" placeholder="ex.: _char"></label>
      <label>URL do AI Studio (vazio = padrão)<input id="cfg-studio" value="${esc(cfg.studio_url || '')}" placeholder="http://127.0.0.1:9090"></label>
      <label>Pasta de desenhos (dica)<input id="cfg-input-hint" value="${esc(cfg.input_path_hint || '')}" placeholder="datasets/raw"></label>
      <label>Pasta no Google Drive (dica)<input id="cfg-drive-hint" value="${esc(cfg.drive_path_hint || '')}" placeholder="datasets/processed"></label>
      <label class="wide">Caminho do notebook Colab<input id="cfg-nb" value="${esc(cfg.notebook_path || '')}" placeholder="notebooks/Treinar_LoRA_Colab.ipynb"></label>
      <label class="wide">Presets de estilo (JSON)
        <textarea id="cfg-presets" rows="5">${esc(JSON.stringify(cfg.style_presets || {}, null, 2))}</textarea></label>
      <label class="wide">Referências de estilo (JSON)
        <textarea id="cfg-refs" rows="6">${esc(JSON.stringify(cfg.style_references || {}, null, 2))}</textarea></label>
      <div class="wide row">
        <button class="btn accent" onclick="saveSettingsForm(this)">Salvar configurações</button>
        <span class="spacer"></span>
        <button class="btn danger" onclick="resetSettingsForm(this)">Restaurar padrões</button>
      </div>
    </div>`);
}

function saveSettingsForm(btn) {
  run(async () => {
    let presets = {}, refs = {};
    try { presets = JSON.parse($('cfg-presets').value || '{}'); } catch (e) { throw new Error('Presets JSON inválido: ' + e.message); }
    try { refs = JSON.parse($('cfg-refs').value || '{}'); } catch (e) { throw new Error('Referências JSON inválido: ' + e.message); }
    const d = await api('/api/settings', {
      lab_name: $('cfg-name').value,
      default_style_trigger: $('cfg-trig').value,
      character_trigger_suffix: $('cfg-suffix').value,
      studio_url: $('cfg-studio').value,
      input_path_hint: $('cfg-input-hint').value,
      drive_path_hint: $('cfg-drive-hint').value,
      notebook_path: $('cfg-nb').value,
      style_presets: presets,
      style_references: refs,
    });
    S.settings = d.settings;
    applySettings();
    loraModeChanged();
    closeModal();
    await loadState();
    toast('Configurações salvas.');
  }, btn);
}

function resetSettingsForm(btn) {
  if (!confirm('Restaurar todas as configurações para o padrão?')) return;
  run(async () => {
    const d = await api('/api/settings', { action: 'reset' });
    S.settings = d.settings;
    applySettings();
    loraModeChanged();
    closeModal();
    await loadState();
    toast('Padrões restaurados.');
  }, btn);
}

function showMain(which) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.main === which));
  $('main-projects').style.display = which === 'projects' ? 'flex' : 'none';
  $('main-lora').style.display = which === 'lora' ? 'block' : 'none';
  if (which === 'lora') loadLora();
  try { localStorage.setItem('lab.main', which); } catch (e) { /* sem armazenamento */ }
}

// ------------------------------------------------------------ projetos
function renderProjectList() {
  $('project-list').innerHTML = S.projects.map(p => `
    <div class="project-item${p.id === S.pid ? ' active' : ''}" onclick="selectProject('${p.id}')">
      <div class="name">${esc(p.name)}</div>
      <div class="meta">${p.characters.length} personagens · ${p.attachments.length} anexos · ${ago(p.updated)}</div>
    </div>`).join('') || '<div class="muted small" style="padding:8px">Nenhum projeto ainda.</div>';
}

async function selectProject(pid) {
  S.pid = pid;
  S.doc = { lore: null, pagina: null };
  S.editing = { lore: false, pagina: false };
  try { localStorage.setItem('lab.project', pid); } catch (e) { /* ok */ }
  await refreshProject();
  renderProjectList();
  showSub(S.sub);
}

async function refreshProject() {
  const d = await api('/api/project?id=' + encodeURIComponent(S.pid));
  S.project = d.project; S.lore = d.lore; S.pages = d.pages; S.context = d.context;
  const i = S.projects.findIndex(p => p.id === d.project.id);
  if (i >= 0) S.projects[i] = d.project;
  renderProjectList();
  $('project-empty').style.display = 'none';
  $('project-body').style.display = 'block';
  const p = S.project;
  $('p-title').textContent = p.name;
  $('p-sub').textContent = `${p.characters.length} personagens · ${S.lore.length} páginas de lore · ${S.pages.length} roteiros · ${p.attachments.length} anexos`;
  const pct = Math.min(100, Math.round(S.context.chars / 90000 * 100));
  $('p-context').innerHTML = `Contexto da IA: ${fmtChars(S.context.chars)} (${pct}%)`
    + `<div class="meter"><div style="width:${pct}%"></div></div>`
    + (S.context.left_out.length ? `<div style="color:var(--danger)">Não coube: ${esc(S.context.left_out.join(', '))}</div>` : '');
  $('pf-name').value = p.name;
  $('pf-style').value = p.style_trigger || '';
  $('pf-desc').value = p.description || '';
  $('pf-instr').value = p.instructions || '';
}

function newProject() {
  openModal('Novo projeto', `
    <div class="form-grid">
      <label class="wide">Nome<input id="np-name" placeholder="Minha História, Projeto HQ..." maxlength="80"></label>
      <label class="wide">Sobre (opcional)<textarea id="np-desc" rows="4"></textarea></label>
      <div class="wide"><button class="btn accent" onclick="createProject(this)">Criar</button></div>
    </div>`);
  setTimeout(() => $('np-name').focus(), 50);
}

function createProject(btn) {
  run(async () => {
    const d = await api('/api/project', { action: 'save', name: $('np-name').value, description: $('np-desc').value });
    closeModal();
    await loadState();
    S.sub = 'overview';
    await selectProject(d.project.id);
  }, btn);
}

function saveProject() {
  run(async () => {
    await api('/api/project', {
      action: 'save', id: S.pid, name: $('pf-name').value, style_trigger: $('pf-style').value,
      description: $('pf-desc').value, instructions: $('pf-instr').value,
    });
    await refreshProject();
    renderProjectList();
    toast('Projeto salvo.');
  });
}

function deleteProject() {
  const name = S.project.name;
  if (!confirm(`Apagar o projeto "${name}" com lore, roteiros, anexos e conversa?\n\nAs fichas de personagem continuam no Studio.`)) return;
  run(async () => {
    await api('/api/project', { action: 'delete', id: S.pid });
    S.pid = null; S.project = null;
    $('project-body').style.display = 'none';
    $('project-empty').style.display = 'block';
    await loadState();
    toast('Projeto apagado.');
  });
}

function showContext() {
  run(async () => {
    const d = await api('/api/context?project=' + encodeURIComponent(S.pid));
    openModal('O que a IA recebe neste projeto', `<p class="muted small">${d.chars} caracteres. Anexos desafixados ficam de fora.</p><pre>${esc(d.text)}</pre>`);
  });
}

// sub-abas
document.querySelectorAll('#subtabs button').forEach(b => b.addEventListener('click', () => showSub(b.dataset.sub)));

function showSub(sub) {
  S.sub = sub;
  document.querySelectorAll('#subtabs button').forEach(b => b.classList.toggle('active', b.dataset.sub === sub));
  document.querySelectorAll('.sub').forEach(el => (el.style.display = el.id === 'sub-' + sub ? 'block' : 'none'));
  if (!S.project) return;
  if (sub === 'attachments') renderAttachments();
  if (sub === 'characters') renderCharacters();
  if (sub === 'lore') renderDocs('lore');
  if (sub === 'pages') renderDocs('pagina');
  if (sub === 'chat') loadChat();
}

// ------------------------------------------------------------ anexos
const ATT_INFO = {
  file: { ico: '📄', ph: '', hint: 'Escolha arquivos (.md, .txt, .pdf, .docx, imagens, código). Ficam guardados dentro do projeto.' },
  folder: { ico: '📁', ph: 'H:\\Meu Drive\\Projetos\\Roteiros', hint: 'Pasta deste PC. Para o Google Drive, use a pasta sincronizada (ex.: H:\\Meu Drive\\...). O Lab lê os textos de novo quando você clica em ↻.' },
  github: { ico: '🐙', ph: 'https://github.com/dono/repositorio  (ou .../tree/main/lore)', hint: 'Lê o README e os .md/.txt do repositório (ou de uma subpasta). Repositório privado: coloque GITHUB_TOKEN no ~/.env.' },
  url: { ico: '🔗', ph: 'https://...', hint: 'Guarda o texto da página. Documento do Google Docs compartilhado como "qualquer pessoa com o link" também funciona.' },
};

function attTypeChanged() {
  const t = $('att-type').value;
  const info = ATT_INFO[t];
  $('att-source').placeholder = info.ph;
  $('att-source').style.display = t === 'file' ? 'none' : '';
  $('att-btn').textContent = t === 'file' ? 'Escolher arquivos' : 'Anexar';
  $('att-hint').textContent = info.hint;
}

function addAttachment() {
  const type = $('att-type').value;
  if (type === 'file') return $('att-file').click();
  const btn = $('att-btn');
  run(async () => {
    btn.textContent = 'Lendo...';
    const d = await api('/api/attachment', { action: 'add', project: S.pid, type, source: $('att-source').value, name: $('att-name').value });
    $('att-source').value = ''; $('att-name').value = '';
    await afterAttachment(d.attachment);
  }, btn).finally(() => attTypeChanged());
}

async function uploadFiles(files) {
  for (const f of files) {
    if (f.size > 25 * 1024 * 1024) { toast(`${f.name}: grande demais (máx. 25 MB).`, true); continue; }
    await run(async () => {
      toast(`Anexando ${f.name}...`);
      const data = await readAsDataURL(f);
      const d = await api('/api/attachment', { action: 'add', project: S.pid, type: 'file', source: f.name, name: $('att-name').value, data });
      await afterAttachment(d.attachment);
    });
  }
  $('att-file').value = '';
  $('att-name').value = '';
}

async function afterAttachment(a) {
  if (a.status === 'erro') toast(`Anexado, mas não consegui ler: ${a.detail}`, true);
  else toast(`Anexado: ${a.name}`);
  await refreshProject();
  renderAttachments();
}

function renderAttachments() {
  attTypeChanged();
  const list = S.project.attachments;
  $('att-list').innerHTML = list.map(a => {
    const info = ATT_INFO[a.type] || ATT_INFO.url;
    const st = a.status === 'ok' ? `<span class="st ok">${esc(a.detail || 'lido')} · ${fmtChars(a.chars)} · ${ago(a.updated)}</span>`
      : `<span class="st ${esc(a.status)}">${a.status === 'erro' ? '✖ ' : ''}${esc(a.detail || a.status)}</span>`;
    return `<div class="att${a.pinned ? '' : ' unpinned'}">
      <div class="ico">${info.ico}</div>
      <div><div class="title">${esc(a.name)}</div>
        <div class="src">${esc(a.type === 'file' ? a.source + ' · ' + Math.round((a.size || 0) / 1024) + ' KB' : a.source)}</div>${st}</div>
      <div class="row">
        <button class="mini-btn${a.pinned ? ' accent' : ''}" title="Fixado: entra no contexto da IA" onclick="togglePin('${a.id}', ${!a.pinned})">📌 ${a.pinned ? 'Fixado' : 'Solto'}</button>
        <button class="mini-btn" title="Ver o texto lido" onclick="viewAttachment('${a.id}')">👁</button>
        ${a.type === 'file' ? `<a class="mini-btn" title="Baixar" href="/api/attachment/file?project=${encodeURIComponent(S.pid)}&id=${encodeURIComponent(a.id)}">⬇</a>` : ''}
        <button class="mini-btn" title="Ler de novo" onclick="refreshAttachment('${a.id}', this)">↻</button>
        <button class="mini-btn" title="Remover" onclick="deleteAttachment('${a.id}')">✕</button>
      </div></div>`;
  }).join('') || '<div class="muted small">Nenhum anexo ainda.</div>';
}

function togglePin(id, pinned) {
  run(async () => { await api('/api/attachment', { action: 'update', project: S.pid, id, pinned }); await refreshProject(); renderAttachments(); });
}
function refreshAttachment(id, btn) {
  run(async () => {
    const d = await api('/api/attachment', { action: 'refresh', project: S.pid, id });
    toast(d.attachment.status === 'ok' ? 'Atualizado.' : 'Erro: ' + d.attachment.detail, d.attachment.status !== 'ok');
    await refreshProject(); renderAttachments();
  }, btn);
}
function deleteAttachment(id) {
  const a = S.project.attachments.find(x => x.id === id);
  if (!confirm(`Remover o anexo "${a.name}" do projeto?` + (a.type === 'file' ? '\nO arquivo guardado no projeto será apagado.' : '\nA pasta/link original não é mexida.'))) return;
  run(async () => { await api('/api/attachment', { action: 'delete', project: S.pid, id }); await refreshProject(); renderAttachments(); });
}
function viewAttachment(id) {
  run(async () => {
    const d = await api(`/api/attachment/text?project=${encodeURIComponent(S.pid)}&id=${encodeURIComponent(id)}`);
    const a = S.project.attachments.find(x => x.id === id);
    openModal(a.name, `<p class="muted small">${d.total} caracteres${d.total > d.text.length ? ' (mostrando o começo)' : ''}.</p><pre>${esc(d.text || '(sem texto)')}</pre>`);
  });
}

(function setupDrop() {
  const drop = $('att-drop');
  ['dragover', 'dragenter'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => { if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files); });
})();

// ------------------------------------------------------------ personagens
function charCard(c, inProject) {
  const img = (c.images || [])[0];
  return `<div class="char">
    ${img ? `<img src="/api/char/img/${encodeURIComponent(img)}" alt="">` : '<div class="noimg">👤</div>'}
    <div class="info"><div class="name">${esc(c.name)}</div>
      <div class="look">${esc(c.look || c.notes || 'Sem descrição')}</div>
      ${c.trigger ? `<div class="small muted">LoRA: ${esc(c.lora || '—')} · ${esc(c.trigger)}</div>` : ''}
      <div class="acts">
        <button class="mini-btn" onclick="editCharacter('${c.id}')">Editar</button>
        ${inProject ? `<button class="mini-btn" onclick="linkChar('${c.id}', false)">Tirar do projeto</button>`
                    : `<button class="mini-btn accent" onclick="linkChar('${c.id}', true)">+ Projeto</button>`}
      </div></div></div>`;
}

function renderCharacters() {
  const ids = S.project.characters;
  const inP = S.characters.filter(c => ids.includes(c.id));
  const outP = S.characters.filter(c => !ids.includes(c.id));
  $('char-in').innerHTML = inP.map(c => charCard(c, true)).join('') || '<div class="muted small">Nenhum personagem neste projeto.</div>';
  $('char-out').innerHTML = outP.map(c => charCard(c, false)).join('') || '<div class="muted small">Nenhuma outra ficha.</div>';
  renderCharForm();
}

function linkChar(id, linked) {
  run(async () => { await api('/api/character', { action: 'link', project: S.pid, id, linked }); await refreshProject(); renderCharacters(); });
}

function editCharacter(id) {
  const c = id ? S.characters.find(x => x.id === id) : null;
  S.charForm = { id: c ? c.id : null, images: c ? [...(c.images || [])] : [], remove: [], add: [] };
  renderCharForm(c);
  $('char-form').scrollIntoView({ behavior: 'smooth' });
}

function renderCharForm(c) {
  const f = S.charForm;
  if (!f) { $('char-form').innerHTML = ''; return; }
  c = c || S.characters.find(x => x.id === f.id) || {};
  if (!$('cf-name')) {
    $('char-form').innerHTML = `
      <div class="form-grid" style="margin-top:12px">
        <label>Nome<input id="cf-name" maxlength="60"></label>
        <label>Apelidos (separados por vírgula)<input id="cf-aliases"></label>
        <label class="wide">Aparência em inglês (vai para os prompts de imagem e legendas)
          <textarea id="cf-look" rows="3" placeholder="young man, glasses, spiky light hair, black school uniform"></textarea></label>
        <label class="wide">Notas (personalidade, história, relações)<textarea id="cf-notes" rows="3"></textarea></label>
        <label>Palavra de ativação da LoRA<input id="cf-trigger" placeholder="personagem_char"></label>
        <label>Imagens de referência (até 4)<input type="file" accept="image/png,image/jpeg,image/webp" multiple onchange="charAddImages(this.files)"></label>
        <div class="wide thumbs" id="cf-thumbs"></div>
        <div class="wide row">
          <button class="btn accent" onclick="saveCharacter(this)">Salvar ficha</button>
          <button class="btn" onclick="S.charForm=null; renderCharForm()">Cancelar</button>
          <span class="spacer"></span>
          <button class="btn danger" id="cf-del" onclick="deleteCharacter()">Apagar ficha</button>
        </div>
      </div>`;
  }
  $('cf-name').value = c.name || '';
  $('cf-aliases').value = (c.aliases || []).join(', ');
  $('cf-look').value = c.look || '';
  $('cf-notes').value = c.notes || '';
  $('cf-trigger').value = c.trigger || '';
  $('cf-del').style.display = f.id ? '' : 'none';
  renderThumbs();
}

function renderThumbs() {
  const f = S.charForm;
  const kept = f.images.filter(n => !f.remove.includes(n));
  $('cf-thumbs').innerHTML = kept.map(n => `<div class="t"><img src="/api/char/img/${encodeURIComponent(n)}"><button class="mini-btn" onclick="S.charForm.remove.push('${n}'); renderThumbs()">✕</button></div>`).join('')
    + f.add.map((u, i) => `<div class="t"><img src="${u}"><button class="mini-btn" onclick="S.charForm.add.splice(${i},1); renderThumbs()">✕</button></div>`).join('');
}

async function charAddImages(files) {
  for (const file of files) S.charForm.add.push(await readAsDataURL(file));
  renderThumbs();
}

function saveCharacter(btn) {
  const f = S.charForm;
  run(async () => {
    await api('/api/character', {
      action: 'save', id: f.id, project: S.pid, name: $('cf-name').value, aliases: $('cf-aliases').value,
      look: $('cf-look').value, notes: $('cf-notes').value, trigger: $('cf-trigger').value,
      new_images: f.add, remove_images: f.remove,
    });
    S.charForm = null;
    $('char-form').innerHTML = '';
    await loadState(); await refreshProject(); renderCharacters();
    toast('Ficha salva (também aparece no AI Studio).');
  }, btn);
}

function deleteCharacter() {
  const c = S.characters.find(x => x.id === S.charForm.id);
  if (!confirm(`Apagar a ficha "${c.name}"? Ela some também do AI Studio e de todos os projetos.`)) return;
  run(async () => {
    await api('/api/character', { action: 'delete', id: c.id });
    S.charForm = null; $('char-form').innerHTML = '';
    await loadState(); await refreshProject(); renderCharacters();
  });
}

// ------------------------------------------------------------ lore e roteiros de página
const DOCS = {
  lore: { el: 'sub-lore', list: () => S.lore, label: 'página de lore', newTitle: '+ Nova página',
    tpl: 'tags: lugar\n\nEscreva aqui. Use [[Nome]] para ligar a outra página ou a um personagem.' },
  pagina: { el: 'sub-pages', list: () => S.pages, label: 'roteiro', newTitle: '+ Novo roteiro',
    tpl: 'tags: capítulo 1\n\nQUADRO 1 — (plano geral) Descrição da cena.\n[[Personagem]]: Fala do personagem.\nSFX: BOOM\n\nQUADRO 2 — ...' },
};

function renderDocs(kind) {
  const cfg = DOCS[kind];
  const list = cfg.list();
  const cur = S.doc[kind];
  const el = $(cfg.el);
  el.innerHTML = `<div class="doc-layout">
    <div><div class="row" style="margin-bottom:8px"><button class="btn accent" onclick="newDoc('${kind}')">${cfg.newTitle}</button></div>
      <input placeholder="Filtrar..." oninput="filterDocs('${kind}', this.value)" style="margin-bottom:8px">
      <div class="doc-list" id="dl-${kind}">${list.map(d => `
        <div class="doc-item${cur && cur.id === d.id ? ' active' : ''}" data-q="${esc(plain(d.title + ' ' + d.tags.join(' ')))}" onclick="openDoc('${kind}', '${d.id}')">
          <div>${esc(d.title)}</div>${d.tags.length ? `<div class="tags">${esc(d.tags.join(' · '))}</div>` : ''}</div>`).join('')
        || `<div class="muted small">Nenhum(a) ${cfg.label} ainda.</div>`}</div></div>
    <div id="dv-${kind}">${cur ? '' : `<div class="muted">Escolha ou crie um(a) ${cfg.label}.${kind === 'pagina'
      ? ' Com o Studio aberto, o botão "✨ Prompts por quadro" transforma o roteiro em prompts de imagem com as fichas do projeto.' : ''}</div>`}</div></div>`;
  if (cur) renderDocView(kind);
}

function filterDocs(kind, q) {
  q = plain(q);
  document.querySelectorAll(`#dl-${kind} .doc-item`).forEach(el => (el.style.display = el.dataset.q.includes(q) ? '' : 'none'));
}

function newDoc(kind, title) {
  S.doc[kind] = { id: null, title: title || '', tags: [], body: '' };
  S.editing[kind] = true;
  renderDocs(kind);
}

async function openDoc(kind, id) {
  await run(async () => {
    const d = await api(`/api/doc?project=${encodeURIComponent(S.pid)}&kind=${kind}&id=${encodeURIComponent(id)}`);
    S.doc[kind] = d.doc;
    S.editing[kind] = false;
    renderDocs(kind);
  });
}

function renderDocView(kind) {
  const d = S.doc[kind];
  const box = $('dv-' + kind);
  if (S.editing[kind]) {
    box.innerHTML = `<div class="doc-edit">
      <div class="bar"><input id="de-title-${kind}" placeholder="Título" value="${esc(d.title)}" style="flex:2">
        <input id="de-tags-${kind}" placeholder="etiquetas, separadas por vírgula" value="${esc(d.tags.join(', '))}" style="flex:1"></div>
      <textarea id="de-body-${kind}" placeholder="${esc(DOCS[kind].tpl)}">${esc(d.body)}</textarea>
      <div class="row" style="margin-top:8px">
        <button class="btn accent" onclick="saveDoc('${kind}', this)">Salvar</button>
        ${d.id ? `<button class="btn" onclick="S.editing['${kind}']=false; renderDocView('${kind}')">Cancelar</button>` : ''}
        <span class="muted small">Markdown: # título, **negrito**, - lista, [[Link]]. Ctrl+S salva.</span>
      </div></div>`;
    const ta = $('de-body-' + kind);
    ta.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); saveDoc(kind); } });
    ($('de-title-' + kind).value ? ta : $('de-title-' + kind)).focus();
    return;
  }
  box.innerHTML = `<div class="card">
    <div class="row"><h2 style="font-size:19px">${esc(d.title)}</h2><span class="spacer"></span>
      ${kind === 'pagina' ? `<button class="btn accent" onclick="assistPage(this)">✨ Prompts por quadro</button>` : ''}
      <button class="btn" onclick="S.editing['${kind}']=true; renderDocView('${kind}')">Editar</button>
      <button class="btn danger" onclick="deleteDoc('${kind}')">Apagar</button></div>
    ${d.tags.length ? `<div class="muted small">${esc(d.tags.join(' · '))}</div>` : ''}
    <div class="md">${md(d.body)}</div>
    <div id="assist-out"></div></div>`;
}

function saveDoc(kind, btn) {
  const d = S.doc[kind];
  run(async () => {
    const r = await api('/api/doc', {
      action: 'save', project: S.pid, kind, id: d.id, title: $('de-title-' + kind).value,
      tags: $('de-tags-' + kind).value, body: $('de-body-' + kind).value,
    });
    S.doc[kind] = r.doc; S.editing[kind] = false;
    await refreshProject();
    renderDocs(kind);
    toast('Salvo.');
  }, btn);
}

function deleteDoc(kind) {
  const d = S.doc[kind];
  if (!confirm(`Apagar "${d.title}"?`)) return;
  run(async () => {
    await api('/api/doc', { action: 'delete', project: S.pid, kind, id: d.id });
    S.doc[kind] = null;
    await refreshProject();
    renderDocs(kind);
  });
}

function assistPage(btn) {
  const out = $('assist-out');
  out.innerHTML = '<p class="muted small" style="margin-top:10px">Pedindo ao AI Studio...</p>';
  run(async () => {
    const r = await api('/api/pages/assist', { project: S.pid, id: S.doc.pagina.id });
    const res = r.result || {};
    const panels = res.panels || res.prompts || [];
    if (!panels.length) {
      out.innerHTML = `<pre>${esc(JSON.stringify(res, null, 2))}</pre>`;
      return;
    }
    const all = panels.map((p, i) => `Quadro ${i + 1}: ${p.prompt || p.text || JSON.stringify(p)}`).join('\n\n');
    out.innerHTML = `<div class="row" style="margin-top:12px"><b>Prompts por quadro</b><span class="spacer"></span>
      <button class="mini-btn" id="copy-all">Copiar tudo</button>
      <a class="mini-btn" href="${esc(S.studio.url)}" target="_blank" rel="noopener">Abrir o Studio</a></div>
      <div class="panels">${panels.map((p, i) => `<div class="panel-card"><div class="h">Quadro ${i + 1}${p.title ? ' — ' + esc(p.title) : ''}</div>${esc(p.prompt || p.text || JSON.stringify(p))}</div>`).join('')}</div>`;
    $('copy-all').onclick = () => copyText(all);
  }, btn).then(() => { if (out.textContent.startsWith('Pedindo')) out.innerHTML = ''; });
}

// ------------------------------------------------------------ assistente
async function loadChat() {
  await run(async () => {
    const d = await api('/api/chat?project=' + encodeURIComponent(S.pid));
    renderChat(d.messages);
  });
}

function renderChat(msgs) {
  const log = $('chat-log');
  log.innerHTML = msgs.length ? msgs.map(m => m.role === 'user'
    ? `<div class="msg user">${esc(m.content)}</div>`
    : `<div class="msg assistant"><div class="md">${md(m.content)}</div><div class="by">${esc(m.model || '')}</div></div>`).join('')
    : `<div class="muted small">O assistente já conhece a descrição, os personagens, a lore e os anexos fixados de <b>${esc(S.project.name)}</b>. A IA vem do AI Studio (rodízio de provedores).</div>`;
  log.scrollTop = log.scrollHeight;
}

function sendChat() {
  const ta = $('chat-msg');
  const text = ta.value.trim();
  if (!text) return;
  const log = $('chat-log');
  if (!log.querySelector('.msg')) log.innerHTML = '';
  log.insertAdjacentHTML('beforeend', `<div class="msg user">${esc(text)}</div><div class="msg assistant" id="pending"><span class="muted">Pensando...</span></div>`);
  log.scrollTop = log.scrollHeight;
  ta.value = '';
  run(async () => {
    try {
      await api('/api/chat', { project: S.pid, message: text });
      await loadChat();
    } catch (e) {
      $('pending')?.remove();
      ta.value = text;
      throw e;
    }
  }, $('chat-send'));
}

$('chat-msg').addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) sendChat(); });

function clearChat() {
  if (!confirm('Limpar a conversa deste projeto? (A lore e os anexos continuam.)')) return;
  run(async () => { await api('/api/chat', { action: 'clear', project: S.pid }); renderChat([]); });
}

// ------------------------------------------------------------ LoRA
document.querySelectorAll('#stepper li').forEach(li => li.addEventListener('click', () => showStep(+li.dataset.step)));

function showStep(n) {
  S.step = n;
  document.querySelectorAll('#stepper li').forEach(li => li.classList.toggle('active', +li.dataset.step === n));
  for (let i = 1; i <= 4; i++) $('step-' + i).style.display = i === n ? 'block' : 'none';
  if (n === 2) loadDataset();
  if (n === 3) updateTrainSnippet();
}

async function loadLora() {
  await run(async () => {
    S.lora = await api('/api/lora/state');
    const L = S.lora;
    $('lp-venv').textContent = L.venv ? 'Ambiente Python pronto (o mesmo do .bat).' : 'Na primeira vez o Lab cria o ambiente Python fora do Drive e instala OpenCV e Pillow (alguns minutos).';
    $('lp-char').innerHTML = S.characters.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
    const opts = L.datasets.map(d => `<option value="${d.trigger}">${esc(d.trigger)} (${d.images} imagens)</option>`).join('') || '<option value="">(nenhum dataset ainda)</option>';
    for (const id of ['ld-select', 'lt-select']) {
      const keep = $(id).value;
      $(id).innerHTML = opts;
      if (keep && L.datasets.some(d => d.trigger === keep)) $(id).value = keep;
    }
    const charOpts = '<option value="">(só copiar)</option>' + S.characters.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
    $('lu-list').innerHTML = L.outputs.map((o, i) => `<div class="lora-out">
        <div><b>${esc(o.name)}</b><div class="small muted">${o.mb} MB · ${ago(o.updated)}</div></div>
        <select id="lu-char-${i}">${charOpts}</select>
        <input id="lu-trig-${i}" value="${esc(o.name.replace(/\.safetensors$/, ''))}" title="Palavra de ativação">
        <input id="lu-w-${i}" type="number" step="0.05" min="-2" max="2" value="0.8" title="Peso">
        <button class="btn accent" onclick="installLora(${i}, this)">Instalar</button></div>`).join('')
      || '<p class="muted small">Nenhum .safetensors em output/ ainda. Depois do treino ele aparece aqui.</p>';
    const running = L.jobs.find(j => j.status === 'rodando');
    if (running) watchJob(running.id);
    else if (L.jobs[0]) renderJob(L.jobs[0]);
  });
}

function loraModeChanged() {
  const ch = $('lp-mode').value === 'character';
  $('lp-char-wrap').style.display = ch ? '' : 'none';
  const defTrig = (S.settings && S.settings.default_style_trigger) || 'my_style';
  const suffix = (S.settings && S.settings.character_trigger_suffix) ?? '_char';
  if (ch) {
    const c = S.characters.find(x => x.id === $('lp-char').value);
    if (c) $('lp-trigger').value = c.trigger || (c.id + suffix);
    $('lp-sheets').checked = true; $('lp-panels').checked = false;
  } else {
    $('lp-trigger').value = (S.project && S.project.style_trigger) || defTrig;
    $('lp-panels').checked = true; $('lp-sheets').checked = false;
  }
}
$('lp-char').addEventListener('change', loraModeChanged);

function startPrep() {
  run(async () => {
    const d = await api('/api/lora/prep', {
      input: $('lp-input').value, trigger: $('lp-trigger').value, mode: $('lp-mode').value,
      character_id: $('lp-mode').value === 'character' ? $('lp-char').value : '',
      resolution: $('lp-res').value, extract_panels: $('lp-panels').checked, split_sheets: $('lp-sheets').checked,
      clean_lineart: $('lp-clean').checked, extra_tags: $('lp-extra').value,
    });
    watchJob(d.job.id);
  });
}

function renderJob(job) {
  const color = { ok: 'var(--green)', erro: 'var(--danger)', rodando: 'var(--accent)', cancelado: 'var(--muted)' }[job.status];
  $('job-box').innerHTML = `<div class="card"><div class="row"><b>${esc(job.title)}</b>
      <span style="color:${color}">● ${esc(job.status)}</span><span class="spacer"></span>
      ${job.status === 'rodando' ? `<button class="mini-btn" onclick="api('/api/lora/cancel',{id:'${job.id}'})">Parar</button>` : ''}
      ${job.status === 'ok' ? `<button class="mini-btn accent" onclick="showStep(2)">Revisar legendas →</button>` : ''}</div>
    <div class="log" id="job-log">${esc(job.log.join('\n'))}</div></div>`;
  const log = $('job-log');
  log.scrollTop = log.scrollHeight;
}

function watchJob(id) {
  clearInterval(S.jobTimer);
  const tick = async () => {
    try {
      const d = await api('/api/job?id=' + id);
      renderJob(d.job);
      if (d.job.status !== 'rodando') {
        clearInterval(S.jobTimer);
        if (d.job.status === 'ok') { toast('Dataset pronto.'); loadLora(); }
      }
    } catch (e) { clearInterval(S.jobTimer); }
  };
  tick();
  S.jobTimer = setInterval(tick, 1500);
}

async function loadDataset() {
  const trig = $('ld-select').value;
  if (!trig) { $('ld-grid').innerHTML = '<p class="muted">Prepare um dataset no passo 1.</p>'; return; }
  await run(async () => {
    const d = await api('/api/lora/dataset?trigger=' + encodeURIComponent(trig));
    $('ld-grid').innerHTML = d.items.map((it, i) => `<div class="ds-item">
      <img loading="lazy" src="/api/lora/img?trigger=${encodeURIComponent(trig)}&name=${encodeURIComponent(it.name)}" alt="">
      <div class="small muted">${esc(it.name)}</div>
      <textarea id="cap-${i}">${esc(it.caption)}</textarea>
      <div class="row"><button class="mini-btn accent" onclick="saveCaption('${esc(trig)}', '${esc(it.name)}', ${i}, this)">Salvar</button>
        <button class="mini-btn" onclick="removeImage('${esc(trig)}', '${esc(it.name)}')">Tirar do dataset</button></div></div>`).join('')
      || '<p class="muted">Dataset vazio.</p>';
  });
}

function saveCaption(trigger, name, i, btn) {
  run(async () => { await api('/api/lora/caption', { trigger, name, text: $('cap-' + i).value }); toast('Legenda salva.'); }, btn);
}
function removeImage(trigger, name) {
  if (!confirm(`Apagar ${name} (e a legenda) do dataset?`)) return;
  run(async () => { await api('/api/lora/remove-image', { trigger, name }); loadDataset(); });
}

function updateTrainSnippet() {
  const trig = $('lt-select').value || (S.settings && S.settings.default_style_trigger) || 'my_style';
  document.querySelectorAll('.trig-name').forEach(el => (el.textContent = trig));
  const ds = (S.lora?.datasets || []).find(d => d.trigger === trig);
  const ch = S.characters.some(c => c.trigger === trig);
  $('lt-snippet').textContent = `TRIGGER = '${trig}'\nBASE_MODEL = '${$('lt-base').value}'\n# rank sugerido: ${ch ? '16 (personagem)' : '32 (estilo)'}`
    + (ds ? `\n# ${ds.images} imagens no dataset` : '');
}

function installLora(i, btn) {
  const name = S.lora.outputs[i].name;
  run(async () => {
    const d = await api('/api/lora/install', {
      file: name, character_id: $('lu-char-' + i).value, trigger: $('lu-trig-' + i).value, weight: $('lu-w-' + i).value,
    });
    toast(d.message);
    await loadState();
  }, btn);
}

// ------------------------------------------------------------ início
(async () => {
  try { await loadState(); } catch (e) { toast(e.message, true); return; }
  let last = null, main = 'projects';
  try { last = localStorage.getItem('lab.project'); main = localStorage.getItem('lab.main') || 'projects'; } catch (e) { /* ok */ }
  const pid = S.projects.some(p => p.id === last) ? last : (S.projects[0] || {}).id;
  if (pid) await selectProject(pid);
  $('lp-char').innerHTML = S.characters.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
  loraModeChanged();
  showMain(main);
  attTypeChanged();
})();
