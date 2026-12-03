"""Public browser ports for the two simulation web services."""
import os


def public_ports(environ=None):
    values = os.environ if environ is None else environ
    result = {}
    for key, variable, default in (
        ('calibration_port', 'PIPER_CALIBRATION_PORT', '20880'),
        ('canvas_port', 'PIPER_CANVAS_PORT', '20881'),
    ):
        raw = values.get(variable, default)
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
            raise ValueError(variable + ' must be an integer port between 1 and 65535')
        port = int(raw)
        if not 1 <= port <= 65535:
            raise ValueError(variable + ' must be between 1 and 65535')
        result[key] = port
    if result['calibration_port'] == result['canvas_port']:
        raise ValueError('Calibration and Canvas require different public ports')
    return result
