// Lee con Chrome las páginas públicas del Congreso que rechazan la lectura simple y guarda las respuestas originales en
// data/lecturas/. Solo lee: quien las interpreta es la nube (bajar() en actualizar.py y camara_scraper.py --copias).
//
//   node scripts/lector_chrome.mjs            lee y guarda
//   node scripts/lector_chrome.mjs --subir    además actualiza el clon antes y sube a main solo data/lecturas/
//
// Usa un perfil de Chrome propio, sin iniciar sesión, y espera 5 segundos entre páginas. Si aparece una verificación que
// pide intervención, no la responde: esa página queda sin leer. Una lectura vacía o rara conserva la copia anterior y el
// programa termina con error.
import { execFileSync, spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const LECTURAS = path.join(RAIZ, 'data', 'lecturas');
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PERFIL = path.join(os.homedir(), '.urgenciaskast-lector');
const PAUSA = 5000;                 // entre páginas
const REINTENTO = 30000;            // antes del único reintento de una página rechazada
const TOPE = 60 * 60 * 1000;        // duración máxima de una ejecución
const DIAS_MOVIMIENTO = 20;         // el día más antiguo que consulta candidatos() en actualizar.py (hoy y los 20 anteriores)
const NIVELES = ['Discusión inmediata', 'Suma'];   // igual que actualizar.py

const PORTAL = 'https://portallegislativo.senado.cl/urgencias';
const SENADO = 'https://tramitacion.senado.cl/';
const CAMARA = 'https://www.camara.cl/legislacion/comisiones/';
export const urlFicha = (boletin) => `${SENADO}wspublico/tramitacion.php?boletin=${boletin.split('-')[0]}`;
const urlFecha = (dia) => `${SENADO}wspublico/tramitacion.php?fecha=${dia.split('-').reverse().join('/')}`;

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

export function ahoraChile(d = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Santiago', year: 'numeric', month: '2-digit',
    day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'longOffset' }).formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}${p.timeZoneName.replace('GMT', '')}`;
}

export function sumarDias(dia, n) {
  return new Date(Date.parse(dia + 'T00:00Z') + n * 864e5).toISOString().slice(0, 10);
}

/** «AAAA-SS» de la semana ISO, como date.isocalendar() de Python. */
export function semanaIso(dia) {
  const jueves = sumarDias(dia, 4 - (new Date(dia + 'T00:00Z').getUTCDay() || 7));
  const n = Math.floor((Date.parse(jueves) - Date.parse(jueves.slice(0, 4) + '-01-01')) / 6048e5) + 1;
  return `${jueves.slice(0, 4)}-${String(n).padStart(2, '0')}`;
}

/** Boletines de un texto. Excluye los «boletines S» del Senado, igual que agenda.py. */
export function boletinesEn(texto) {
  return [...new Set([...texto.matchAll(/(?<![\d.])(?<!\bS )(?<!\bS)(\d{1,2}\.?\d{3})-(\d{2})(?!\d)/g)].map((m) => m[1].replace('.', '') + '-' + m[2]))];
}

/** Boletines con Suma o discusión inmediata en la última lista de movimientos, cuya ficha no se ha leído desde entonces. */
export function fichasPendientes(copias) {
  return Object.entries(copias.indice).filter(([url]) => url.includes('?fecha=')).flatMap(([, x]) => copias.leer(x.archivo).split('<proyecto>')
    .filter((p) => /<urgencia_actual>[^<]*(suma|inmediata)/i.test(p)).map((p) => p.match(/<boletin>\s*(\d{3,5}-\d{2})/)?.[1])
    .filter((b) => b && !(copias.indice[urlFicha(b)]?.leido >= x.leido)));
}

/** Desde qué día pedir los movimientos: la última lectura o, si de ella faltaron fichas, el mismo día que aquella vez.
 *  El Senado entrega todo lo que se movió desde la fecha pedida, no solo ese día. */
export function desdeCuando(copias, hoy) {
  const tope = sumarDias(hoy, -DIAS_MOVIMIENTO);
  const [url, x] = Object.entries(copias.indice).find(([u]) => u.includes('?fecha=')) || [];
  if (!x) return tope;
  const dia = fichasPendientes(copias).length ? url.split('=')[1].split('/').reverse().join('-') : x.leido.slice(0, 10);
  return dia > tope ? dia : tope;
}

export function leerPortal(texto) {
  const d = JSON.parse(texto);
  if (!d.data?.length || d.total !== d.data.length || !d.data.every((x) => /^\d{3,5}-\d{2}$/.test(x.BOLETIN) && x.URGENCIA)) throw new Error('lista de urgencias incompleta');
  return d.data;
}

// ---------- copias ----------
const leerJson = (ruta, defecto) => { try { return JSON.parse(fs.readFileSync(ruta, 'utf8')); } catch { return defecto; } };

export function abrirCopias(carpeta) {
  const rutaIndice = path.join(carpeta, 'indice.json');
  fs.mkdirSync(carpeta, { recursive: true });
  // Un índice ilegible detiene el programa: empezar de cero borraría las horas de lectura.
  const indice = fs.existsSync(rutaIndice) ? JSON.parse(fs.readFileSync(rutaIndice, 'utf8')) : {};
  const escribirIndice = () => {
    const orden = Object.fromEntries(Object.entries(indice).sort(([a], [b]) => (a < b ? -1 : 1)));
    fs.writeFileSync(rutaIndice + '.tmp', JSON.stringify(orden, null, 1) + '\n');
    for (let i = 0; ; i++) {   // en Windows, el antivirus puede retener el archivo un instante
      try { fs.renameSync(rutaIndice + '.tmp', rutaIndice); return; } catch (e) { if (i === 20) throw e; Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100); }
    }
  };
  return {
    indice,
    leer: (archivo) => fs.readFileSync(path.join(carpeta, archivo), 'utf8'),
    guardar(url, archivo, cuerpo, leido) {
      const ruta = path.join(carpeta, archivo);
      if (!fs.existsSync(ruta) || !fs.readFileSync(ruta).equals(cuerpo)) fs.writeFileSync(ruta, cuerpo);
      indice[url] = { archivo, leido };
      escribirIndice();
    },
    olvidar(cual) {
      for (const url of Object.keys(indice)) if (cual(url)) delete indice[url];
      escribirIndice();
    },
    /** La nube no usa copias de más de unos días: las muy antiguas se quitan para que la carpeta no crezca. */
    limpiar(hoy) {
      const desde = sumarDias(hoy, -DIAS_MOVIMIENTO - 1);
      for (const [url, x] of Object.entries(indice)) {
        if (x.leido.slice(0, 10) >= desde) continue;
        fs.rmSync(path.join(carpeta, x.archivo), { force: true });
        delete indice[url];
      }
      escribirIndice();
    },
  };
}

// ---------- Chrome ----------
async function abrirChrome() {
  const rutaPuerto = path.join(PERFIL, 'DevToolsActivePort');
  fs.rmSync(rutaPuerto, { force: true });
  // Puerto 0: Chrome elige uno libre y lo anota en su perfil, así nunca se controla otra ventana de Chrome.
  const chrome = spawn(CHROME, ['--remote-debugging-port=0', '--user-data-dir=' + PERFIL, '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
  let fallo;
  chrome.on('error', (e) => { fallo = e; });
  // Cubre toda salida del programa, también por error o interrupción.
  process.on('exit', () => { if (chrome.pid && chrome.exitCode === null) spawnSync('taskkill', ['/PID', String(chrome.pid), '/T', '/F'], { stdio: 'ignore' }); });
  let pagina;
  for (let i = 0; i < 40 && !pagina && !fallo; i++) {
    await esperar(500);
    try {
      const puerto = fs.readFileSync(rutaPuerto, 'utf8').split('\n')[0];
      pagina = (await (await fetch(`http://127.0.0.1:${puerto}/json`)).json()).find((x) => x.type === 'page');
    } catch { /* aún abre */ }
  }
  if (!pagina) throw new Error(`Chrome no abrió (${fallo?.message || 'revise si quedó abierta una ventana anterior del lector'})`);
  const ws = new WebSocket(pagina.webSocketDebuggerUrl);
  await new Promise((r, m) => { ws.onopen = r; ws.onerror = () => m(new Error('no se pudo controlar Chrome')); });
  let n = 0;
  const espera = new Map(), respuestas = [];
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (espera.has(d.id)) { const [r, m] = espera.get(d.id); espera.delete(d.id); if (d.error) m(new Error(d.error.message)); else r(d.result); }
    if (d.method === 'Network.responseReceived' && ['XHR', 'Fetch'].includes(d.params.type)) respuestas.push({ id: d.params.requestId, url: d.params.response.url });
  };
  ws.onclose = () => { for (const [, m] of espera.values()) m(new Error('Chrome se cerró')); espera.clear(); };
  const cdp = (method, params = {}) => new Promise((r, m) => {
    if (ws.readyState !== WebSocket.OPEN) { m(new Error('Chrome se cerró')); return; }
    espera.set(++n, [r, m]); ws.send(JSON.stringify({ id: n, method, params }));
  });
  const evaluar = async (expression) => (await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })).result?.value;
  await cdp('Network.enable', { maxTotalBufferSize: 50000000 });
  return {
    respuestas,
    cuerpo: async (id) => { const c = await cdp('Network.getResponseBody', { requestId: id }); return Buffer.from(c.body, c.base64Encoded ? 'base64' : 'utf8'); },
    async abrir(url) {
      respuestas.length = 0;
      const r = await cdp('Page.navigate', { url });
      if (r.errorText) throw new Error(r.errorText);
      for (let i = 0; i < 15; i++) {
        await esperar(2000);
        const lista = await evaluar('document.readyState === "complete" && !/just a moment|un momento/i.test(document.title) && document.documentElement.outerHTML.length > 500').catch(() => false);
        if (lista) return;
      }
      throw new Error('la página no abrió o pide una verificación');
    },
    /** Pide una dirección desde la página abierta y devuelve los bytes originales. */
    async pedir(url) {
      const r = await evaluar(`fetch(${JSON.stringify(url)}, { signal: AbortSignal.timeout(120000) }).then(async (r) => ({ estado: r.status, b64: btoa(new Uint8Array(await r.arrayBuffer()).reduce((s, x) => s + String.fromCharCode(x), '')) })).catch((e) => ({ estado: String(e) }))`);
      if (r?.estado !== 200) throw new Error('respondió ' + r?.estado);
      return Buffer.from(r.b64, 'base64');
    },
    async cerrar() {
      await cdp('Browser.close').catch(() => {});
      for (let i = 0; i < 20 && chrome.exitCode === null; i++) await esperar(500);
    },
  };
}

// ---------- lectura ----------
/** Devuelve la lista de errores. `chrome` y `pausas` se reemplazan en las pruebas. */
export async function leerTodo({ chrome, copias, hoy, publicados = [], agenda = {}, seguidos = [], pausa = PAUSA, reintento = REINTENTO, log = console.log }) {
  const errores = [], rechazos = {};
  let origen = '', primera = true;
  const descansar = async () => { if (!primera) await esperar(pausa); primera = false; };

  /** Lee, valida y guarda. Una página rechazada o rara se reintenta una vez; tras tres seguidas se deja ese sitio. */
  async function leer(archivo, url, obtener, validar, esencial = true) {
    const sitio = new URL(url).host;
    if (rechazos[sitio] >= 3) { errores.push(`${url}: no se pidió; ${sitio} dejó de responder`); return ''; }
    for (let intento = 0; ; intento++) {
      try {
        await descansar();
        const cuerpo = await obtener(url), leido = ahoraChile(), texto = cuerpo.toString('utf8');
        if (!validar(texto)) throw Object.assign(new Error('la respuesta viene vacía o con otra forma'), { rara: true });
        copias.guardar(url, archivo, cuerpo, leido);
        rechazos[sitio] = 0;
        log(`${archivo}: ${cuerpo.length} bytes`);
        return texto;
      } catch (e) {
        // Un proyecto citado que el Senado no reconoce (por ejemplo, un boletín mal escrito) no es una falla del sitio.
        if (e.rara && !esencial) { log(`${archivo}: ${e.message}`); return ''; }
        if (!intento) { origen = ''; await esperar(reintento); continue; }
        errores.push(`${url}: ${e.message}`);
        rechazos[sitio] = (rechazos[sitio] || 0) + 1;
        return '';
      }
    }
  }

  async function desdePagina(url) {
    if (new URL(url).origin !== origen) {
      // La lista de movimientos es demasiado pesada para abrirla en la ventana.
      await chrome.abrir(url.includes('?fecha=') ? SENADO + 'appsenado/index.php?mo=comisiones&ac=ultimas_sesiones' : url);
      origen = new URL(url).origin;
      await esperar(pausa);
    }
    return chrome.pedir(url);
  }

  async function desdePortal(url) {
    await chrome.abrir(url);
    origen = new URL(url).origin;
    for (let i = 0; i < 10; i++) {
      await esperar(pausa / 5);
      for (const r of chrome.respuestas.filter((x) => x.url.includes('/pm-interceptor-proxy/'))) {
        const cuerpo = await chrome.cuerpo(r.id).catch(() => null);
        if (cuerpo && /"BOLETIN"/.test(cuerpo) && /"URGENCIA"/.test(cuerpo)) return cuerpo;
      }
    }
    throw new Error('la página no entregó la lista de urgencias');
  }

  // 1. Portal: descubre proyectos con urgencia.
  const portal = await leer('portal-urgencias.json', PORTAL, desdePortal, (t) => leerPortal(t));
  const conUrgencia = portal ? leerPortal(portal).filter((x) => NIVELES.includes(x.URGENCIA)).map((x) => x.BOLETIN) : [];

  // 2. Senado: sesiones, citaciones y movimientos.
  const senado = (archivo, consulta, marca) => leer(archivo, SENADO + consulta, desdePagina, (t) => marca.test(t));
  if (agenda.legislatura) await senado('senado-sesiones.xml', `wspublico/sesiones.php?legislatura=${agenda.legislatura}`, /<SESIID>/);
  else errores.push('data/agenda.json no indica la legislatura: no se leyeron las sesiones de Sala del Senado');
  let citas = await senado('senado-citaciones.html.txt', 'appsenado/index.php?mo=comisiones&ac=citacionesComision&tipo_consulta=1', /Citaciones por Fecha\s*<\/h2>/);
  await senado('senado-ultimas-sesiones.html.txt', 'appsenado/index.php?mo=comisiones&ac=ultimas_sesiones', /<header class="shadow">/);
  await senado('senado-plazos.html.txt', 'appsenado/index.php?mo=sesionessala&ac=plazosIndicaciones', /Plazos de Indicaciones\s*<\/h2>/);
  // El Senado corta las listas que tarda más de 30 segundos en armar (unos 10 días): si no llega, se pide la mitad del período.
  const desde = desdeCuando(copias, hoy);
  for (let dias = (Date.parse(hoy) - Date.parse(desde)) / 864e5; ; dias = Math.floor(dias / 2)) {
    const dia = sumarDias(hoy, -dias), url = urlFecha(dia);
    const llego = await leer('senado-movimientos.xml', url, desdePagina, (t) => /<\/proyectos>\s*$/.test(t), false);
    if (llego) copias.olvidar((u) => u.includes('?fecha=') && u !== url);
    if (llego && dia !== desde) errores.push(`Movimientos del Senado: la lista desde el ${desde} no llegó; faltan los anteriores al ${dia}`);
    if (!llego && !dias) errores.push('Movimientos del Senado: no llegó ninguna lista');
    if (llego || !dias) break;
  }

  // 3. Cámara: citaciones (semana actual y siguiente) y resultados (anterior y actual).
  for (const [pagina, titulo, dias] of [['citaciones', 'Citaciones', [0, 7]], ['resultados', 'Resultados', [-7, 0]]]) {
    for (const d of dias) {
      const semana = semanaIso(sumarDias(hoy, d));
      const html = await leer(`camara-${pagina}-${semana}.html.txt`, `${CAMARA}${pagina}_semana.aspx?prmSemana=${semana}`, desdePagina,
        (t) => new RegExp(`<h4>\\s*${titulo}\\s*(Semana del [^<]*)?</h4>`).test(t));
      if (pagina === 'citaciones') citas += html;
    }
  }

  // 4. Fichas: con urgencia, citados y con movimiento. Los publicados tienen urgencia, así que van siempre.
  const esenciales = new Set([...publicados, ...conUrgencia, ...fichasPendientes(copias)]);
  const citados = [...seguidos, ...boletinesEn(citas), ...[...(agenda.sesiones || []), ...(agenda.pasadas || [])].flatMap((s) => s.boletines || [])];
  const fichas = [...new Set([...esenciales, ...citados])];
  log(`Fichas por leer: ${fichas.length} (con urgencia: ${esenciales.size})`);
  for (const b of fichas) {
    const num = b.split('-')[0];
    await leer(`ficha-${num}.xml`, urlFicha(b), desdePagina, (t) => new RegExp(`<boletin>\\s*${num}-`).test(t) && /<\/proyectos>\s*$/.test(t), esenciales.has(b));
  }
  copias.limpiar(hoy);
  return errores;
}

// ---------- programa ----------
const git = (...args) => execFileSync('git', ['-c', 'user.name=lector-chrome', '-c', 'user.email=urgencias-bot@users.noreply.github.com', ...args], { cwd: RAIZ, encoding: 'utf8' });

async function insistir(funcion) {
  for (let i = 0; ; i++) {
    try { return funcion(); } catch (e) { if (i === 3) throw e; await esperar(30000); }   // la red puede tardar al encender el equipo
  }
}

async function subir() {
  git('add', '--', 'data/lecturas');
  if (!git('diff', '--cached', '--name-only', '--', 'data/lecturas').trim()) { console.log('Sin cambios que subir.'); return; }
  git('commit', '-m', 'Lectura del Congreso con Chrome', '--', 'data/lecturas');
  await insistir(() => {
    git('pull', '--rebase', 'origin', 'main');
    git('push', 'origin', 'HEAD:main');
  });
  console.log('Lectura subida a main.');
}

async function principal() {
  const sube = process.argv.includes('--subir');
  if (sube) {
    if (git('branch', '--show-current').trim() !== 'main') throw new Error('--subir solo funciona en un clon que esté en main');
    await insistir(() => git('pull', '--rebase', '--autostash', 'origin', 'main'));
  }
  for (const s of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(s, () => process.exit(1));
  setTimeout(() => { console.error('Se agotó el tiempo máximo.'); process.exit(1); }, TOPE).unref();

  const dato = (nombre) => leerJson(path.join(RAIZ, 'data', nombre), {});
  const extra = path.join(RAIZ, 'data', 'boletines_extra.txt');
  const seguidos = fs.existsSync(extra) ? boletinesEn(fs.readFileSync(extra, 'utf8').replace(/^\s*#.*$/gm, '')) : [];
  const chrome = await abrirChrome();
  let errores;
  try {
    errores = await leerTodo({ chrome, copias: abrirCopias(LECTURAS), hoy: ahoraChile().slice(0, 10), agenda: dato('agenda.json'), seguidos,
      publicados: (dato('urgencias.json').proyectos || []).map((p) => p.boletin) });
  } finally {
    await chrome.cerrar();
  }
  if (sube) await subir();   // lo que sí se leyó sirve aunque alguna página haya fallado
  for (const e of errores) console.error('ERROR ' + e);
  console.log(`Lectura terminada. Errores: ${errores.length}`);
  process.exit(errores.length ? 1 : 0);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  principal().catch((e) => { console.error('ERROR ' + e.message); process.exit(1); });
}
