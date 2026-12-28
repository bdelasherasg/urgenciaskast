# Urgencias Kast

Sitio público de seguimiento legislativo: los proyectos que el Ejecutivo apura con urgencias y la agenda del
Congreso para las próximas dos semanas, con fichas verificadas y lenguaje claro.
Una producción de Lo Común: Laboratorio de Relato y Producción Narrativa. Dirección: https://urgenciaskast.cl

## No borrar

- **`CNAME`** (raíz de `main`): fija el dominio `urgenciaskast.cl`. La acción de actualización nunca lo toca.
- **Registro TXT de verificación de GitHub** en Cloudflare: mantiene el dominio verificado.

## Cómo funciona

Todo es HTML, CSS y JavaScript estático, publicado con GitHub Pages desde la rama `main`. Cada 3 horas, y cada vez
que se publica una ficha o se edita una página, la acción **Actualizar urgencias** (`.github/workflows/actualizar.yml`):

1. `scripts/actualizar.py`: consulta el Senado y la Cámara y escribe `data/urgencias.json`. Quita urgencias
   duplicadas, separa renovaciones de cambios de tipo y calcula plazos según la Ley 18.918 (artículos 27, 28 y 70).
2. `scripts/presupuesto.py`: para el Presupuesto en trámite (`data/proyectos_especiales.json`), baja de la API de
   datos.gob.cl el último conjunto de la Dipres «Ley de Presupuestos Inicial y Vigente … - Ley Regular» del año
   anterior y escribe `data/presupuesto_vigente.json`: por partida y en total, la ley aprobada y la vigente al último
   mes publicado (subtítulos de gasto 21 a 35, sin consolidar, en miles de pesos y de dólares de ese año). La ficha
   del Presupuesto lo muestra en el bloque de partidas, y la tarea de borradores lo recibe como fuente.
3. `scripts/agenda.py`: arma `data/agenda.json` con las citaciones de comisiones de ambas cámaras para dos semanas
   (confirmado) y los plazos de urgencia que vencen sin citación (probable). También escribe `data/votaciones_sala.json`;
   para el Presupuesto incluye `por_partida`: cuántas votaciones de Sala de la Cámara hubo en cada partida (la partida
   sale de `retornarVotacionesXProyectoLey`; el resultado, de `retornarVotacionesXAnno`, unidos por Id).
4. Copia `https://locomun.cl/contenido/feed.json` en `data/locomun.json` (estudios y publicaciones de Lo Común).
5. `scripts/paginas.py --sitio`: genera las páginas desde `fuente/`, una página por proyecto en `p/` (con título y
   descripción propios para compartir), `data/feed.json` (resumen que muestra locomun.cl) y `sitemap.xml`.

Si una fuente falla, se conservan los datos anteriores y el sitio sigue funcionando.

## Contenido

| Qué | Dónde |
|---|---|
| Textos de las páginas | `fuente/*.html` (se publican solos al guardar) |
| Fichas verificadas de proyectos | `data/fichas/BOLETIN.json`, que publica el panel de revisión |
| Serie Prueba pública | `data/analisis.json` y `fuente/analisis/` |
| Glosario | `data/glosario.json` |
| Correo y enlace de aportes | `assets/config.js` |
| Dirección que recibe los pedidos de análisis ampliado | `assets/config.js` (`pedidosUrl`) |
| Boletines que se quieran seguir siempre | `data/boletines_extra.txt` |

Ninguna ficha se publica sin revisión humana: los borradores se redactan y se aprueban en el repositorio privado
`urgenciaskast-revision`, cuyo panel escribe aquí solo después de completar la lista de verificación.

## Pedido de análisis ampliado gratuito

Las fichas básicas ofrecen el análisis ampliado (posiciones de organizaciones y encuadre de prensa) intercalado con los
avisos de asesoría: una tarjeta después del resumen y un aviso antes de la invitación. El formulario pide nombre,
correo, la autorización para avisar cuando la ficha se actualice (obligatoria) y, opcionalmente, la suscripción al
boletín de novedades. Lo envía al panel de Lo Común (`pedidosUrl` en `assets/config.js`), que guarda el nombre y el
correo en su almacenamiento privado de Cloudflare; el sitio no guarda datos personales. La página `privacidad.html` (`fuente/privacidad.html`) explica qué se guarda, dónde y con qué servicios; es el mismo texto de locomun.cl/privacidad.html: si cambia uno, cambie el otro. Si `pedidosUrl` queda vacío, la oferta no se muestra.

## Licencia

Contenido y datos: Creative Commons Atribución-CompartirIgual 4.0 Internacional (CC BY-SA 4.0).

## Citaciones y resultados de la Cámara: lectura con navegador

`scripts/camara_scraper.py` lee cuatro páginas públicas de camara.cl con un navegador y actualiza `data/citaciones_camara.json` y `data/resultados_camara.json`. Los días leídos se reemplazan completos y los demás se conservan (21 y 150 días). Cada página rechazada se reintenta una sola vez, 30 segundos después. Si una lectura viene vacía o rara, conserva el archivo anterior y termina con error. Scrapling se instala fuera del repositorio:

```bash
python3 -m venv ~/venvs/scrapling && ~/venvs/scrapling/bin/pip install "scrapling[ai]==0.5.4"
```

```bash
SCRAPLING_EXECUTABLE_PATH=/opt/pw-browsers/chromium ~/venvs/scrapling/bin/python scripts/camara_scraper.py
```

La carga manual en el panel, descrita a continuación, queda como respaldo.

## Lector de Chrome: páginas que rechazan la lectura simple

El Senado y la Cámara rechazan las consultas de GitHub. `scripts/lector_chrome.mjs` abre Chrome normal en un computador con Windows, con un perfil propio y sin iniciar sesión, lee las páginas públicas con 5 segundos entre cada una y guarda las respuestas originales en `data/lecturas/`. No las interpreta. Necesita Node 22 o posterior; no tiene dependencias.

```bash
node scripts/lector_chrome.mjs           # lee y guarda
node scripts/lector_chrome.mjs --subir   # además actualiza el clon y sube a main solo data/lecturas/
```

- `data/lecturas/indice.json`: por cada dirección, `{"archivo", "leido"}`, con la hora real de lectura en Chile. Las copias de más de 22 días se borran.
- Lee el portal de urgencias, las sesiones, citaciones, últimas sesiones, plazos y movimientos del Senado, las citaciones y resultados de la Cámara, y las fichas de los proyectos publicados, con urgencia, citados o con movimiento. La lista de movimientos del Senado trae todo lo ocurrido desde la fecha pedida, así que basta pedir la de la última lectura. Que un proyecto falte en el portal no significa que perdió la urgencia: lo decide su ficha.
- Una página rechazada se reintenta una vez, 30 segundos después; tras tres seguidas se deja ese sitio. Si viene vacía o rara, queda la copia anterior y el programa termina con error. Nunca responde un captcha.
- En la nube, `bajar()` (`scripts/actualizar.py`) usa la copia si la consulta directa falla y la copia tiene menos de 4 días. `scripts/camara_scraper.py --copias` hace lo mismo con la Cámara. `senado_al` y «consultado» muestran la hora de la copia. Entre una copia y lo cargado en el panel, vale lo más reciente.

Pruebas: `node --test pruebas/lector_chrome.test.mjs`.

## Citaciones de la Cámara: carga semanal en el panel

El sitio de la Cámara de Diputados responde 403 (Forbidden) a las lecturas automáticas desde GitHub Actions, así que `scripts/agenda.py` no lo consulta: usa el archivo `data/citaciones_camara.json`, que escribe el panel de revisión (sección «Citaciones Cámara») cuando una persona pega allí la página semanal de citaciones de camara.cl. Formato:

```json
{"leido": "2026-10-31T01:10", "fuente": "https://www.camara.cl/legislacion/comisiones/citaciones_semana.aspx?prmSemana=2026-44",
 "sesiones": [{"fecha": "2026-11-03", "horario": "15:00 a 17:00", "organo": "Comisión de ...", "lugar": "",
               "boletines": ["18788-07"], "materias": ["..."]}]}
```

Reglas: el archivo solo se usa si `leido` tiene menos de 21 días. Cada citación necesita fecha ISO dentro de las próximas dos semanas y boletines con formato válido. Las sesiones se marcan "Leída en camara.cl" y el chip de la agenda pide confirmar en camara.cl.

Las fechas («hoy», la ventana de dos semanas, lo que ya pasó) se calculan con la hora de Chile y no con la del servidor de GitHub, que trabaja en UTC. Pruebas: `python3 -m unittest discover -s pruebas`.

## Senado: carga manual en el panel

Desde el 30 de noviembre de 2026 tramitacion.senado.cl responde 403 a las lecturas automáticas. Mientras eso ocurra:

- `data/citaciones_senado.json`: citaciones de comisiones, con el mismo formato y las mismas reglas que las de la Cámara.
- `data/senado_a_mano/<boletín>.json`: `{"leido", "cargado_por", "fuente", "xml"}`, con el XML oficial de un proyecto copiado por una persona. `scripts/actualizar.py` y `scripts/agenda.py` lo usan solo si la consulta automática de ese proyecto falla y la copia es posterior a `senado_al`.

Los proyectos ya publicados se consultan en cada ejecución y, si no hay respuesta, se conservan. El aviso del sitio se mantiene hasta que el Senado vuelva a responder.
