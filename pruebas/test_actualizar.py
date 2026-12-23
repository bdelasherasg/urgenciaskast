"""Pruebas de scripts/actualizar.py: ningún proyecto publicado desaparece porque el Senado no responda."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import actualizar as A  # noqa: E402


def proyecto(boletin, **extra):
    return {'boletin': boletin, 'urgencia_actual': 'Suma', 'estado': 'En tramitación', 'etapa': 'Primer trámite constitucional',
            'urgencias': [{'tipo': 'Suma', 'ingreso': '2026-11-20', 'retiro': None, 'camara': 'Senado', 'oficio': '1'}],
            'tramites': [], **extra}


class ConservaPublicados(unittest.TestCase):
    def correr(self, respuesta):
        """Publicados: un mensaje (está en la lista de la Cámara) y una moción (no está). Devuelve lo que queda."""
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, 'urgencias.json')
            with open(ruta, 'w', encoding='utf-8') as f:
                json.dump({'proyectos': [proyecto('18000-05'), proyecto('17000-07', sin_confirmar_desde='2026-11-30')]}, f)
            with mock.patch.multiple(A, SALIDA=ruta, candidatos=lambda: ['18000-05'], errores=[], fallidos=set(),
                                     bajar=lambda url, *a, **k: respuesta(url)):
                A.principal()
            with open(ruta, encoding='utf-8') as f:
                return {p['boletin']: p for p in json.load(f)['proyectos']}

    def test_sin_respuesta_se_conservan_todos_con_su_marca(self):
        quedan = self.correr(lambda url: None)
        self.assertEqual(set(quedan), {'18000-05', '17000-07'})
        self.assertEqual(quedan['17000-07']['sin_confirmar_desde'], '2026-11-30')

    def test_una_respuesta_sin_proyecto_no_borra(self):
        self.assertEqual(set(self.correr(lambda url: b'<proyectos></proyectos>')), {'18000-05', '17000-07'})

    def test_si_el_senado_confirma_que_ya_no_tiene_urgencia_sale(self):
        xml = b'<proyectos><proyecto><descripcion><boletin>17000-07</boletin><urgencia_actual>Sin urgencia</urgencia_actual></descripcion></proyecto></proyectos>'
        self.assertEqual(set(self.correr(lambda url: xml if '17000' in url else None)), {'18000-05'})

    def test_al_confirmarse_se_quita_la_marca(self):
        xml = ('<proyectos><proyecto><descripcion><boletin>17000-07</boletin><urgencia_actual>Suma</urgencia_actual><estado>En tramitación</estado>'
               '</descripcion><urgencias><urgencia><TIPO>Suma</TIPO><FECHAINGRESO>10/12/2026</FECHAINGRESO></urgencia></urgencias></proyecto></proyectos>').encode()
        self.assertNotIn('sin_confirmar_desde', self.correr(lambda url: xml if '17000' in url else None)['17000-07'])


if __name__ == '__main__':
    unittest.main()
