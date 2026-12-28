#!/usr/bin/env python3
"""Actualiza data/urgencias.json con las urgencias vigentes del Ejecutivo.

Fuentes:
  - Cámara de Diputadas y Diputados: mensajes ingresados por año (datos abiertos).
  - Senado: proyectos con movimiento por fecha y detalle de cada boletín, con su
    historial de urgencias (servicio público wspublico).
  - data/boletines_extra.txt: boletines que se quieran seguir aunque no aparezcan arriba.
  - data/lecturas/: copias de las páginas que rechazan esta consulta, leídas por scripts/lector_chrome.mjs. bajar() las
    usa si la consulta directa falla y tienen menos de DIAS_COPIA días.
  - data/senado_a_mano/: la misma información del Senado, copiada por el equipo en el panel. Solo se usa si el
    Senado no responde a la consulta automática y es más reciente que la copia de data/lecturas/.

Incluye mensajes y mociones: la urgencia la pone el Ejecutivo en ambos casos.
Usa solo la biblioteca estándar de Python. Si no logra obtener ningún proyecto,
no sobrescribe el archivo existente y termina con error, para no publicar un sitio vacío.
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TiempoAgotado, as_completed
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, 'data', 'urgencias.json')
EXTRA = os.path.join(RAIZ, 'data', 'boletines_extra.txt')
LECTURAS = os.path.join(RAIZ, 'data', 'lecturas')     # indice.json: {dirección: {archivo, leido}}
DIAS_COPIA = 4                          # cubre un fin de semana largo sin lecturas
A_MANO = os.path.join(RAIZ, 'data', 'senado_a_mano')   # un archivo por boletín, escrito por el panel de revisión

# Niveles de urgencia que se publican. Para sumar las simples, agregar 'Simple'
# aquí y en assets/config.js.
NIVELES = ['Discusión inmediata', 'Suma']
# Ley 18.918, art. 27: plazo en la cámara requerida, en días corridos (art. 70), desde que se da cuenta.
PLAZOS = {'Discusión inmediata': 6, 'Suma': 15, 'Simple': 30}
# Ley 18.918, art. 28: plazos en comisión mixta y en cada cámara al tratar su informe.
PLAZOS_MIXTA = {'Discusión inmediata': 2, 'Suma': 5, 'Simple': 10}
INICIO = dt.date(2026, 3, 11)          # inicio del gobierno
DIAS_MOVIMIENTO = 21                    # días hacia atrás para buscar proyectos con movimiento

URL_CAMARA_MENSAJES = 'https://opendata.camara.cl/camaradiputados/WServices/WSLegislativo.asmx/retornarMensajesXAnno?prmAnno={anno}'
URL_SENADO_FECHA = 'https://tramitacion.senado.cl/wspublico/tramitacion.php?fecha={fecha}'
URL_SENADO_BOLETIN = 'https://tramitacion.senado.cl/wspublico/tramitacion.php?boletin={num}'
URL_PORTAL_URGENCIAS = 'https://portallegislativo.senado.cl/urgencias'
URL_FICHA_SENADO = 'https://portallegislativo.senado.cl/proyectos-ley?boletin={boletin}'
URL_FICHA_CAMARA = 'https://www.camara.cl/legislacion/ProyectosDeLey/tramitacion.aspx?prmBOLETIN={boletin}'

CABECERAS = {'User-Agent': 'UrgenciasKast/1.0 (seguimiento legislativo; contacto en el sitio)'}
RE_BOLETIN = re.compile(r'\b(\d{3,5})-(\d{2})\b')

# Consultas simultáneas al Senado y tope de tiempo total. El servicio del Senado a veces tarda
# unos 30 segundos por respuesta; con consultas una tras otra, la acción no alcanzaba a terminar.
HILOS = 5
TIEMPO_MAXIMO = 18 * 60   # segundos para todas las consultas de detalle

errores = []
fallidos = set()   # boletines cuyo detalle no se pudo bajar (red o XML inválido)


# Los servidores de GitHub trabajan en hora UTC: pasadas las 21:00 en Chile ya es «mañana» allá. Todo lo que dependa de
# «hoy» (plazos, ventana de la agenda, qué sesiones ya pasaron) se calcula con la fecha de Chile.
ZONA_CHILE = ZoneInfo('America/Santiago')


def ahora_chile():
    return dt.datetime.now(ZONA_CHILE)


def hoy_chile():
    return ahora_chile().date()


leidas = {}   # dirección → hora real de lectura, cuando lo último que entregó bajar() fue una copia


def copia(url):
    """(contenido, hora de lectura) de la copia de data/lecturas/, o (None, '') si no hay una reciente."""
    try:
        with open(os.path.join(LECTURAS, 'indice.json'), encoding='utf-8') as f:
            x = json.load(f)[url]
        if ahora_chile() - dt.datetime.fromisoformat(x['leido']) > dt.timedelta(days=DIAS_COPIA):
            return None, ''
        with open(os.path.join(LECTURAS, os.path.basename(x['archivo'])), 'rb') as f:
            return f.read(), x['leido']
    except (OSError, ValueError, KeyError, TypeError):
        return None, ''


def hora_lectura(url):
    """Cuándo se leyó de verdad lo que entregó bajar(url): la hora de la copia o, si respondió la fuente, ahora."""
    return leidas.get(url) or ahora_chile().isoformat(timespec='minutes')


def bajar(url, intentos=2, timeout=25):
    leidas.pop(url, None)
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers=CABECERAS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # red, tiempo de espera o error HTTP
            if i == intentos - 1:
                datos, leido = copia(url)
                if datos:
                    leidas[url] = leido
                    return datos
                errores.append(f'{url}: {e}')
                return None
            time.sleep(3 * (i + 1))


def en_paralelo(funcion, elementos, limite=None, etiqueta='consultas'):
    """Aplica funcion a cada elemento con HILOS consultas simultáneas. Devuelve {elemento: resultado}
    con lo que alcanzó a terminar dentro del límite; lo pendiente queda fuera y se informa."""
    resultados = {}
    if not elementos:
        return resultados
    limite = TIEMPO_MAXIMO if limite is None else limite
    inicio = time.monotonic()
    ex = ThreadPoolExecutor(max_workers=HILOS)
    futuros = {ex.submit(funcion, x): x for x in elementos}
    try:
        for i, f in enumerate(as_completed(futuros, timeout=limite), 1):
            try:
                resultados[futuros[f]] = f.result()
            except Exception as e:  # un error en un proyecto no detiene a los demás
                errores.append(f'{futuros[f]}: {e}')
            if i % 25 == 0:
                print(f'  {etiqueta}: {i}/{len(elementos)} ({time.monotonic() - inicio:.0f} s)', flush=True)
    except TiempoAgotado:
        pendientes = len(elementos) - len(resultados)
        errores.append(f'{etiqueta}: tiempo máximo agotado; {pendientes} sin respuesta')
        print(f'  {etiqueta}: tiempo máximo agotado, {pendientes} sin respuesta', flush=True)
    ex.shutdown(wait=False, cancel_futures=True)
    return resultados


def fecha_iso(texto):
    texto = (texto or '').strip()
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', texto)
    if not m:
        return None
    d, mes, a = map(int, m.groups())
    try:
        return dt.date(a, mes, d).isoformat()
    except ValueError:
        return None


def txt(nodo, etiqueta):
    if nodo is None:
        return ''
    hijo = nodo.find(etiqueta)
    return (hijo.text or '').strip() if hijo is not None and hijo.text else ''


def normalizar_urgencia(t):
    t = (t or '').strip().lower()
    if 'inmediata' in t:
        return 'Discusión inmediata'
    if 'suma' in t:
        return 'Suma'
    if 'simple' in t:
        return 'Simple'
    return ''


def normalizar_camara(t):
    t = (t or '').lower()
    if 'senado' in t:
        return 'Senado'
    if 'diput' in t or t.startswith('c.') or 'cámara' in t or 'camara' in t:
        return 'Cámara de Diputados'
    return ''


def candidatos():
    boletines = set()
    hoy = hoy_chile()
    for anno in sorted({INICIO.year, hoy.year}):
        datos = bajar(URL_CAMARA_MENSAJES.format(anno=anno))
        if datos:
            for num, suf in RE_BOLETIN.findall(datos.decode('utf-8', 'replace')):
                boletines.add(f'{num}-{suf}')
    fechas = [(hoy - dt.timedelta(days=i)).strftime('%d/%m/%Y') for i in range(DIAS_MOVIMIENTO)]
    por_fecha = en_paralelo(lambda f: bajar(URL_SENADO_FECHA.format(fecha=f)), fechas, limite=5 * 60,
                            etiqueta='movimiento por fecha')
    for datos in por_fecha.values():
        if datos:
            for num, suf in RE_BOLETIN.findall(datos.decode('latin-1', 'replace')):
                boletines.add(f'{num}-{suf}')
    try:
        portal = json.loads(copia(URL_PORTAL_URGENCIAS)[0] or b'{}').get('data', [])
        boletines |= {x['BOLETIN'] for x in portal if normalizar_urgencia(x['URGENCIA']) in NIVELES}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        errores.append(f'{URL_PORTAL_URGENCIAS}: copia ilegible ({e})')
    if os.path.exists(EXTRA):
        with open(EXTRA, encoding='utf-8') as f:
            for linea in f:
                m = None if linea.lstrip().startswith('#') else RE_BOLETIN.search(linea)
                if m:
                    boletines.add(f'{m.group(1)}-{m.group(2)}')
    return sorted(boletines)


def detalle(boletin):
    num = boletin.split('-')[0]
    datos = bajar(URL_SENADO_BOLETIN.format(num=num))
    if not datos:
        fallidos.add(boletin)
        return None
    try:
        return leer_proyecto(datos, boletin)
    except ET.ParseError as e:
        errores.append(f'{boletin}: XML inválido ({e})')
        fallidos.add(boletin)
        return None


def detalle_a_mano(boletin, senado_al=''):
    """Detalle copiado por el equipo desde la página del Senado, si es posterior a la última lectura automática completa."""
    try:
        with open(os.path.join(A_MANO, f'{boletin}.json'), encoding='utf-8') as f:
            d = json.load(f)
        if d['leido'][:16] <= (senado_al or '')[:16]:
            return None
        p = leer_proyecto(d['xml'], boletin)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as e:
        errores.append(f'{boletin}: carga manual ilegible ({e})')
        return None
    if p:
        p['leido_a_mano'] = d['leido']
    return p


def copia_leida(boletin):
    """Hora de la copia de donde salió la ficha del proyecto; vacío si respondió el Senado."""
    return leidas.get(URL_SENADO_BOLETIN.format(num=boletin.split('-')[0]), '')


def mas_reciente(boletin, p, senado_al=''):
    """Entre la ficha obtenida y la copiada a mano, la más reciente. Lo que respondió el Senado recién vale siempre."""
    if p and not copia_leida(boletin):
        return p
    return detalle_a_mano(boletin, copia_leida(boletin) if p else senado_al) or p


def cargados_a_mano():
    try:
        return {f[:-5] for f in os.listdir(A_MANO) if f.endswith('.json')}
    except FileNotFoundError:
        return set()


def leer_proyecto(datos, boletin):
    raiz = ET.fromstring(datos)
    proy = raiz.find('.//proyecto')
    if proy is None:
        fallidos.add(boletin)   # una respuesta sin proyecto no confirma nada
        return None
    d = proy.find('descripcion')
    iniciativa = txt(d, 'iniciativa')
    actual = normalizar_urgencia(txt(d, 'urgencia_actual'))

    urgencias = []
    for u in proy.findall('./urgencias/urgencia'):
        urgencias.append({
            'tipo': normalizar_urgencia(txt(u, 'TIPO')) or txt(u, 'TIPO'),
            'ingreso': fecha_iso(txt(u, 'FECHAINGRESO')),
            'retiro': fecha_iso(txt(u, 'FECHARETIRO')),
            'camara': normalizar_camara(txt(u, 'CAMARAINGRESO')),
            'oficio': txt(u, 'MENSAJEINGRESO'),
        })
    urgencias.sort(key=lambda u: u['ingreso'] or '')

    tramites = []
    for t in proy.findall('./tramitacion/tramite'):
        tramites.append({
            'fecha': fecha_iso(txt(t, 'FECHA')),
            'descripcion': txt(t, 'DESCRIPCIONTRAMITE'),
            'etapa': txt(t, 'ETAPDESCRIPCION'),
            'camara': normalizar_camara(txt(t, 'CAMARATRAMITE')),
        })
    tramites.sort(key=lambda t: t['fecha'] or '')

    boletin_oficial = txt(d, 'boletin') or boletin
    m = RE_BOLETIN.search(boletin_oficial)
    if m:
        boletin_oficial = f'{m.group(1)}-{m.group(2)}'

    return {
        'boletin': boletin_oficial,
        'titulo': txt(d, 'titulo'),
        'fecha_ingreso': fecha_iso(txt(d, 'fecha_ingreso')),
        'iniciativa': iniciativa,
        'camara_origen': normalizar_camara(txt(d, 'camara_origen')) or txt(d, 'camara_origen'),
        'urgencia_actual': actual,
        'etapa': txt(d, 'etapa'),
        'subetapa': txt(d, 'subetapa'),
        'estado': txt(d, 'estado'),
        'urgencias': urgencias,
        'tramites': tramites,
        'enlaces': {
            'senado': URL_FICHA_SENADO.format(boletin=boletin_oficial),
            'camara': URL_FICHA_CAMARA.format(boletin=boletin_oficial),
            'mensaje': txt(d, 'link_mensaje_mocion'),
        },
    }


ETAPAS_FUERA = ('tramitación terminada', 'tribunal constitucional', 'aprobacion presidencial', 'aprobación presidencial', 'archivad', 'retirad')


def en_congreso(p):
    estado = (p.get('estado') or '').lower()
    etapa = (p.get('etapa') or '').lower()
    if estado and estado != 'en tramitación' and estado != 'en tramitacion':
        return False
    return not any(x in etapa for x in ETAPAS_FUERA)


def depurar_urgencias(urgencias):
    """Quita duplicados del servicio del Senado.

    - Entradas idénticas (mismo tipo, fecha y oficio).
    - Entradas sin cámara que repiten el tipo y la fecha de otra con cámara: corresponden al
      número del mensaje de ingreso, no a una urgencia distinta.
    """
    vistos, salida = set(), []
    for u in urgencias:
        clave = (u.get('tipo'), u.get('ingreso'), u.get('oficio'))
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(u)
    con_camara = {(u['tipo'], u['ingreso']) for u in salida if u.get('camara')}
    salida = [u for u in salida if u.get('camara') or (u['tipo'], u['ingreso']) not in con_camara]
    salida.sort(key=lambda u: (u.get('ingreso') or '', u.get('oficio') or ''))
    return salida


RE_DESPACHO = re.compile(r'oficio\s+de\s+ley|c[aá]mara\s+revisora|c[aá]mara\s+de\s+origen', re.I)


def otra_camara(c):
    return {'Senado': 'Cámara de Diputados', 'Cámara de Diputados': 'Senado'}.get(c, '')


def completar(p, hoy=None):
    hoy = hoy or hoy_chile()
    inicio = INICIO.isoformat()
    p['urgencias'] = depurar_urgencias(p.get('urgencias') or [])
    del_gobierno = [u for u in p['urgencias'] if (u['ingreso'] or '') >= inicio]

    # Renovación: el gobierno vuelve a poner una urgencia del mismo tipo.
    # Cambio de tipo: pasa de una urgencia a otra (por ejemplo, de suma a discusión inmediata).
    renovaciones = cambios = 0
    for a, b in zip(del_gobierno, del_gobierno[1:]):
        if a['tipo'] == b['tipo']:
            renovaciones += 1
        else:
            cambios += 1
    p['renovaciones'] = renovaciones
    p['cambios_tipo'] = cambios
    p['urgencias_gobierno'] = len(del_gobierno)

    actual = p.get('urgencia_actual') or ''
    del_tipo = [u for u in p['urgencias'] if u['tipo'] == actual]
    abiertas = [u for u in del_tipo if not u['retiro']]
    vig = abiertas[-1] if abiertas else (del_tipo[-1] if del_tipo else (del_gobierno[-1] if del_gobierno else None))

    ultimo = next((t for t in reversed(p.get('tramites') or []) if t.get('camara')), None)
    p['camara_actual'] = ultimo['camara'] if ultimo else p.get('camara_origen', '')
    texto_etapa = ((p.get('etapa') or '') + ' ' + (p.get('subetapa') or '')).lower()
    mixta = 'mixta' in texto_etapa

    vigente = {'tipo': actual, 'desde': None, 'vence': None, 'camara': '', 'estado': 'sin_dato', 'plazo_dias': None}
    if vig and vig['ingreso']:
        plazo = (PLAZOS_MIXTA if mixta else PLAZOS).get(actual or vig['tipo'], 0)
        desde = dt.date.fromisoformat(vig['ingreso'])
        vence = desde + dt.timedelta(days=plazo)
        vigente.update({'tipo': actual or vig['tipo'], 'desde': vig['ingreso'], 'vence': vence.isoformat(),
                        'camara': vig.get('camara') or '', 'plazo_dias': plazo, 'oficio': vig.get('oficio') or ''})
        # El proyecto salió de la cámara donde corría la urgencia: el plazo se cuenta de nuevo
        # cuando la otra cámara dé cuenta de una urgencia (art. 27).
        despachado = any(
            (t.get('fecha') or '') >= vig['ingreso'] and RE_DESPACHO.search(t.get('descripcion') or '')
            and (not vig.get('camara') or t.get('camara') == vig.get('camara'))
            for t in (p.get('tramites') or [])
        )
        if not despachado and 'revisora' in (p.get('subetapa') or '').lower():
            despachado = normalizar_camara(p.get('etapa') or '') == vig.get('camara')
        if 'finaliz' in texto_etapa:
            # Ambas cámaras terminaron de votarlo; la cámara de origen lo comunica.
            vigente['estado'] = 'finalizado'
        elif despachado and not mixta:
            vigente['estado'] = 'en_espera'
            if vig.get('camara'):
                p['camara_actual'] = otra_camara(vig['camara'])
        else:
            vigente['estado'] = 'vigente' if vence >= hoy else 'vencida'
        vigente['mixta'] = mixta
    p['urgencia_vigente'] = vigente
    if p.get('fecha_ingreso'):
        p['dias_tramite'] = (hoy - dt.date.fromisoformat(p['fecha_ingreso'])).days
    else:
        p['dias_tramite'] = None
    return p


def orden(p):
    v = p['urgencia_vigente']
    grupo = {'vigente': 0, 'vencida': 1, 'en_espera': 2, 'finalizado': 3}.get(v.get('estado'), 4)
    return (grupo, v.get('vence') or '9999', p['boletin'])


def recalcular():
    """Recalcula los campos derivados del archivo existente, sin consultar fuentes."""
    with open(SALIDA, encoding='utf-8') as f:
        datos = json.load(f)
    for p in datos['proyectos']:
        completar(p)
    datos['proyectos'] = [p for p in datos['proyectos'] if p['urgencias_gobierno']]
    datos['proyectos'].sort(key=orden)
    with open(SALIDA, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    print(f'Recalculado: {len(datos["proyectos"])} proyectos.')


def principal():
    try:
        with open(SALIDA, encoding='utf-8') as f:
            previo = json.load(f)
    except (OSError, ValueError):
        previo = {}
    anteriores = previo.get('proyectos', [])
    # Los ya publicados se consultan siempre: si fallan las búsquedas, no deben desaparecer del sitio.
    lista = sorted(set(candidatos()) | {p['boletin'] for p in anteriores} | cargados_a_mano())
    print(f'Boletines candidatos: {len(lista)}', flush=True)
    detalles = en_paralelo(detalle, lista, etiqueta='detalle de proyectos')
    previo_al = (previo.get('senado_al') or '')[:16]
    publicados = {p['boletin'] for p in anteriores}
    a_mano = {}
    for b in lista:
        if b in publicados and copia_leida(b) and copia_leida(b)[:16] < previo_al:
            fallidos.add(b)   # lo publicado es más nuevo que la copia
            detalles[b] = None
        p = mas_reciente(b, detalles.get(b), previo_al)
        if p and p.get('leido_a_mano'):
            a_mano[b] = p
    detalles.update(a_mano)
    proyectos = []
    for b in lista:
        p = detalles.get(b)
        if not p or any(x['boletin'] == p['boletin'] for x in proyectos):
            continue   # sin respuesta, o el mismo proyecto citado también con otra terminación (18314-26 por 18314-07)
        if p['urgencia_actual'] not in NIVELES:
            continue
        if not en_congreso(p):
            continue  # ya despachado, publicado, archivado o fuera del Congreso
        p = completar(p)
        if not p['urgencias_gobierno']:
            continue  # urgencia puesta antes de este gobierno
        proyectos.append(p)

    # Proyectos que ya estaban publicados y que esta vez no se pudieron consultar (el Senado no
    # respondió a tiempo): se conservan con sus datos anteriores, en vez de desaparecer del sitio.
    sin_respuesta = {b for b in lista if b not in detalles} | (fallidos - set(a_mano))
    conservados = 0
    nuevos = {p['boletin'] for p in proyectos}
    for p in anteriores:
        if p.get('boletin') in sin_respuesta and p['boletin'] not in nuevos:
            proyectos.append(completar(p))
            conservados += 1
    print(f'Con urgencia: {len(proyectos)} (conservados de la consulta anterior: {conservados}; cargados a mano: {len(a_mano)}; '
          f'sin respuesta del Senado: {len(sin_respuesta)})', flush=True)

    if not proyectos:
        print('No se obtuvo ningún proyecto. Se mantiene el archivo anterior.', file=sys.stderr)
        for e in errores[:20]:
            print('  ' + e, file=sys.stderr)
        sys.exit(1)

    proyectos.sort(key=orden)
    ahora = ahora_chile().isoformat(timespec='minutes')
    # Con copias, vale la hora en que se leyó la más antigua, no la de esta ejecución.
    leido = min([copia_leida(p['boletin']) for p in proyectos if copia_leida(p['boletin'])] or [ahora], key=lambda t: t[:16])
    salida = {
        'actualizado': ahora,
        # Última vez que el Senado respondió por todos los proyectos: si se atrasa, las páginas muestran un aviso.
        'senado_al': previo.get('senado_al') if conservados or a_mano else leido,
        'muestra': False,
        'inicio_gobierno': INICIO.isoformat(),
        'niveles': NIVELES,
        'fuentes': ['Senado, servicio wspublico de tramitación', 'Cámara de Diputadas y Diputados, datos abiertos'],
        'plazos': {'normal': PLAZOS, 'comision_mixta': PLAZOS_MIXTA},
        'proyectos': proyectos,
        'errores_de_consulta': len(errores),
        'conservados_sin_respuesta': conservados,
        'cargados_a_mano': len(a_mano),
    }
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    with open(SALIDA, 'w', encoding='utf-8') as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)
    print(f'Listo: {len(proyectos)} proyectos con urgencia. Errores de consulta: {len(errores)}', flush=True)
    for e in errores[:15]:
        print('  ' + e[:200], flush=True)


if __name__ == '__main__':
    if '--recalcular' in sys.argv:
        recalcular()
    else:
        principal()
