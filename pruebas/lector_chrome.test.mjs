// Pruebas de scripts/lector_chrome.mjs con un Chrome simulado. Correr con: node --test pruebas/lector_chrome.test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { abrirCopias, ahoraChile, boletinesEn, desdeCuando, leerPortal, leerTodo, semanaIso, urlFicha } from '../scripts/lector_chrome.mjs';

const HOY = '2026-12-28';
const carpeta = (t) => { const d = fs.mkdtempSync(path.join(os.tmpdir(), 'lecturas-')); t.after(() => fs.rmSync(d, { recursive: true })); return d; };
const ficha = (b, urgencia = 'Suma') => `<proyecto><descripcion><boletin>${b}</boletin><urgencia_actual>${urgencia}</urgencia_actual></descripcion></proyecto>`;

function chromeFalso(cambios = {}) {
  const pedidas = [];
  const pagina = (url) => {
    for (const [parte, r] of Object.entries(cambios)) if (url.includes(parte)) return r;
    if (url.includes('boletin=')) return `<proyectos>${ficha(url.split('=')[1] + '-07')}</proyectos>`;
    if (url.includes('fecha=')) return `<proyectos>${url.includes('08/12') ? ficha('18003-07') + ficha('18004-07', 'Sin urgencia') : ''}</proyectos>`;
    if (url.includes('sesiones.php')) return '<sesion><SESIID>1</SESIID></sesion>';
    if (url.includes('citacionesComision')) return '<h2 class="serif">Citaciones por Fecha</h2> Boletín N° 18.005-07 y Bol.N° S 2771-05';
    if (url.includes('ultimas_sesiones')) return '<header class="shadow">';
    if (url.includes('plazos')) return '<h2>Plazos de Indicaciones</h2>';
    return `<h4>${url.includes('citaciones') ? 'Citaciones' : 'Resultados'} Semana del 28</h4>`;
  };
  return {
    pedidas,
    respuestas: [{ id: 1, url: 'https://portallegislativo.senado.cl/pm-interceptor-proxy/proxy' }],
    cuerpo: async () => Buffer.from(cambios.portal ?? JSON.stringify({ total: 2, data: [{ BOLETIN: '18002-07', URGENCIA: 'Suma' }, { BOLETIN: '18006-07', URGENCIA: 'Simple' }] })),
    abrir: async () => {},
    pedir: async (url) => { pedidas.push(url); const r = pagina(url); if (r instanceof Error) throw r; return Buffer.from(r); },
  };
}
const leer = (chrome, copias, mas = {}) => leerTodo({ chrome, copias, hoy: HOY, agenda: { legislatura: 374 }, publicados: ['18001-07'], pausa: 0, reintento: 0, log() {}, ...mas });

test('fechas y boletines', () => {
  assert.equal(ahoraChile(new Date('2026-12-28T10:31:00Z')), '2026-12-28T07:31-03:00');
  assert.equal(ahoraChile(new Date('2026-07-01T03:30:00Z')), '2026-06-30T23:30-04:00');
  assert.deepEqual(['2026-12-28', '2027-01-03', '2027-01-04', '2026-01-01'].map(semanaIso), ['2026-53', '2026-53', '2027-01', '2026-01']);
  assert.deepEqual(boletinesEn('Boletín 18.224-18, 9049-05 y Bol.N° S 2771-05'), ['18224-18', '9049-05']);
});

test('la lista del portal debe venir completa', () => {
  assert.throws(() => leerPortal('{"total":0,"data":[]}'));
  assert.throws(() => leerPortal('{"total":2,"data":[{"BOLETIN":"1234-07","URGENCIA":"Suma"}]}'));
});

test('lee las fichas con urgencia, citadas y con movimiento, y anota la hora', async (t) => {
  const copias = abrirCopias(carpeta(t)), chrome = chromeFalso();
  assert.deepEqual(await leer(chrome, copias), []);
  assert.deepEqual(chrome.pedidas.filter((u) => u.includes('boletin=')).map((u) => u.split('=')[1]).sort(), ['18001', '18002', '18003', '18005']);
  assert.match(copias.indice[urlFicha('18001-07')].leido, /^\d{4}-\d\d-\d\dT\d\d:\d\d-0[34]:00$/);
});

test('pide los movimientos desde la última lectura y guarda una sola lista', async (t) => {
  const copias = abrirCopias(carpeta(t));
  assert.equal(desdeCuando(copias, HOY), '2026-12-08');
  assert.deepEqual(await leer(chromeFalso(), copias), []);
  for (const x of Object.values(copias.indice)) x.leido = '2026-12-28T07:30-03:00';
  assert.equal(desdeCuando(copias, '2026-12-29'), '2026-12-28');
  assert.deepEqual(await leer(chromeFalso(), copias, { hoy: '2026-12-29' }), []);
  assert.deepEqual(Object.keys(copias.indice).filter((u) => u.includes('fecha=')).map((u) => u.split('=')[1]), ['28/12/2026']);
});

test('si la lista de movimientos no llega, pide la mitad del período y avisa', async (t) => {
  const copias = abrirCopias(carpeta(t));
  const errores = await leer(chromeFalso({ 'fecha=08/12': 'error', 'fecha=18/12': `<proyectos>${ficha('18003-07')}</proyectos>` }), copias);
  assert.match(errores.join(), /faltan los anteriores al 2026-12-18/);
  assert.equal(errores.length, 1);
  assert.ok(copias.indice[urlFicha('18003-07')]);
  assert.match((await leer(chromeFalso({ 'fecha=': 'error' }), abrirCopias(carpeta(t)))).join(), /no llegó ninguna lista/);
});

test('una lectura vacía conserva la copia anterior y da error', async (t) => {
  const d = carpeta(t), copias = abrirCopias(d), url = urlFicha('18001-07'), leido = '2026-12-27T19:31-03:00';
  copias.guardar(url, 'ficha-18001.xml', Buffer.from('anterior'), leido);
  const errores = await leer(chromeFalso({ 'boletin=18001': '<proyectos></proyectos>', portal: '{"total":0,"data":[]}' }), copias);
  assert.equal(errores.length, 2);
  assert.equal(fs.readFileSync(path.join(d, 'ficha-18001.xml'), 'utf8'), 'anterior');
  assert.equal(copias.indice[url].leido, leido);
});

test('un boletín citado que no existe no es un error', async (t) => {
  assert.deepEqual(await leer(chromeFalso({ 'boletin=18005': '<proyectos></proyectos>' }), abrirCopias(carpeta(t))), []);
});

test('tras tres rechazos seguidos deja ese sitio y sigue con el otro', async (t) => {
  const chrome = chromeFalso({ 'tramitacion.senado.cl': new Error('respondió 403') });
  const errores = await leer(chrome, abrirCopias(carpeta(t)));
  assert.equal(chrome.pedidas.filter((u) => u.includes('tramitacion.senado.cl')).length, 6);
  assert.equal(chrome.pedidas.filter((u) => u.includes('camara.cl')).length, 4);
  assert.ok(errores.length > 3);
});

test('un rechazo al leer proyectos citados sí es un error', async (t) => {
  assert.equal((await leer(chromeFalso({ 'boletin=18005': new Error('respondió 403') }), abrirCopias(carpeta(t)))).length, 1);
});

test('retoma una ficha con movimiento que falló y no acepta un XML cortado', async (t) => {
  const copias = abrirCopias(carpeta(t));
  assert.equal((await leer(chromeFalso({ 'boletin=18003': `<proyectos>${ficha('18003-07')}` }), copias)).length, 1);
  const chrome = chromeFalso();
  assert.deepEqual(await leer(chrome, copias), []);
  assert.ok(chrome.pedidas.includes(urlFicha('18003-07')));
});

test('no reescribe lo que no cambió y quita lo muy antiguo', (t) => {
  const d = carpeta(t), copias = abrirCopias(d), ruta = path.join(d, 'a.xml');
  copias.guardar('https://x/a', 'a.xml', Buffer.from('igual'), '2026-12-27T07:30-03:00');
  fs.utimesSync(ruta, 1, 1);
  copias.guardar('https://x/a', 'a.xml', Buffer.from('igual'), '2026-12-28T07:30-03:00');
  assert.equal(fs.statSync(ruta).mtimeMs, 1000);
  assert.equal(copias.indice['https://x/a'].leido, '2026-12-28T07:30-03:00');
  copias.guardar('https://x/b', 'b.xml', Buffer.from('b'), '2026-11-01T07:30-03:00');
  copias.limpiar(HOY);
  assert.deepEqual(fs.readdirSync(d).sort(), ['a.xml', 'indice.json']);
});
