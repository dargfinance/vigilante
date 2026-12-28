#!/usr/bin/env python3
"""¿Responde DargERP? Se corre cada 5 minutos desde GitHub Actions (#47).

Lee y escribe estado.json: {"fallas": n, "avisado": bool}. A la tercera falla seguida envía
"DargERP no responde"; cuando vuelve, "DargERP volvió". No repite correos mientras siga caído.
Si el correo falla, lo reintenta en la revisión siguiente. Nunca termina con error: GitHub enviaría
un correo propio por cada ejecución fallida.
Variables: SALUD_URL, CORREO_USUARIO, CORREO_CLAVE_APP, CORREO_PARA, SIMULAR_CAIDA (true para probar).
"""
import json
import os
import smtplib
import ssl
import sys
import urllib.request
from email.message import EmailMessage
from pathlib import Path

LIMITE = 3
ESTADO = Path(os.environ.get('ESTADO', 'estado.json'))


def responde(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'vigilante/1.0'}), timeout=20) as r:
            return json.loads(r.read(4096)).get('ok') is True
    except Exception:
        return False


def decidir(estado, ok):
    """(estado nuevo, aviso) — aviso: None, 'caida' o 'vuelta'."""
    fallas, avisado = int(estado.get('fallas', 0)), bool(estado.get('avisado'))
    if ok:
        return {'fallas': 0, 'avisado': False}, 'vuelta' if avisado else None
    fallas = min(fallas + 1, 9999)
    return {'fallas': fallas, 'avisado': avisado}, 'caida' if fallas >= LIMITE and not avisado else None


def enviar(aviso):
    asunto, texto = {
        'caida': ('DargERP no responde 🚨', f'DargERP no respondió en {LIMITE} revisiones seguidas (unos 10 a 15 minutos).\n\n'
                  'Mientras esté caído no se sincronizan órdenes ni se emiten boletas.\nQué hacer: docs/ESTADO_operacion_autonoma.md, "Si DargERP no responde".'),
        'vuelta': ('DargERP volvió ✅', 'DargERP responde de nuevo. El sync de órdenes recupera solo lo que faltó.'),
    }[aviso]
    m = EmailMessage()
    m['From'], m['To'], m['Subject'] = os.environ['CORREO_USUARIO'], os.environ['CORREO_PARA'], asunto
    m.set_content(texto)
    with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=30, context=ssl.create_default_context()) as s:
        s.login(os.environ['CORREO_USUARIO'], os.environ['CORREO_CLAVE_APP'].replace(' ', ''))
        s.send_message(m)


def main(enviar=enviar):
    try:
        antes = json.loads(ESTADO.read_text())
    except (OSError, ValueError):
        antes = {'fallas': 0, 'avisado': False}
    ok = os.environ.get('SIMULAR_CAIDA') != 'true' and responde(os.environ['SALUD_URL'])
    nuevo, aviso = decidir(antes, ok)
    if aviso:
        try:
            enviar(aviso)
            nuevo['avisado'] = aviso == 'caida'
        except Exception as e:
            print(f'::warning::No se pudo enviar el correo ({type(e).__name__})')
            nuevo['avisado'] = aviso == 'vuelta'        # queda pendiente para la próxima revisión
    print(f"{'responde' if ok else 'NO responde'} · fallas seguidas: {nuevo['fallas']}{' · aviso: ' + aviso if aviso else ''}")
    ESTADO.write_text(json.dumps(nuevo))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f"cambio={'si' if nuevo != antes else 'no'}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
