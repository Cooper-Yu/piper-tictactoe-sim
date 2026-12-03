"""Create a real EGL/OpenGL pbuffer and read back a rendered pixel."""
import ctypes as c
import json
import os

egl = c.CDLL('libEGL.so.1')
gl = c.CDLL('libGL.so.1')
pointer = c.c_void_p
integer = c.c_int


def signature(library, name, result, arguments):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = arguments
    return function


display = signature(egl, 'eglGetDisplay', pointer, [pointer])(None)
initialize = signature(egl, 'eglInitialize', integer, [pointer, c.POINTER(integer), c.POINTER(integer)])
major, minor = integer(), integer()
assert initialize(display, c.byref(major), c.byref(minor)), 'eglInitialize failed'
choose = signature(egl, 'eglChooseConfig', integer, [pointer, c.POINTER(integer), c.POINTER(pointer), integer, c.POINTER(integer)])
attributes = (integer * 13)(0x3033, 1, 0x3040, 8, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038)
config, count = pointer(), integer()
assert choose(display, attributes, c.byref(config), 1, c.byref(count)) and count.value, 'No OpenGL pbuffer config'
assert signature(egl, 'eglBindAPI', integer, [integer])(0x30A2)
surface = signature(egl, 'eglCreatePbufferSurface', pointer, [pointer, pointer, c.POINTER(integer)])(
    display, config, (integer * 5)(0x3057, 4, 0x3056, 4, 0x3038))
context = signature(egl, 'eglCreateContext', pointer, [pointer, pointer, pointer, c.POINTER(integer)])(
    display, config, None, (integer * 1)(0x3038))
assert surface and context, 'No rendering surface/context'
assert signature(egl, 'eglMakeCurrent', integer, [pointer, pointer, pointer, pointer])(display, surface, surface, context)
get_string = signature(gl, 'glGetString', c.c_char_p, [c.c_uint])
signature(gl, 'glClearColor', None, [c.c_float] * 4)(.25, .5, .75, 1.)
signature(gl, 'glClear', None, [c.c_uint])(0x00004000)
pixel = (c.c_ubyte * 4)()
signature(gl, 'glReadPixels', None, [integer] * 4 + [c.c_uint, c.c_uint, pointer])(0, 0, 1, 1, 0x1908, 0x1401, pixel)
report = dict(platform=os.environ.get('EGL_PLATFORM'), renderer=get_string(0x1F01).decode(),
              vendor=get_string(0x1F00).decode(), version=get_string(0x1F02).decode(),
              pixel=list(pixel), egl=f'{major.value}.{minor.value}')
report['hardware'] = 'd3d12' in report['renderer'].lower() and 'nvidia' in report['renderer'].lower()
report['pixel_passed'] = all(abs(value-expected) <= 1 for value, expected in zip(pixel, [64, 128, 191, 255]))
print(json.dumps(report))
signature(egl, 'eglTerminate', integer, [pointer])(display)
assert report['pixel_passed'], 'Rendered pixel did not match'
