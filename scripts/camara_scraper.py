#!/usr/bin/env python3
"""Lee en camara.cl las citaciones y los resultados de comisiones y los agrega a data/citaciones_camara.json y
data/resultados_camara.json, con el mismo formato que escribe el panel de revisión.

camara.cl rechaza la lectura simple, así que las páginas se abren con un navegador (Scrapling, StealthyFetcher). Son
cuatro páginas públicas por ejecución (citaciones: semana actual y siguiente; resultados: semana anterior y actual),
sin iniciar sesión y con 5 segundos entre cada una. Si aparece una verificación que pida intervención, se detiene.

Solo copia lo que dice la página. Si una lectura viene vacía o con una forma inesperada, conserva el archivo anterior y
termina con error. Scrapling se instala fuera del repositorio (ver README); las funciones de lectura no lo necesitan.

Con --copias no abre ningún navegador: usa las páginas que scripts/lector_chrome.mjs dejó en data/lecturas/.
"""
import datetime as dt
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import actualizar as A  # noqa: E402
import agenda as G  # noqa: E402

BASE = 'https://www.camara.cl/legislacion/comisiones/'
CITACIONES = G.CITACIONES_ASISTIDAS
RESULTADOS = os.path.join(A.RAIZ, 'data', 'resultados_camara.json')
PAUSA = 5                  # segundos entre páginas
DIAS_CITACIONES = G.DIAS_VIGENCIA_ASISTIDA
DIAS_RESULTADOS = 150      # igual que el panel

RE_SESION = re.compile(r'(?s)<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td colspan="2">\s*<table[^>]*>(.*?)</table>')
RE_FILA = re.compile(r'(?s)<td class="w40"[^>]*>(.*?)</td>\s*<td class="w30"[^>]*>(.*?)</td>')
RE_ASISTENCIA = re.compile(r'(?i)^(diputad[oa]s asistentes|reemplazos|otr[oa]s diputad[oa]s asistentes)\s*:')
RE_SIN_EFECTO = re.compile(r'(?i)suspendid|sin efecto|cancelad')
# Mismas reglas y mismo orden que HITOS en public/citaciones-lector.js del panel (urgenciaskast-revision).
HITOS = [(re.compile(patron, re.I | re.M), hito) for patron, hito in (
    (r'fracasad', 'Sesión fracasada'),
    (r'rechaz[óo]|se rechaza', 'Rechazado'),
    (r'despach[óoa]|fue despachado|despachado a (la )?sala', 'Despachado por la comisión'),
    (r'aprob[óo]\s+en\s+general\s+y\s+(en\s+)?particular', 'Aprobado en general y en particular'),
    (r'aprob[óo]\s+en\s+particular', 'Aprobado en particular'),
    (r'aprob[óo]\s+en\s+general|aprob[óo]\s+la\s+idea\s+de\s+legislar', 'Aprobado en general'),
    (r'se\s+aprob[óo]|fue\s+aprobad', 'Aprobado'),
    (r'posterg|pr[oó]xima\s+sesi[oó]n|qued[óo]\s+pendiente|^pendiente\.?$', 'Quedó pendiente'),
    (r'plazo\s+(de|para)\s+(presentar\s+)?indicaciones', 'Se fijó plazo de indicaciones'),
    (r'inici[óo]|dio\s+inicio', 'Se inició su estudio'),
    (r'continu[óo]|se\s+escuch[óo]|expus(o|ieron)', 'Continuó su estudio'))]


class LecturaRara(Exception):
    """La página no es la esperada: no se guarda nada de ella."""


def hito_de(resultado):
    if not resultado:
        return 'Sin resultado informado'
    return next((h for r, h in HITOS if r.search(resultado)), 'Tratado en la sesión')


def nombre_comision(v):
    """La página omite la palabra «Comisión»: mismas reglas que nombreComision en el lector del panel."""
    v = v.strip(' :.-–')
    if re.match(r'(?i)comisi[oó]n\b', v):
        return v[0].upper() + v[1:]
    if re.match(r'CEI\b', v):
        return 'Comisión Especial Investigadora (' + re.sub(r'^(CEI\s*\d+)\s*', r'\1) ', v)
    return ('Comisión ' if re.match(r'(?i)(especial|investigadora|mixta|bicameral|revisora|de\s)', v) else 'Comisión de ') + v


def leer_sesiones(html, titulo):
    """Sesiones de una página semanal («Citaciones» o «Resultados»). [] si la semana no tiene; LecturaRara si la página
    no tiene la forma conocida."""
    if not re.search(rf'<h4>\s*{titulo}\s*(Semana del [^<]*)?</h4>', html or ''):
        raise LecturaRara(f'no aparece el título «{titulo}»')
    dias = re.split(r'<p class="fecha">', html)[1:]
    sesiones = []
    for dia in dias:
        fecha = G.fecha_de(' '.join(G.a_lineas(dia.split('</p>')[0])))
        if not fecha:
            raise LecturaRara('un día no trae fecha reconocible')
        for nombre, hora, sala, tabla in RE_SESION.findall(dia):
            organo, _, estado = nombre.partition('<br>')
            organo, hora = ' '.join(G.a_lineas(organo)), ' '.join(G.a_lineas(hora))
            filas = [(G.a_lineas(a), G.a_lineas(b)) for a, b in RE_FILA.findall(tabla)]
            if not organo or not G.RE_HORA.search(hora) or not filas or len(filas) != tabla.count('<tr'):
                raise LecturaRara(f'una sesión del {fecha} no trae comisión, hora o citación')
            sesiones.append({'fecha': fecha, 'hora': hora, 'organo': nombre_comision(organo), 'estado': ' '.join(G.a_lineas(estado)),
                             'lugar': ', '.join(G.a_lineas(sala)), 'filas': filas})
    if len(sesiones) != html.count('<td colspan="2">') or bool(dias) != bool(sesiones):
        raise LecturaRara('hay sesiones que no se pudieron leer')
    return sesiones


def parse_citaciones(html):
    salida = []
    for s in leer_sesiones(html, 'Citaciones'):
        lineas = [l for cit, inv in s['filas'] for l in cit + inv]
        texto = ' '.join(lineas)
        c = {'fecha': s['fecha'], 'horario': s['hora'][:60], 'organo': s['organo'][:200], 'lugar': s['lugar'][:200],
             'boletines': G.boletines_en(texto), 'materias': [l[:500] for l in lineas][:10]}
        if RE_SIN_EFECTO.search(s['estado']) or re.search(r'(?i)sesi[oó]n\s+(?:queda\s+)?sin efecto', texto):
            c['estado'] = 'sin efecto'
        salida.append(c)
    return salida


def parse_resultados(html):
    """(sesiones leídas, resultados). Un resultado por cada fila cuya citación menciona un boletín."""
    sesiones, salida = leer_sesiones(html, 'Resultados'), []
    for s in sesiones:
        for cit, res in s['filas']:
            citacion = ' '.join(cit)
            bols = G.boletines_en(citacion)
            if not bols:
                continue
            fin = next((i for i, l in enumerate(res) if RE_ASISTENCIA.match(l)), len(res))
            salida.append({'fecha': s['fecha'], 'hora': s['hora'][:5], 'organo': s['organo'][:300], 'boletines': bols,
                           'hito': hito_de('\n'.join(res[:fin])), 'citacion': citacion[:500], 'resultado': ' '.join(res[:fin])[:900]})
    return sesiones, salida


def agregar(nuevos, anteriores, dias_leidos, desde):
    """Los días leídos se reemplazan completos, como en el panel; así no se duplica una sesión que cambió de hora."""
    return [x for x in anteriores if x.get('fecha', '') >= desde and x['fecha'] not in dias_leidos] + nuevos


def guardar(ruta, datos):
    with open(ruta + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(ruta + '.tmp', ruta)


def abrir(url):
    from scrapling.fetchers import StealthyFetcher
    # wait: camara.cl hace una verificación automática de unos segundos antes de entregar la página.
    r = StealthyFetcher.fetch(url, headless=True, timeout=45000, wait=4000, retries=1)
    if r.status != 200:
        raise LecturaRara(f'la página respondió {r.status} (rechazo o verificación)')
    return r.html_content


def principal(abrir=abrir, hoy=None, pausa=PAUSA, copias=False):
    hoy = hoy or A.hoy_chile()
    ahora = A.ahora_chile().replace(tzinfo=None).isoformat(timespec='minutes')
    paginas, horas = 0, []

    def abrir_copia(url):
        datos, leido = A.copia(url)
        if not datos:
            raise LecturaRara('no hay una copia reciente en data/lecturas/')
        horas.append(leido[:16])
        return G.texto(datos)

    if copias:
        abrir, pausa = abrir_copia, 0

    def hora_nueva(anterior):
        """Hora real de lectura, o None si el archivo ya tiene algo igual o más nuevo (por ejemplo, cargado en el panel)."""
        if not copias:
            return ahora
        leido = min(horas[-2:])   # cada archivo sale de dos páginas
        return leido if leido > str(anterior or '')[:16] else None

    def leer(pagina, dias, parse):
        nonlocal paginas
        salida = []
        for d in dias:
            if paginas:
                time.sleep(pausa)
            paginas += 1
            anno, semana, _ = (hoy + dt.timedelta(days=d)).isocalendar()
            url = f'{BASE}{pagina}?prmSemana={anno}-{semana:02d}'
            try:
                html = abrir(url)
            except Exception as e:  # noqa: BLE001  camara.cl rechaza algunas lecturas y acepta la siguiente
                print(f'{url}: {e}. Se reintenta una vez.', file=sys.stderr, flush=True)
                time.sleep(pausa * 6)
                html = abrir(url)
            salida.append(parse(html))
        return salida

    def citaciones():
        nuevas = [c for p in leer('citaciones_semana.aspx', (0, 7), parse_citaciones) for c in p]
        if not nuevas:
            raise LecturaRara('las dos semanas vienen vacías')
        previo = G.leer_json(CITACIONES, {})
        leido = hora_nueva(previo.get('leido'))
        if not leido:
            return len(nuevas), len(previo['sesiones'])
        todas = agregar(nuevas, previo.get('sesiones', []), {c['fecha'] for c in nuevas},
                        (hoy - dt.timedelta(days=DIAS_CITACIONES)).isoformat())
        todas.sort(key=lambda c: (c['fecha'], c['horario'], c['organo']))
        guardar(CITACIONES, {'leido': leido, 'fuente': BASE + 'citaciones_todas.aspx', 'cargado_por': 'scraper', 'sesiones': todas})
        return len(nuevas), len(todas)

    def resultados():
        leidas = leer('resultados_semana.aspx', (-7, 0), parse_resultados)
        nuevos = [r for _, rs in leidas for r in rs]
        if not nuevos:
            raise LecturaRara('las dos semanas vienen sin resultados de proyectos')
        previo = G.leer_json(RESULTADOS, {})
        previa = str(previo.get('actualizado') or '')[:16]
        if previa and previo.get('cargado_por') != 'scraper':   # el panel anota esta hora en UTC
            previa = dt.datetime.fromisoformat(previa + '+00:00').astimezone(A.ZONA_CHILE).isoformat()[:16]
        leido = hora_nueva(previa)
        if not leido:
            return len(nuevos), len(previo['resultados'])
        todos = agregar(nuevos, previo.get('resultados', []), {s['fecha'] for ss, _ in leidas for s in ss},
                        (hoy - dt.timedelta(days=DIAS_RESULTADOS)).isoformat())
        todos.sort(key=lambda r: (r['fecha'], r['hora']), reverse=True)
        guardar(RESULTADOS, {'actualizado': leido, 'fuente': 'Cámara de Diputadas y Diputados, resultados de comisiones (camara.cl)',
                             'cargado_por': 'scraper', 'resultados': todos})
        return len(nuevos), len(todos)

    fallas = 0
    for nombre, tarea in (('Citaciones', citaciones), ('Resultados', resultados)):
        try:
            print('{}: {} leídas, {} en el archivo.'.format(nombre, *tarea()), flush=True)
        except Exception as e:  # noqa: BLE001  red, navegador o página inesperada
            fallas += 1
            print(f'{nombre}: {e}. Se conserva el archivo anterior.', file=sys.stderr)
    return 1 if fallas else 0


if __name__ == '__main__':
    sys.exit(principal(copias='--copias' in sys.argv))
