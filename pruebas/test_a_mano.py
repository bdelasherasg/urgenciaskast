"""Carga manual del Senado: datos copiados por el equipo en el panel cuando el Senado rechaza la consulta automática."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import actualizar as A  # noqa: E402
import agenda  # noqa: E402


def xml(boletin, urgencia, ingreso):
    return (f'<proyectos><proyecto><descripcion><boletin>{boletin}</boletin><titulo>Título</titulo><fecha_ingreso>09/09/2026</fecha_ingreso>'
            f'<iniciativa>Mensaje</iniciativa><camara_origen>C.Diputados</camara_origen><urgencia_actual>{urgencia}</urgencia_actual>'
            '<etapa>Primer trámite constitucional (C.Diputados)</etapa><subetapa/><estado>En tramitación</estado></descripcion>'
            f'<tramitacion/><urgencias><urgencia><TIPO>{urgencia}</TIPO><FECHAINGRESO>{ingreso}</FECHAINGRESO><FECHARETIRO/>'
            '<MENSAJEINGRESO>1</MENSAJEINGRESO><CAMARAINGRESO>C.Diputados</CAMARAINGRESO></urgencia></urgencias></proyecto></proyectos>')


class CargaManual(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.previo = {k: getattr(A, k) for k in ('SALIDA', 'A_MANO', 'bajar', 'hoy_chile', 'candidatos')}
        A.SALIDA, A.A_MANO = os.path.join(self.dir.name, 'urgencias.json'), os.path.join(self.dir.name, 'a_mano')
        os.mkdir(A.A_MANO)
        A.bajar = lambda url, *a, **k: None          # el Senado no responde
        A.hoy_chile = lambda: dt.date(2026, 12, 25)
        A.candidatos = lambda: []
        A.fallidos.clear()

    def tearDown(self):
        for k, v in self.previo.items():
            setattr(A, k, v)
        A.fallidos.clear()
        self.dir.cleanup()

    def publicar(self, *proyectos):
        with open(A.SALIDA, 'w', encoding='utf-8') as f:
            json.dump({'senado_al': '2026-11-30T05:35-03:00', 'proyectos': list(proyectos)}, f)

    def cargar(self, boletin, leido, urgencia='Suma', ingreso='20/12/2026'):
        with open(os.path.join(A.A_MANO, boletin + '.json'), 'w', encoding='utf-8') as f:
            json.dump({'leido': leido, 'xml': xml(boletin, urgencia, ingreso)}, f)

    def correr(self):
        A.principal()
        with open(A.SALIDA, encoding='utf-8') as f:
            d = json.load(f)
        return d, {p['boletin']: p for p in d['proyectos']}

    def anterior(self, boletin):
        return A.leer_proyecto(xml(boletin, 'Suma', '20/11/2026'), boletin)

    def test_un_proyecto_publicado_no_desaparece_aunque_fallen_las_busquedas(self):
        self.publicar(self.anterior('18001-07'))
        d, ps = self.correr()
        self.assertIn('18001-07', ps)
        self.assertEqual(d['conservados_sin_respuesta'], 1)

    def test_lo_copiado_a_mano_reemplaza_lo_anterior_y_no_borra_el_aviso(self):
        self.publicar(self.anterior('18001-07'))
        self.cargar('18001-07', '2026-12-25T17:00')
        self.cargar('18002-07', '2026-12-25T17:00')   # proyecto nuevo, no estaba en el sitio
        d, ps = self.correr()
        self.assertEqual(ps['18001-07']['urgencia_vigente']['estado'], 'vigente')
        self.assertEqual(ps['18002-07']['leido_a_mano'], '2026-12-25T17:00')
        self.assertEqual((d['cargados_a_mano'], d['conservados_sin_respuesta']), (2, 0))
        self.assertEqual(d['senado_al'], '2026-11-30T05:35-03:00')

    def test_si_perdio_la_urgencia_sale_de_la_lista(self):
        self.publicar(self.anterior('18001-07'), self.anterior('18003-07'))
        self.cargar('18001-07', '2026-12-25T17:00', urgencia='')
        self.assertEqual(set(self.correr()[1]), {'18003-07'})

    def test_una_copia_anterior_a_la_lectura_automatica_no_se_usa(self):
        self.cargar('18001-07', '2026-11-20T10:00')
        self.assertIsNone(A.detalle_a_mano('18001-07', '2026-11-30T05:35-03:00'))

    def test_una_copia_ilegible_no_detiene_la_actualizacion(self):
        with open(os.path.join(A.A_MANO, '18001-07.json'), 'w') as f:
            f.write('{"leido": "2026-12-25T17:00", "xml": "<proyecto>"}')
        self.assertIsNone(A.detalle_a_mano('18001-07', ''))

    def test_citaciones_del_senado(self):
        ruta, anterior = os.path.join(self.dir.name, 'c.json'), agenda.CITACIONES_SENADO
        with open(ruta, 'w') as f:
            json.dump({'leido': '2026-12-25T17:00', 'sesiones': [{'fecha': '2026-12-28', 'horario': '09:30 a 11:00', 'organo': 'Comisión de Economía',
                                                                  'boletines': ['18286-03'], 'materias': ['x']}]}, f)
        agenda.CITACIONES_SENADO = ruta
        try:
            s = agenda.citaciones_asistidas('2026-12-25', '2027-01-08', dt.date(2026, 12, 25), 'Senado')[0][0]
        finally:
            agenda.CITACIONES_SENADO = anterior
        self.assertEqual((s['camara'], s['hora'], s['asistida']), ('Senado', '09:30', True))
        self.assertIn('senado.cl', s['fuente'])


if __name__ == '__main__':
    unittest.main()
