# raices.py
"""
Módulo 6: Raíces de Ecuaciones y Métodos Numéricos (Bioma Ártico / Belugas 🐳❄️)
Versión corregida tras auditoría técnica + robustez en métodos abiertos.
"""
import math
import re
from flask import Blueprint, render_template, request, jsonify
from sympy import (
    Symbol, diff, lambdify,
    E as SymE, pi as SymPi, log as SymLog,
    sin, cos, tan, cot, sec, csc,
    asin, acos, atan, sinh, cosh, tanh,
    exp as SymExp, sqrt as SymSqrt, Abs as SymAbs,
)
from sympy.parsing.sympy_parser import (
    parse_expr,
    standard_transformations,
    convert_xor,
)

bp_raices = Blueprint('raices', __name__)

# ============================================================
# INTÉRPRETE DE ECUACIONES (tokenizador propio y seguro)
# ============================================================
_SUP = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ˣ', '0123456789+-x')
_RE_SUP = re.compile(r'[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ˣ]+')
_RE_NUM = re.compile(r'(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?')
_RE_PAL = re.compile(r'[a-zñ]+')
_RE_PREFIJO = re.compile(r'^\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*')
_RE_SUFIJO = re.compile(r'\s*=\s*0(?:\.0+)?\s*$')

_ALIAS = {
    'sin':  ['sin', 'sen', 'seno'],
    'cos':  ['cos', 'coseno'],
    'tan':  ['tan', 'tg', 'tangente'],
    'cot':  ['cot', 'ctg', 'cotan', 'cotangente'],
    'csc':  ['csc', 'cosec', 'cosecante'],
    'sec':  ['sec'],
    'asin': ['asin', 'arcsin', 'arcsen'],
    'acos': ['acos', 'arccos'],
    'atan': ['atan', 'arctan', 'arctg'],
    'sinh': ['sinh', 'senh'],
    'cosh': ['cosh'],
    'tanh': ['tanh', 'tgh'],
    'ln':   ['ln', 'in'],
    'log':  ['log'],
    'exp':  ['exp'],
    'sqrt': ['sqrt', 'raiz'],
    'Abs':  ['abs'],
}
_NOMBRES = {}
for _canon, _lista in _ALIAS.items():
    for _n in _lista:
        _NOMBRES[_n] = ('func', _canon)
_NOMBRES['pi'] = ('const', 'pi')
_NOMBRES['e'] = ('const', 'E')
_NOMBRES['x'] = ('x', 'x')
_ORDEN = sorted(_NOMBRES, key=len, reverse=True)


def _preparar(texto):
    s = str(texto).strip().lower()
    s = _RE_PREFIJO.sub('', s)
    s = _RE_SUFIJO.sub('', s)
    s = _RE_SUP.sub(lambda m: '^(' + m.group().translate(_SUP) + ')', s)
    for a, b in (('−', '-'), ('–', '-'), ('×', '*'), ('·', '*'), ('⋅', '*'),
                 ('÷', '/'), ('π', 'pi'), ('√', 'sqrt'), (',', '.'),
                 ('[', '('), (']', ')'), ('{', '('), ('}', ')')):
        s = s.replace(a, b)
    return s


def _descomponer(palabra):
    res, i = [], 0
    while i < len(palabra):
        for nombre in _ORDEN:
            if palabra.startswith(nombre, i):
                res.append(_NOMBRES[nombre])
                i += len(nombre)
                break
        else:
            ch = palabra[i]
            raise ValueError(
                f"El símbolo '{ch}' no está permitido en la ecuación. "
                f"Usa solo 'x', números, operadores (+, -, *, /, ^) y "
                f"funciones como sen, cos, tan, ln, log, e, π."
            )
    return res


def _tokenizar(s):
    toks, i, esp = [], 0, False
    while i < len(s):
        c = s[i]
        if c.isspace():
            esp = True
            i += 1
            continue
        m = _RE_NUM.match(s, i)
        if m:
            toks.append(('num', m.group(), esp))
            i = m.end()
        elif c.isalpha():
            m = _RE_PAL.match(s, i)
            if not m:
                raise ValueError(f"Símbolo no reconocido: '{c}'")
            primero = True
            for kind, val in _descomponer(m.group()):
                toks.append((kind, val, esp if primero else False))
                primero = False
            i = m.end()
        elif s.startswith('**', i):
            toks.append(('op', '^', esp))
            i += 2
        elif c in '+-*/^':
            toks.append(('op', c, esp))
            i += 1
        elif c == '=':
            raise ValueError(
                "No incluyas el signo '=' en la ecuación. "
                "Solo escribe el lado izquierdo de f(x) = 0."
            )
        elif c == '(':
            toks.append(('lp', '(', esp))
            i += 1
        elif c == ')':
            toks.append(('rp', ')', esp))
            i += 1
        else:
            raise ValueError(f"Símbolo no reconocido: '{c}'")
        esp = False
    return toks


def _convertir(toks):
    n = len(toks)
    pos = 0

    def sig():
        return toks[pos] if pos < n else None

    def paren():
        nonlocal pos
        pos += 1
        inner = secuencia()
        t = sig()
        if t is None or t[0] != 'rp':
            raise ValueError("Falta cerrar un paréntesis ')'.")
        pos += 1
        if inner == '':
            raise ValueError("Hay un paréntesis vacío ().")
        return '(' + inner + ')'

    def operando_potencia():
        nonlocal pos
        signo = ''
        t = sig()
        if t and t[0] == 'op' and t[1] in '+-':
            signo = t[1]
            pos += 1
        return '(' + signo + atomo() + ')'

    def arg_sin_paren():
        nonlocal pos
        partes, ultimo, primero = [], None, True
        t = sig()
        if t and t[0] == 'op' and t[1] in '+-':
            partes.append(t[1])
            pos += 1
        while True:
            t = sig()
            if t is None or t[0] in ('op', 'rp'):
                break
            kind, val, esp = t
            if not primero and kind == 'func' and esp:
                break
            if not primero:
                partes.append('**' if (ultimo == 'x' and kind == 'num' and not esp) else '*')
            partes.append(atomo())
            ultimo, primero = kind, False
            t = sig()
            if t and t[0] == 'op' and t[1] == '^':
                pos += 1
                partes.append('**' + operando_potencia())
                ultimo = 'pot'
        if primero:
            raise ValueError("Falta el valor dentro de una función.")
        return ''.join(partes)

    def atomo():
        nonlocal pos
        t = sig()
        if t is None:
            raise ValueError("La ecuación termina de forma inesperada.")
        kind, val, _ = t
        if kind in ('num', 'x', 'const'):
            pos += 1
            return val
        if kind == 'lp':
            return paren()
        if kind == 'func':
            pos += 1
            nxt = sig()
            arg = paren() if (nxt and nxt[0] == 'lp') else '(' + arg_sin_paren() + ')'
            if val == 'ln':
                return f'log{arg}'
            if val == 'log':
                return f'(log{arg}/log(10))'
            return f'{val}{arg}'
        raise ValueError("Hay un operador o paréntesis mal colocado.")

    def secuencia():
        nonlocal pos
        out, prev_val, ultimo = [], False, None
        while pos < n:
            kind, val, esp = toks[pos]
            if kind == 'rp':
                break
            if kind == 'op':
                out.append('**' if val == '^' else val)
                prev_val, ultimo = False, None
                pos += 1
                continue
            if prev_val:
                out.append('**' if (ultimo == 'x' and kind == 'num' and not esp) else '*')
            out.append(atomo())
            prev_val, ultimo = True, kind
        return ''.join(out)

    resultado = secuencia()
    if pos < n:
        raise ValueError("Sobra un paréntesis de cierre ')'.")
    if not resultado:
        raise ValueError("Escribe una ecuación.")
    return resultado


def normalizar_expresion(texto):
    """Convierte lo que escribe el usuario en una expresión f(x) = 0.
    Acepta ecuaciones con ambos lados, por ejemplo 'ln(x) + sen(x) = 1.2',
    que se transforma en f(x) = ln(x) + sen(x) - 1.2."""
    s = _preparar(texto)
    # Punto usado como multiplicación: x.e^(-x) -> x*e^(-x)
    s = re.sub(r'(?<=[a-z)])\s*\.\s*(?=[a-z(])', '*', s)
    if '=' in s:
        lados = s.split('=')
        if len(lados) != 2 or not lados[0].strip() or not lados[1].strip():
            raise ValueError(
                "La ecuación debe tener un solo signo '=' con algo a cada lado, "
                "por ejemplo: ln(x) + sen(x) = 1.2"
            )
        izq = _convertir(_tokenizar(lados[0]))
        der = _convertir(_tokenizar(lados[1]))
        return f"({izq})-({der})"
    return _convertir(_tokenizar(s))


_LOCAL_SYMPY = {
    'E': SymE, 'pi': SymPi,
    'log': SymLog,
    'sin': sin, 'cos': cos, 'tan': tan,
    'cot': cot, 'sec': sec, 'csc': csc,
    'asin': asin, 'acos': acos, 'atan': atan,
    'sinh': sinh, 'cosh': cosh, 'tanh': tanh,
    'exp': SymExp, 'sqrt': SymSqrt, 'Abs': SymAbs,
}


def _a_sympy(texto):
    x = Symbol('x')
    expr = normalizar_expresion(texto)
    local = dict(_LOCAL_SYMPY)
    local['x'] = x
    try:
        return parse_expr(expr, local_dict=local,
                          transformations=standard_transformations + (convert_xor,))
    except Exception:
        raise ValueError(
            "No pude entender la ecuación. Revisa que no falte algún signo (+, −, ×)."
        )


def obtener_funciones(expr_str):
    x = Symbol('x')
    f_sym = _a_sympy(expr_str)
    df_sym = diff(f_sym, x)
    f_func = lambdify(x, f_sym, modules=['math', 'sympy'])
    df_func = lambdify(x, df_sym, modules=['math', 'sympy'])
    return f_func, df_func, str(f_sym), str(df_sym)


def bonito(s):
    return str(s).replace('**', '^').replace('*', '·').replace('E', 'e')


def parse_float_flexible(val_str, default=0.0):
    if val_str is None:
        return default
    s = str(val_str).strip()
    if not s:
        return default
    try:
        v = float(s.replace(',', '.'))
        return v if math.isfinite(v) else default
    except (ValueError, TypeError):
        pass
    # Notación científica escrita a mano: 10^-6, 10⁻⁶, 1x10^-6, 2.5×10^(-3)
    s2 = s.translate(_SUP).replace('−', '-').replace(' ', '')
    m = re.fullmatch(r'(?:([+-]?(?:\d+\.?\d*|\.\d+))[x×*·])?10\^?\(?([+-]?\d+)\)?', s2)
    if m:
        mant = float(m.group(1)) if m.group(1) else 1.0
        return mant * 10.0 ** int(m.group(2))
    try:
        v = float(_a_sympy(s).evalf())
        return v if math.isfinite(v) else default
    except Exception:
        return default


def parse_int_flexible(val_str, default=20):
    try:
        val_int = int(parse_float_flexible(val_str, default))
        if val_int < 1:
            return default
        return min(val_int, 1000)
    except Exception:
        return default


def rango_por_defecto(a, b, metodo):
    if metodo == 'newton':
        return a - 3.0, a + 3.0
    lo, hi = min(a, b), max(a, b)
    if hi - lo < 1e-9:
        return lo - 3.0, hi + 3.0
    margen = max((hi - lo) * 0.5, 1.0)
    return lo - margen, hi + margen


def generar_puntos(f, lo, hi, n=200):
    pts = []
    for k in range(n + 1):
        xg = lo + k * (hi - lo) / n
        try:
            yg = float(f(xg))
            if math.isfinite(yg) and abs(yg) < 1e4:
                pts.append({'x': round(xg, 5), 'y': round(yg, 5)})
            else:
                pts.append({'x': round(xg, 5), 'y': None})
        except Exception:
            pts.append({'x': round(xg, 5), 'y': None})
    return pts


# ============================================================
# MÉTODOS NUMÉRICOS
# ============================================================

def metodo_biseccion(f, a, b, tol, max_iter):
    tabla, pasos = [], []
    fa, fb = float(f(a)), float(f(b))
    if fa * fb > 0:
        raise ValueError(
            f"No hay cambio de signo en el intervalo [{a}, {b}]. "
            f"f(a) = {fa:.8f}, f(b) = {fb:.8f}. Bisección requiere f(a)·f(b) < 0."
        )

    c_prev, raiz, c = None, None, a
    for it in range(1, max_iter + 1):
        c = (a + b) / 2.0
        fc = float(f(c))
        fa = float(f(a))
        fb = float(f(b))

        error_abs = abs(c - c_prev) if c_prev is not None else abs(b - a)
        if c_prev is not None and c != 0:
            error_rel = (error_abs / abs(c)) * 100.0
        else:
            error_rel = None
        er_display = f"{error_rel:.4f}%" if error_rel is not None else "—"

        tabla.append({
            'it': it, 'a': a, 'b': b, 'c': c,
            'fa': fa, 'fb': fb, 'fc': fc,
            'error_abs': error_abs, 'error_rel': error_rel
        })

        prod = fa * fc
        if prod < 0:
            explicacion_cambio = (
                f"<b>Evaluación de Signo:</b> f(a)·f(c) = ({fa:.8f})·({fc:.8f}) = "
                f"<b>{prod:.8f} &lt; 0</b>.<br>👉 El producto es <b>negativo</b>, la raíz "
                f"está en <b>[{a:.8f}, {c:.8f}]</b>. <b>b pasa a valer c = {c:.8f}</b>."
            )
            b_next, a_next = c, a
        else:
            explicacion_cambio = (
                f"<b>Evaluación de Signo:</b> f(a)·f(c) = ({fa:.8f})·({fc:.8f}) = "
                f"<b>{prod:.8f} &gt; 0</b>.<br>👉 El producto es <b>positivo</b>, la raíz "
                f"está en <b>[{c:.8f}, {b:.8f}]</b>. <b>a pasa a valer c = {c:.8f}</b>."
            )
            a_next, b_next = c, b

        if c_prev is not None:
            ea_formula = f"|{c:.8f} - {c_prev:.8f}|"
        else:
            ea_formula = f"|{b:.8f} - {a:.8f}| <i>(cota inicial: ancho del intervalo)</i>"

        explicacion_error = (
            f"<b>Cálculo de Error:</b> Ea = {ea_formula} = <b>{error_abs:.8f}</b> "
            f"(Error Relativo Er = <b>{er_display}</b>). "
        )
        if error_abs < tol or abs(fc) < 1e-12:
            explicacion_error += (
                f"<span class='text-success fw-bold'>¡Criterio de parada alcanzado! "
                f"(Ea &lt; Tol={tol}).</span>"
            )
        else:
            explicacion_error += (
                f"<span class='text-muted'>Aún no se alcanza la tolerancia ({tol}), "
                f"se continúa a la siguiente iteración.</span>"
            )

        pasos.append(f"""
        <div class='card mb-3 shadow-sm border-info'>
            <div class='card-header bg-light d-flex justify-content-between align-items-center py-2'>
                <span class='fw-bold text-dark fs-6'>📌 Iteración {it} (Método de Bisección)</span>
                <span class='badge bg-info text-dark fs-6'>Punto Medio c = {c:.8f}</span>
            </div>
            <div class='card-body p-3'>
                <p class='mb-2 small text-dark'>
                    <b>Fórmula del Punto Medio:</b> c = (a + b) / 2 = ({a:.8f} + {b:.8f}) / 2 = <b>{c:.8f}</b>
                </p>
                <div class='table-responsive mb-2'>
                    <table class='table table-sm table-bordered text-center align-middle mb-0'
                           style='font-size: 0.88rem; background-color: #ffffff;'>
                        <thead class='table-secondary'>
                            <tr>
                                <th>Extremo a</th><th>Extremo b</th><th>Aprox c</th>
                                <th>f(a)</th><th>f(b)</th><th>f(c)</th>
                                <th>Error Abs (Ea)</th><th>Error Rel (Er %)</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td>{a:.8f}</td><td>{b:.8f}</td>
                                <td class='fw-bold text-primary'>{c:.8f}</td>
                                <td>{fa:.8f}</td><td>{fb:.8f}</td>
                                <td class='fw-bold'>{fc:.8f}</td>
                                <td class='text-danger'>{error_abs:.8f}</td>
                                <td class='text-success'>{er_display}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                <div class='alert alert-light border p-2 mb-2 small'>{explicacion_cambio}</div>
                <div class='alert alert-secondary p-2 mb-0 small'>💡 {explicacion_error}</div>
            </div>
        </div>
        """)

        if abs(fc) < 1e-12 or error_abs < tol:
            raiz = c
            break

        a, b = a_next, b_next
        c_prev = c

    return tabla, pasos, raiz if raiz is not None else c


def metodo_regla_falsa(f, a, b, tol, max_iter):
    tabla, pasos = [], []
    fa, fb = float(f(a)), float(f(b))
    if fa * fb > 0:
        raise ValueError(
            f"No hay cambio de signo en el intervalo [{a}, {b}]. "
            f"f(a) = {fa:.8f}, f(b) = {fb:.8f}. Regla Falsa requiere f(a)·f(b) < 0."
        )

    c_prev, raiz, c = None, None, a
    for it in range(1, max_iter + 1):
        fa = float(f(a))
        fb = float(f(b))
        den = fb - fa
        if abs(den) < 1e-15:
            raise ValueError(
                f"Regla Falsa inestable: f(b) - f(a) ≈ 0 en iteración {it}. "
                f"Prueba Bisección o cambia el intervalo."
            )
        c = float(b - (fb * (b - a)) / den)
        fc = float(f(c))

        error_abs = abs(c - c_prev) if c_prev is not None else abs(b - a)
        if c_prev is not None and c != 0:
            error_rel = (error_abs / abs(c)) * 100.0
        else:
            error_rel = None
        er_display = f"{error_rel:.4f}%" if error_rel is not None else "—"

        tabla.append({
            'it': it, 'a': a, 'b': b, 'c': c,
            'fa': fa, 'fb': fb, 'fc': fc,
            'error_abs': error_abs, 'error_rel': error_rel
        })

        prod = fa * fc
        if prod < 0:
            explicacion_cambio = (
                f"<b>Evaluación de Signo:</b> f(a)·f(c) = ({fa:.8f})·({fc:.8f}) = "
                f"<b>{prod:.8f} &lt; 0</b>.<br>👉 La raíz está en <b>[{a:.8f}, {c:.8f}]</b>. "
                f"Se actualiza <b>b = c = {c:.8f}</b>."
            )
            b_next, a_next = c, a
        else:
            explicacion_cambio = (
                f"<b>Evaluación de Signo:</b> f(a)·f(c) = ({fa:.8f})·({fc:.8f}) = "
                f"<b>{prod:.8f} &gt; 0</b>.<br>👉 La raíz está en <b>[{c:.8f}, {b:.8f}]</b>. "
                f"Se actualiza <b>a = c = {c:.8f}</b>."
            )
            a_next, b_next = c, b

        if c_prev is not None:
            ea_formula = f"|{c:.8f} - {c_prev:.8f}|"
        else:
            ea_formula = f"|{b:.8f} - {a:.8f}| <i>(cota inicial: ancho del intervalo)</i>"

        explicacion_error = (
            f"<b>Cálculo de Error:</b> Ea = {ea_formula} = <b>{error_abs:.8f}</b> "
            f"(Error Relativo Er = <b>{er_display}</b>). "
        )
        if error_abs < tol or abs(fc) < 1e-12:
            explicacion_error += (
                f"<span class='text-success fw-bold'>¡Convergencia lograda! "
                f"(Ea &lt; Tol={tol}).</span>"
            )
        else:
            explicacion_error += (
                f"<span class='text-muted'>Criterio no alcanzado, se continúa "
                f"con el intervalo ajustado.</span>"
            )

        pasos.append(f"""
        <div class='card mb-3 shadow-sm border-info'>
            <div class='card-header bg-light d-flex justify-content-between align-items-center py-2'>
                <span class='fw-bold text-dark fs-6'>📌 Iteración {it} (Regla Falsa / Falsa Posición)</span>
                <span class='badge bg-info text-dark fs-6'>Intersección c = {c:.8f}</span>
            </div>
            <div class='card-body p-3'>
                <p class='mb-2 small text-dark'>
                    <b>Fórmula:</b> c = b - [f(b)·(b - a) / (f(b) - f(a))] = <b>{c:.8f}</b>
                </p>
                <div class='table-responsive mb-2'>
                    <table class='table table-sm table-bordered text-center align-middle mb-0'
                           style='font-size: 0.88rem; background-color: #ffffff;'>
                        <thead class='table-secondary'>
                            <tr>
                                <th>Extremo a</th><th>Extremo b</th><th>Intersección c</th>
                                <th>f(a)</th><th>f(b)</th><th>f(c)</th>
                                <th>Error Abs (Ea)</th><th>Error Rel (Er %)</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td>{a:.8f}</td><td>{b:.8f}</td>
                                <td class='fw-bold text-primary'>{c:.8f}</td>
                                <td>{fa:.8f}</td><td>{fb:.8f}</td>
                                <td class='fw-bold'>{fc:.8f}</td>
                                <td class='text-danger'>{error_abs:.8f}</td>
                                <td class='text-success'>{er_display}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                <div class='alert alert-light border p-2 mb-2 small'>{explicacion_cambio}</div>
                <div class='alert alert-secondary p-2 mb-0 small'>💡 {explicacion_error}</div>
            </div>
        </div>
        """)

        if abs(fc) < 1e-12 or error_abs < tol:
            raiz = c
            break

        a, b = a_next, b_next
        c_prev = c

    return tabla, pasos, raiz if raiz is not None else c


def metodo_newton_raphson(f, df, x0, tol, max_iter):
    tabla, pasos = [], []
    x_curr = float(x0)

    try:
        f_x0 = float(f(x_curr))
    except Exception as e:
        raise ValueError(
            f"El punto inicial x0 = {x_curr} está fuera del dominio de f: {e}"
        )
    if not math.isfinite(f_x0):
        raise ValueError(
            f"f(x0) = {f_x0} no es un valor finito. Prueba otro punto inicial."
        )

    raiz, x_next, fn = None, x_curr, f_x0

    for it in range(1, max_iter + 1):
        fx = float(f(x_curr))
        dfx = float(df(x_curr))
        if abs(dfx) < 1e-15:
            raise ValueError(
                f"La derivada es casi cero (f'({x_curr:.4f}) = {dfx:.4e}). "
                f"Newton-Raphson no puede continuar."
            )

        x_next = float(x_curr - (fx / dfx))

        if not math.isfinite(x_next):
            raise ValueError(
                f"Newton-Raphson divergió en la iteración {it}: x = {x_next}. "
                f"Prueba otro punto inicial o cambia de método."
            )

        fn = float(f(x_next))

        if not math.isfinite(fn):
            raise ValueError(
                f"f(x) no es finita en x = {x_next:.8f} (f = {fn}). "
                f"El método salió del dominio. Prueba otro método."
            )

        error_abs = abs(x_next - x_curr)
        error_rel = (error_abs / abs(x_next)) * 100.0 if x_next != 0 else None
        er_display = f"{error_rel:.4f}%" if error_rel is not None else "—"

        tabla.append({
            'it': it,
            'x_k': x_curr, 'fx_k': fx, 'dfx_k': dfx,
            'x_next': x_next, 'fx_next': fn,
            'error_abs': error_abs, 'error_rel': error_rel,
        })

        explicacion_formula = (
            f"<b>Avance Tangencial:</b> x<sub>{it}</sub> = x<sub>{it-1}</sub> - "
            f"[f(x<sub>{it-1}</sub>) / f'(x<sub>{it-1}</sub>)] = "
            f"{x_curr:.8f} - [({fx:.8f}) / ({dfx:.8f})] = <b>{x_next:.8f}</b>.<br>"
            f"👉 La recta tangente en x = {x_curr:.8f} corta el eje X en "
            f"<b>x = {x_next:.8f}</b> con f(x<sub>{it}</sub>) = {fn:.8f}."
        )

        explicacion_error = (
            f"<b>Cálculo de Error:</b> Ea = |{x_next:.8f} - {x_curr:.8f}| = "
            f"<b>{error_abs:.8f}</b> (Error Relativo Er = <b>{er_display}</b>). "
        )
        if error_abs < tol or abs(fn) < 1e-12:
            explicacion_error += (
                f"<span class='text-success fw-bold'>¡Convergencia alcanzada! "
                f"(Ea &lt; Tol={tol}).</span>"
            )
        else:
            explicacion_error += (
                f"<span class='text-muted'>Aún no converge, x<sub>{it}</sub> pasa "
                f"a ser la nueva aproximación.</span>"
            )

        pasos.append(f"""
        <div class='card mb-3 shadow-sm border-info'>
            <div class='card-header bg-light d-flex justify-content-between align-items-center py-2'>
                <span class='fw-bold text-dark fs-6'>📌 Iteración {it} (Método de Newton-Raphson)</span>
                <span class='badge bg-primary fs-6'>Siguiente x<sub>{it}</sub> = {x_next:.8f}</span>
            </div>
            <div class='card-body p-3'>
                <div class='table-responsive mb-2'>
                    <table class='table table-sm table-bordered text-center align-middle mb-0'
                           style='font-size: 0.88rem; background-color: #ffffff;'>
                        <thead class='table-secondary'>
                            <tr>
                                <th>x<sub>k</sub> (Actual)</th>
                                <th>f(x<sub>k</sub>)</th>
                                <th>f'(x<sub>k</sub>) [Derivada]</th>
                                <th>x<sub>{it}</sub> [Nueva Aprox]</th>
                                <th>f(x<sub>{it}</sub>)</th>
                                <th>Error Abs (Ea)</th>
                                <th>Error Rel (Er %)</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td>{x_curr:.8f}</td>
                                <td>{fx:.8f}</td>
                                <td>{dfx:.8f}</td>
                                <td class='fw-bold text-primary'>{x_next:.8f}</td>
                                <td>{fn:.8f}</td>
                                <td class='text-danger'>{error_abs:.8f}</td>
                                <td class='text-success'>{er_display}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                <div class='alert alert-light border p-2 mb-2 small'>{explicacion_formula}</div>
                <div class='alert alert-secondary p-2 mb-0 small'>💡 {explicacion_error}</div>
            </div>
        </div>
        """)

        if abs(fn) < 1e-12 or error_abs < tol:
            raiz = x_next
            break

        x_curr = x_next

    return tabla, pasos, raiz if raiz is not None else x_next


def metodo_secante(f, x0, x1, tol, max_iter):
    tabla, pasos = [], []
    x0_curr, x1_curr = float(x0), float(x1)
    raiz = None
    x2 = x1_curr

    for it in range(1, max_iter + 1):
        fx0 = float(f(x0_curr))
        fx1 = float(f(x1_curr))

        diff_y = fx1 - fx0
        if abs(diff_y) < 1e-15:
            raise ValueError(
                f"División por cero en la secante: f(x1) - f(x0) ≈ 0 "
                f"en iteración {it}."
            )

        x2 = float(x1_curr - (fx1 * (x1_curr - x0_curr)) / diff_y)

        if not math.isfinite(x2):
            raise ValueError(
                f"Secante divergió en la iteración {it}: x = {x2}. "
                f"Prueba otros puntos iniciales."
            )

        fx2 = float(f(x2))

        if not math.isfinite(fx2):
            raise ValueError(
                f"f(x) no es finita en x = {x2:.8f}. "
                f"El método salió del dominio. Prueba otro método."
            )

        error_abs = abs(x2 - x1_curr)
        error_rel = (error_abs / abs(x2)) * 100.0 if x2 != 0 else None
        er_display = f"{error_rel:.4f}%" if error_rel is not None else "—"

        tabla.append({
            'it': it,
            'x_k': x0_curr, 'x_k1': x1_curr,
            'fx_k': fx0, 'fx_k1': fx1,
            'x_next': x2, 'fx_next': fx2,
            'error_abs': error_abs, 'error_rel': error_rel,
        })

        explicacion_formula = (
            f"<b>Secante Trazada:</b> x<sub>{it+1}</sub> = x<sub>{it}</sub> - "
            f"[f(x<sub>{it}</sub>)·(x<sub>{it}</sub> - x<sub>{it-1}</sub>) / "
            f"(f(x<sub>{it}</sub>) - f(x<sub>{it-1}</sub>))]<br>"
            f"👉 Sustituyendo: {x1_curr:.8f} - [({fx1:.8f})·({x1_curr:.8f} - "
            f"{x0_curr:.8f}) / ({fx1:.8f} - ({fx0:.8f}))] = <b>{x2:.8f}</b>.<br>"
            f"📌 La secante corta el eje X en <b>x = {x2:.8f}</b> con f(x) = {fx2:.8f}."
        )

        explicacion_error = (
            f"<b>Cálculo de Error:</b> Ea = |{x2:.8f} - {x1_curr:.8f}| = "
            f"<b>{error_abs:.8f}</b> (Error Relativo Er = <b>{er_display}</b>). "
        )
        if error_abs < tol or abs(fx2) < 1e-12:
            explicacion_error += (
                f"<span class='text-success fw-bold'>¡Criterio de parada satisfecho! "
                f"(Ea &lt; Tol={tol}).</span>"
            )
        else:
            explicacion_error += (
                f"<span class='text-muted'>Se actualizan los puntos: "
                f"x0 ⬅ {x1_curr:.8f}, x1 ⬅ {x2:.8f}.</span>"
            )

        pasos.append(f"""
        <div class='card mb-3 shadow-sm border-info'>
            <div class='card-header bg-light d-flex justify-content-between align-items-center py-2'>
                <span class='fw-bold text-dark fs-6'>📌 Iteración {it} (Método de la Secante)</span>
                <span class='badge bg-primary fs-6'>Nueva Aprox x<sub>{it+1}</sub> = {x2:.8f}</span>
            </div>
            <div class='card-body p-3'>
                <div class='table-responsive mb-2'>
                    <table class='table table-sm table-bordered text-center align-middle mb-0'
                           style='font-size: 0.88rem; background-color: #ffffff;'>
                        <thead class='table-secondary'>
                            <tr>
                                <th>x<sub>{it-1}</sub></th>
                                <th>x<sub>{it}</sub></th>
                                <th>f(x<sub>{it-1}</sub>)</th>
                                <th>f(x<sub>{it}</sub>)</th>
                                <th>x<sub>{it+1}</sub> [Aprox Secante]</th>
                                <th>f(x<sub>{it+1}</sub>)</th>
                                <th>Error Abs (Ea)</th>
                                <th>Error Rel (Er %)</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td>{x0_curr:.8f}</td>
                                <td>{x1_curr:.8f}</td>
                                <td>{fx0:.8f}</td>
                                <td>{fx1:.8f}</td>
                                <td class='fw-bold text-primary'>{x2:.8f}</td>
                                <td>{fx2:.8f}</td>
                                <td class='text-danger'>{error_abs:.8f}</td>
                                <td class='text-success'>{er_display}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                <div class='alert alert-light border p-2 mb-2 small'>{explicacion_formula}</div>
                <div class='alert alert-secondary p-2 mb-0 small'>💡 {explicacion_error}</div>
            </div>
        </div>
        """)

        if abs(fx2) < 1e-12 or error_abs < tol:
            raiz = x2
            break

        x0_curr, x1_curr = x1_curr, x2

    return tabla, pasos, raiz if raiz is not None else x2


# ============================================================
# DETECTOR DE TODAS LAS RAÍCES CON SECANTE EN EL INTERVALO
# ============================================================

def _secante_puntual(f, x0, x1, tol, max_iter):
    try:
        x0_c, x1_c = float(x0), float(x1)
        fx0, fx1 = float(f(x0_c)), float(f(x1_c))
        if not (math.isfinite(fx0) and math.isfinite(fx1)):
            return None
        if abs(fx0) < 1e-12:
            return x0_c
        if abs(fx1) < 1e-12:
            return x1_c
        iters = max(max_iter, 60)
        umbral_f = min(max(tol * 10, 1e-4), 1e-2)
        for _ in range(iters):
            diff_y = fx1 - fx0
            if abs(diff_y) < 1e-15:
                return None
            x2 = x1_c - (fx1 * (x1_c - x0_c)) / diff_y
            if not math.isfinite(x2):
                return None
            fx2 = float(f(x2))
            if not math.isfinite(fx2):
                return None
            if abs(fx2) < 1e-12 or (abs(x2 - x1_c) < tol and abs(fx2) < umbral_f):
                return x2
            x0_c, x1_c = x1_c, x2
            fx0, fx1 = fx1, fx2
    except Exception:
        return None
    return None


def detectar_raices_secante_intervalo(f, a, b, tol, max_iter, raiz_principal=None):
    lo, hi = min(float(a), float(b)), max(float(a), float(b))
    if hi - lo < 1e-12:
        return []

    umbral_f = min(max(tol * 10, 1e-4), 1e-2)
    candidatos = []

    if raiz_principal is not None and math.isfinite(raiz_principal):
        if lo - 1e-6 <= raiz_principal <= hi + 1e-6:
            try:
                if abs(float(f(raiz_principal))) < umbral_f:
                    candidatos.append(float(raiz_principal))
            except Exception:
                pass

    n_sub = 80
    paso = (hi - lo) / n_sub
    for i in range(n_sub):
        s0 = lo + i * paso
        s1 = lo + (i + 1) * paso
        r = _secante_puntual(f, s0, s1, tol, max_iter)
        if r is not None and (lo - 1e-6 <= r <= hi + 1e-6):
            if r < lo:
                r = lo
            elif r > hi:
                r = hi
            candidatos.append(r)

    umbral_dup = max(tol * 5, 1e-4)
    candidatos.sort()
    unicas = []
    for r in candidatos:
        if not unicas:
            unicas.append(r)
        else:
            if abs(r - unicas[-1]) < umbral_dup:
                try:
                    if abs(float(f(r))) < abs(float(f(unicas[-1]))):
                        unicas[-1] = r
                except Exception:
                    pass
            else:
                unicas.append(r)

    resultado = []
    for r in unicas:
        val = round(r, 6)
        if abs(val) < 1e-12:
            val = 0.0
        resultado.append(val)
    return resultado


# ============================================================
# RUTAS FLASK
# ============================================================

# ============================================================
# SUGERENCIA DE INTERVALOS Y JUSTIFICACIÓN PARA EL EXAMEN
# (solo usan evaluaciones de f; no cambian los métodos numéricos)
# ============================================================

def _evaluar(f, x):
    """f(x) como float finito, o None si no está definida en x."""
    try:
        y = complex(f(x))
        if abs(y.imag) > 1e-12:
            return None
        y = y.real
        return y if math.isfinite(y) else None
    except Exception:
        return None


def _fmt(v):
    """Número legible: enteros sin decimales y el resto con hasta 8 decimales."""
    if v is None:
        return "no definido"
    if abs(v - round(v)) < 1e-9:
        n = int(round(v))
        return "0" if n == 0 else str(n)
    texto = f"{v:.8f}".rstrip('0').rstrip('.')
    return "0" if texto in ("-0", "0") else texto


def _continua_en(f, a, b, n=400):
    """True si f está definida y sin saltos bruscos en [a, b] (revisión numérica)."""
    ys = []
    for k in range(n + 1):
        y = _evaluar(f, a + (b - a) * k / n)
        if y is None:
            return False
        ys.append(y)
    escala = max(1.0, max(abs(y) for y in ys))
    saltos = [abs(ys[k + 1] - ys[k]) for k in range(n)]
    return max(saltos) <= 0.25 * escala + 1e-9


def _es_raiz_real(f, a, b):
    """Afina un cambio de signo por bisección y descarta polos (asíntotas)."""
    fa = _evaluar(f, a)
    for _ in range(60):
        m = (a + b) / 2
        fm = _evaluar(f, m)
        if fm is None:
            return None
        if fm == 0:
            return m
        if (fa < 0) == (fm < 0):
            a, fa = m, fm
        else:
            b = m
    m = (a + b) / 2
    fm = _evaluar(f, m)
    return m if fm is not None and abs(fm) < 1e-6 else None


def _raiz_en_borde(f, x_def, x_undef):
    """Si f se anula justo donde termina su dominio (como √u cuando u = 0), devuelve ese punto."""
    for _ in range(60):
        m = (x_def + x_undef) / 2
        if _evaluar(f, m) is None:
            x_undef = m
        else:
            x_def = m
    for candidato in (round(x_def, 6), round(x_def), x_def):
        y = _evaluar(f, candidato)
        if y is not None and abs(y) < 1e-9:
            return float(candidato)
    return None


def _raices_aproximadas(f, xmin, xmax, n=4000):
    """Lista de raíces aproximadas de f en [xmin, xmax] (cambios de signo y ceros exactos)."""
    raices = []
    paso = (xmax - xmin) / n
    x_ant, y_ant = None, None
    x_prev = None
    for k in range(n + 1):
        x = xmin + k * paso
        y = _evaluar(f, x)
        if y is None:
            if y_ant is not None:                      # sale del dominio
                rb = _raiz_en_borde(f, x_ant, x)
                if rb is not None:
                    raices.append(rb)
            x_ant, y_ant, x_prev = None, None, x
            continue
        if y_ant is None and x_prev is not None:       # entra al dominio
            rb = _raiz_en_borde(f, x, x_prev)
            if rb is not None:
                raices.append(rb)
        if y == 0:
            raices.append(x)
        elif y_ant is not None and y_ant != 0 and (y_ant < 0) != (y < 0):
            r = _es_raiz_real(f, x_ant, x)
            if r is not None:
                raices.append(r)
        x_ant, y_ant, x_prev = x, y, x
    unicas = []
    for r in sorted(raices):
        if not unicas or abs(r - unicas[-1]) > 1e-6:
            unicas.append(r)
    return unicas


def intervalo_bonito(f, r, otras=()):
    """Busca un intervalo [a, b] con extremos 'redondos' que contenga la raíz r,
    con f(a)·f(b) < 0, f continua y sin otras raíces dentro."""
    for paso in (1, 0.5, 0.25, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.001):
        a = math.floor(r / paso) * paso
        candidatos = [(a, a + paso)]
        if abs(r - a) < 1e-9:                       # la raíz cae justo en un número redondo
            candidatos = [(a - paso, a + paso), (a - paso, a), (a, a + paso)]
        for a, b in candidatos:
            a, b = round(a, 6), round(b, 6)
            fa, fb = _evaluar(f, a), _evaluar(f, b)
            if fa is None or fb is None:
                continue
            if any(a <= o <= b for o in otras if abs(o - r) > 1e-6):
                continue
            if fa * fb < 0 and _continua_en(f, a, b):
                return a, b
    # Raíz exacta en un número redondo sin cambio de signo (borde del dominio o raíz doble)
    if abs(r - round(r, 6)) < 1e-9 and _evaluar(f, round(r, 6)) is not None and abs(_evaluar(f, round(r, 6))) < 1e-12:
        r6 = round(r, 6)
        for paso in (1, 0.5, 0.1):
            for a, b in ((round(r6 - paso, 6), r6), (r6, round(r6 + paso, 6))):
                if _evaluar(f, a) is not None and _evaluar(f, b) is not None and _continua_en(f, a, b) \
                        and not any(a < o < b for o in otras if abs(o - r) > 1e-6):
                    return a, b
    return None


def _segunda_derivada(f, x):
    h = 1e-4 * max(1.0, abs(x))
    y0, y1, y2 = _evaluar(f, x - h), _evaluar(f, x), _evaluar(f, x + h)
    if None in (y0, y1, y2):
        return None
    return (y2 - 2 * y1 + y0) / (h * h)


def punto_newton(f, a, b):
    """Elige x0 entre a y b que cumpla la condición de Fourier: f(x0)·f''(x0) > 0."""
    for x0 in (a, b, (a + b) / 2):
        fx, f2 = _evaluar(f, x0), _segunda_derivada(f, x0)
        if fx is not None and f2 is not None and fx * f2 > 0:
            return x0, True
    return b, False


def sugerir_intervalos(f, xmin=-10.0, xmax=10.0, maximo=6):
    """Intervalos sugeridos (uno por raíz) para iniciar los métodos."""
    raices = _raices_aproximadas(f, xmin, xmax)
    sugerencias = []
    for r in raices:
        intervalo = intervalo_bonito(f, r, raices)
        if not intervalo:
            continue
        a, b = intervalo
        x0, fourier = punto_newton(f, a, b)
        sugerencias.append({
            'raiz': round(r, 6), 'a': _fmt(a), 'b': _fmt(b), 'x0_txt': _fmt(x0), 'tipo': _tipo_raiz(r),
            'fa': _fmt(_evaluar(f, a)), 'fb': _fmt(_evaluar(f, b)),
            'x0': x0, 'fourier': fourier,
        })
        if len(sugerencias) >= maximo:
            break
    return sugerencias


def _monotonia(df, a, b, n=400):
    """'creciente', 'decreciente' o None según el signo de f' en [a, b]."""
    signos = set()
    for k in range(n + 1):
        d = _evaluar(df, a + (b - a) * k / n)
        if d is None:
            return None
        if abs(d) > 1e-12:
            signos.add(d > 0)
    if signos == {True}:
        return 'creciente'
    if signos == {False}:
        return 'decreciente'
    return None


def _es_polinomio(ecuacion):
    try:
        return bool(_a_sympy(ecuacion).is_polynomial(Symbol('x')))
    except Exception:
        return False


def _es_cero(f, x):
    y = _evaluar(f, x)
    return y is not None and abs(y) < 1e-12


_SUPERINDICE = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')


def _cientifica(v):
    """1.27e-05 -> '1.27 × 10⁻⁵'; números normales quedan igual."""
    if v == 0:
        return "0"
    exp = int(math.floor(math.log10(abs(v))))
    if -3 <= exp <= 5:
        return _fmt(v)
    mant = v / 10 ** exp
    if abs(mant - round(mant)) < 1e-9 and round(mant) == 1:
        return f"10{str(exp).translate(_SUPERINDICE)}"
    return f"{mant:.2f} × 10{str(exp).translate(_SUPERINDICE)}"


def notacion_cuaderno(texto):
    """'x^3 - 4·x - 9' -> 'x³ − 4x − 9'; log -> ln, sin -> sen, sqrt -> √, exp(u) -> e^(u)."""
    t = str(texto)
    t = re.sub(r'\^\(?(-?\d+)\)?(?![\d.])', lambda m: m.group(1).translate(_SUPERINDICE), t)
    t = re.sub(r'(\d)·(?=[a-zA-Z(√])', r'\1', t)
    for viejo, nuevo in (('asin(', 'arcsen('), ('acos(', 'arccos('), ('atan(', 'arctan('),
                         ('sinh(', 'senh('), ('sin(', 'sen('), ('log(', 'ln('),
                         ('sqrt(', '√('), ('exp(', 'e^('), ('pi', 'π')):
        t = t.replace(viejo, nuevo)
    t = re.sub(r'(?<=\S) - (?=\S)', ' − ', t)
    return t


# ------------------------------------------------------------
# Dominio de la función y clasificación de raíces
# ------------------------------------------------------------
_NS_ARG = {'E': math.e, 'pi': math.pi, 'log': math.log, 'sin': math.sin, 'cos': math.cos,
           'tan': math.tan, 'cot': lambda t: 1 / math.tan(t), 'sec': lambda t: 1 / math.cos(t),
           'csc': lambda t: 1 / math.sin(t), 'asin': math.asin, 'acos': math.acos, 'atan': math.atan,
           'sinh': math.sinh, 'cosh': math.cosh, 'tanh': math.tanh, 'exp': math.exp,
           'sqrt': math.sqrt, 'Abs': abs}


def _grupo(texto, i):
    """Devuelve (contenido, fin) del paréntesis que abre en texto[i] == '('."""
    nivel = 0
    for j in range(i, len(texto)):
        if texto[j] == '(':
            nivel += 1
        elif texto[j] == ')':
            nivel -= 1
            if nivel == 0:
                return texto[i + 1:j], j
    return texto[i + 1:], len(texto) - 1


def _funcion_de(arg):
    def g(x):
        return eval(arg, {'__builtins__': {}}, dict(_NS_ARG, x=x))
    return g


def _texto_arg(arg):
    return notacion_cuaderno(bonito(arg))


def _condicion(arg, tipo):
    """Traduce 'arg > 0', 'arg ≥ 0' o 'arg ≠ 0' a una condición sobre x cuando es posible."""
    g = _funcion_de(arg)
    simbolo = {'>': '>', '>=': '≥', '!=': '≠'}[tipo]
    try:
        y0, y1, y2 = g(0.0), g(1.0), g(2.0)
        m = y1 - y0
        if abs((y2 - y1) - m) < 1e-9 and abs(m) > 1e-12:          # argumento lineal m·x + y0
            r = -y0 / m
            if tipo == '!=':
                return f"x ≠ {_fmt(r)}"
            if m > 0:
                return f"x {simbolo} {_fmt(r)}"
            return f"x {'<' if tipo == '>' else '≤'} {_fmt(r)}"
    except Exception:
        pass
    if tipo == '!=':
        ceros = _raices_aproximadas(lambda x: _evaluar(g, x) if _evaluar(g, x) is not None else float('nan'), -10, 10, n=2000)
        if ceros and len(ceros) <= 4:
            return f"{_texto_arg(arg)} ≠ 0, es decir, " + ", ".join(f"x ≠ {_fmt(round(c, 6))}" for c in ceros)
    return f"{_texto_arg(arg)} {simbolo} 0"


def analizar_dominio(expr):
    """Condiciones de dominio que impone cada parte de f (ln, √, divisiones, tan…)."""
    condiciones = []
    vistos = set()

    def agregar(texto):
        if texto not in vistos:
            vistos.add(texto)
            condiciones.append(texto)

    i = 0
    while i < len(expr):
        for nombre, tipo, descripcion in (('log(', '>', 'ln({})'), ('sqrt(', '>=', '√({})')):
            if expr.startswith(nombre, i) and (i == 0 or not expr[i - 1].isalpha()):
                arg, _ = _grupo(expr, i + len(nombre) - 1)
                if 'x' in arg:
                    agregar(f"{descripcion.format(_texto_arg(arg))} requiere {_condicion(arg, tipo)}")
        for nombre, base in (('tan(', 'cos'), ('sec(', 'cos'), ('cot(', 'sen'), ('csc(', 'sen')):
            if expr.startswith(nombre, i) and (i == 0 or not expr[i - 1].isalpha()):
                arg, _ = _grupo(expr, i + len(nombre) - 1)
                if 'x' in arg:
                    nom = {'tan(': 'tan', 'sec(': 'sec', 'cot(': 'cot', 'csc(': 'csc'}[nombre]
                    agregar(f"{nom}({_texto_arg(arg)}) requiere {base}({_texto_arg(arg)}) ≠ 0")
        if expr[i] == '/' and not expr.startswith('/log(10)', i):
            j = i + 1
            if j < len(expr) and expr[j] == '(':
                den, _ = _grupo(expr, j)
            else:
                m = re.match(r'[A-Za-z_][A-Za-z0-9_]*(\([^()]*\))?|[\d.]+', expr[j:])
                den = m.group(0) if m else ''
            if 'x' in den:
                agregar(f"la división entre {_texto_arg(den)} requiere {_condicion(den, '!=')}")
        i += 1
    return condiciones


def _tipo_raiz(r):
    if abs(r) < 1e-9:
        return 'trivial (x = 0)'
    return 'positiva' if r > 0 else 'negativa'


def _ordinal(k):
    return ['primera', 'segunda', 'tercera', 'cuarta', 'quinta', 'sexta', 'séptima', 'octava'][k] if k < 8 else f"{k + 1}.ª"


def describir_raices(f, raiz, xmin=-10.0, xmax=10.0):
    """Cuántas raíces reales hay en [xmin, xmax], de qué signo y cuál se está aproximando."""
    raices = _raices_aproximadas(f, xmin, xmax)
    if raiz is not None and not any(abs(r - raiz) < 1e-4 for r in raices):
        raices = sorted(raices + [raiz])
    if not raices:
        return None
    rango = f"[{_fmt(xmin)}, {_fmt(xmax)}]"
    lista = [("x = 0 (trivial)" if abs(r) < 1e-9 else f"x ≈ {r:.6f} ({_tipo_raiz(r)})") for r in raices[:6]]
    if len(raices) == 1:
        texto = f"En {rango} la ecuación tiene una sola raíz real: {lista[0]}."
    else:
        texto = (f"En {rango} la ecuación tiene {len(raices)} raíces reales: "
                 + ", ".join(lista[:-1]) + f" y {lista[-1]}" + (" (entre otras)" if len(raices) > 6 else "") + ".")
    if any(abs(r) < 1e-9 for r in raices):
        texto += " x = 0 es una raíz trivial, porque f(0) = 0."
    if raiz is None:
        return texto
    positivas = [r for r in raices if r > 1e-9]
    negativas = [r for r in raices if r < -1e-9]
    if abs(raiz) < 1e-5 and any(abs(r) < 1e-9 for r in raices):
        raiz = 0.0
    if abs(raiz) < 1e-9:
        texto += f" El método está aproximando la raíz trivial x = 0."
        if positivas:
            otro = intervalo_bonito(f, positivas[0], raices)
            texto += (f" Para obtener una raíz no trivial (positiva) usa un intervalo que no contenga a 0"
                      + (f", por ejemplo [{_fmt(otro[0])}, {_fmt(otro[1])}] (x ≈ {positivas[0]:.6f})." if otro else "."))
        return texto
    grupo, nombre = (positivas, 'positiva') if raiz > 0 else (negativas, 'negativa')
    if not grupo:
        return texto + f" El método está aproximando x ≈ {raiz:.8f}."
    k = min(range(len(grupo)), key=lambda t: abs(grupo[t] - raiz))
    if len(grupo) == 1:
        cual = f"la única raíz {nombre}"
    elif raiz > 0:
        cual = ("la menor raíz positiva" if k == 0 else
                "la mayor raíz positiva del rango revisado" if k == len(grupo) - 1 else
                f"la {_ordinal(k)} raíz positiva")
    else:
        cual = ("la raíz negativa más cercana a 0" if k == len(grupo) - 1 else
                f"la {_ordinal(len(grupo) - 1 - k)} raíz negativa contando desde 0")
    texto += f" El método está aproximando x ≈ {raiz:.8f}, que es {cual}."
    if raiz < 0 and positivas:
        otro = intervalo_bonito(f, positivas[0], raices)
        if otro:
            texto += (f" Si el ejercicio pide una raíz positiva, usa [{_fmt(otro[0])}, {_fmt(otro[1])}] "
                      f"(x ≈ {positivas[0]:.6f}).")
    return texto


def justificacion_examen(f, df, f_txt, df_txt, es_polinomio, metodo, a, b, raiz, iteraciones, tol, expr=None):
    """Justificación lista para el examen, en secciones {'titulo', 'texto'}:
    1) localización de la raíz (continuidad + Bolzano + unicidad),
    2) por qué el intervalo / los valores iniciales son apropiados,
    3) resultado."""
    f_txt, df_txt = notacion_cuaderno(f_txt), notacion_cuaderno(df_txt)
    nombres = {'biseccion': 'Bisección', 'regla_falsa': 'Regla Falsa',
               'newton': 'Newton-Raphson', 'secante': 'Secante'}
    nombre = nombres.get(metodo, metodo)
    secciones = []
    cerrado = metodo in ('biseccion', 'regla_falsa')

    # ---------- 0) Dominio ----------
    dominio = []
    if expr:
        try:
            dominio = analizar_dominio(expr)
        except Exception:
            dominio = []
    if dominio:
        if cerrado or metodo == 'secante':
            lo_, hi_ = min(a, b), max(a, b)
            dentro = _continua_en(f, lo_, hi_)
            donde = f"El intervalo [{_fmt(lo_)}, {_fmt(hi_)}]" if cerrado else f"Los valores x₀ = {_fmt(a)} y x₁ = {_fmt(b)} y el tramo entre ellos"
        else:
            dentro = _evaluar(f, a) is not None
            donde = f"El valor inicial x₀ = {_fmt(a)}"
        verbo = "cumple" if cerrado or metodo == 'newton' else "cumplen"
        secciones.append({'titulo': 'Dominio de la función', 'texto': (
            "Para que f esté definida: " + "; ".join(dominio) + ". "
            + (f"{donde} {verbo} estas condiciones, así que f está definida y se puede evaluar sin problemas."
               if dentro else
               f"Atención: {donde.lower()} no {verbo} todas estas condiciones; elige valores dentro del dominio."))})

    # ---------- 1) Intervalo que sustenta la búsqueda ----------
    if cerrado:
        ia, ib = min(a, b), max(a, b)
    else:
        fa_, fb_ = _evaluar(f, a), _evaluar(f, b)
        if (metodo == 'secante' and fa_ is not None and fb_ is not None and fa_ * fb_ < 0
                and _continua_en(f, min(a, b), max(a, b))):
            ia, ib = min(a, b), max(a, b)
        else:
            intervalo = intervalo_bonito(f, raiz) if raiz is not None else None
            ia, ib = intervalo if intervalo else (None, None)

    raiz_exacta = None
    mono = None
    if ia is not None and (_es_cero(f, ia) or _es_cero(f, ib)):
        raiz_exacta = ia if _es_cero(f, ia) else ib
        secciones.append({'titulo': 'Localización de la raíz', 'texto': (
            f"f(x) = {f_txt} está definida y es continua en [{_fmt(ia)}, {_fmt(ib)}], y f({_fmt(raiz_exacta)}) = 0, "
            f"así que x = {_fmt(raiz_exacta)} es una raíz exacta. En este caso la función no cambia de signo "
            f"(la raíz está en el borde del dominio o la curva solo toca el eje x), por eso el Teorema de Bolzano "
            f"no se aplica: la raíz se confirma evaluando directamente f({_fmt(raiz_exacta)}) = 0.")})
    elif ia is not None:
        fa, fb = _evaluar(f, ia), _evaluar(f, ib)
        A, B = _fmt(ia), _fmt(ib)
        tipo = ("es un polinomio, por lo tanto es continua"
                if es_polinomio else
                "está formada por funciones continuas en su dominio y está definida en todo el intervalo, por lo tanto es continua")
        texto = (f"f(x) = {f_txt} {tipo} en [{A}, {B}]. "
                 f"Además f({A}) = {_fmt(fa)} {'<' if fa < 0 else '>'} 0 y f({B}) = {_fmt(fb)} {'<' if fb < 0 else '>'} 0, "
                 f"así que f({A})·f({B}) < 0. Por el Teorema de Bolzano existe al menos una raíz en ({A}, {B}).")
        mono = _monotonia(df, ia, ib)
        if mono:
            signo = '>' if mono == 'creciente' else '<'
            texto += (f" Como f′(x) = {df_txt} {signo} 0 en [{A}, {B}], la función es {mono} "
                      f"en ese intervalo y la raíz es única.")
        else:
            otras = _raices_aproximadas(f, ia, ib, n=2000)
            if len(otras) > 1:
                texto += (f" Como f′(x) = {df_txt} cambia de signo en [{A}, {B}], la función no es monótona ahí: "
                          f"en este intervalo hay {len(otras)} raíces.")
            else:
                texto += (f" Aunque f′(x) = {df_txt} cambia de signo en [{A}, {B}], la gráfica muestra "
                          f"que la curva corta el eje x una sola vez en ese intervalo.")
        secciones.append({'titulo': 'Localización de la raíz', 'texto': texto})

    # ---------- 2) ¿Por qué los valores elegidos son apropiados? ----------
    razones = []
    if cerrado and ia is not None:
        A, B = _fmt(ia), _fmt(ib)
        ancho = ib - ia
        varias = False
        mejor = None
        if dominio:
            razones.append(f"Está dentro del dominio de f ({'; '.join(d.split(' requiere ')[-1] for d in dominio)}), "
                           f"así que f se puede evaluar en todos sus puntos.")
        if raiz_exacta is None:
            razones.append(f"f es continua en [{A}, {B}]: no tiene saltos ni puntos donde no esté definida, "
                           f"que es lo que exigen los métodos cerrados.")
            razones.append(f"f({A}) y f({B}) tienen signos opuestos, así que la raíz está garantizada dentro "
                           f"del intervalo (Teorema de Bolzano) y el método puede ir encerrándola en cada iteración.")
            if mono:
                razones.append(f"f′ no cambia de signo en [{A}, {B}], por lo que el intervalo contiene una sola raíz "
                               f"y el método no puede confundirse con otra.")
            else:
                otras = _raices_aproximadas(f, ia, ib, n=2000)
                if len(otras) > 1 and raiz is not None:
                    varias = True
                    mejor = intervalo_bonito(f, raiz, otras)
                    consejo = (f" Para aislar la raíz encontrada conviene usar [{_fmt(mejor[0])}, {_fmt(mejor[1])}]."
                               if mejor else "")
                    razones.append(f"Atención: el intervalo contiene {len(otras)} raíces, así que el método "
                                   f"encuentra solo una de ellas (x ≈ {raiz:.8f}).{consejo}")
        else:
            razones.append(f"f está definida y es continua en [{A}, {B}], y uno de sus extremos es la raíz exacta, "
                           f"por eso el método llega a ella aunque no haya cambio de signo.")
        estrecho = ancho <= 1 + 1e-9
        if metodo == 'biseccion' and tol > 0 and ancho > 0:
            n_teo = max(0, math.ceil(math.log2(ancho / tol)))
            inicio = (f"Es un intervalo estrecho (ancho b − a = {_fmt(ancho)})" if estrecho
                      else f"Su ancho es b − a = {_fmt(ancho)}")
            razones.append(f"{inicio}: con tolerancia {_cientifica(tol)}, "
                           f"Bisección necesita n ≥ log₂({_fmt(ancho)}/{_cientifica(tol)}) ≈ "
                           f"{_fmt(round(math.log2(ancho / tol), 2))}, es decir, unas {n_teo} iteraciones"
                           + ("." if estrecho else "; un intervalo más pequeño alrededor de la raíz reduciría las iteraciones."))
        elif metodo == 'regla_falsa':
            razones.append(f"Es un intervalo estrecho (ancho b − a = {_fmt(ancho)}) y cercano a la raíz, "
                           f"lo que permite que la Regla Falsa converja en pocas iteraciones." if estrecho else
                           f"Su ancho es b − a = {_fmt(ancho)}; un intervalo más pequeño alrededor de la raíz "
                           f"haría que la Regla Falsa convergiera en menos iteraciones.")
        if varias:
            cierre = (f"Por estas razones, [{A}, {B}] es un intervalo válido (garantiza al menos una raíz), pero no es "
                      f"el más adecuado porque contiene varias raíces"
                      + (f"; se recomienda [{_fmt(mejor[0])}, {_fmt(mejor[1])}]." if mejor else "."))
            titulo = f'¿Es apropiado el intervalo [{A}, {B}]?'
        else:
            cierre = f"Por estas razones, [{A}, {B}] es un intervalo apropiado para iniciar el método de {nombre}."
            titulo = f'¿Por qué el intervalo [{A}, {B}] es apropiado?'
        secciones.append({'titulo': titulo,
                          'texto': ' '.join(f"({i}) {r}" for i, r in enumerate(razones, 1)) + ' ' + cierre})

    elif metodo == 'newton':
        X0 = _fmt(a)
        fx0, dfx0, f2x0 = _evaluar(f, a), _evaluar(df, a), _segunda_derivada(f, a)
        if fx0 is not None and dfx0 is not None:
            if raiz is not None:
                dist = abs(a - raiz)
                if ia is not None and ia <= a <= ib:
                    razones.append(f"x₀ = {X0} está dentro de [{_fmt(ia)}, {_fmt(ib)}], donde el Teorema de Bolzano "
                                   f"garantiza la raíz; es decir, está cerca de ella (a una distancia ≈ {_fmt(round(dist, 6))}).")
                elif ia is not None:
                    razones.append(f"x₀ = {X0} está a una distancia ≈ {_fmt(round(dist, 6))} de la raíz, fuera de "
                                   f"[{_fmt(ia)}, {_fmt(ib)}] (el intervalo donde Bolzano la garantiza); un x₀ dentro "
                                   f"de ese intervalo sería una elección más segura.")
                else:
                    razones.append(f"x₀ = {X0} está a una distancia ≈ {_fmt(round(dist, 6))} de la raíz "
                                   f"observada en la gráfica.")
            if dominio:
                razones.append(f"x₀ = {X0} está dentro del dominio de f "
                               f"({'; '.join(d.split(' requiere ')[-1] for d in dominio)}).")
            razones.append(f"f′({X0}) = {_fmt(dfx0)} ≠ 0, así que la fórmula x₁ = x₀ − f(x₀)/f′(x₀) "
                           f"no divide entre cero.")
            if raiz is not None:
                lo, hi = min(a, raiz), max(a, raiz)
                if hi - lo > 1e-12 and _monotonia(df, lo, hi):
                    razones.append(f"f′ no se anula entre x₀ y la raíz, así que las rectas tangentes "
                                   f"no se vuelven horizontales durante las iteraciones.")
            fourier = f2x0 is not None and fx0 * f2x0 > 0
            if f2x0 is not None:
                if fourier:
                    razones.append(f"f({X0}) = {_fmt(fx0)} y f″({X0}) ≈ {_fmt(round(f2x0, 6))} tienen el mismo signo: "
                                   f"f(x₀)·f″(x₀) > 0 (condición de Fourier), lo que asegura la convergencia desde x₀.")
                else:
                    sugerido = None
                    if ia is not None:
                        x_seguro, ok = punto_newton(f, ia, ib)
                        if ok and abs(x_seguro - a) > 1e-9:
                            sugerido = x_seguro
                    razones.append(f"f({X0}) = {_fmt(fx0)} y f″({X0}) ≈ {_fmt(round(f2x0, 6))} tienen signos opuestos, "
                                   f"así que x₀ no cumple la condición de Fourier y la convergencia no estaba asegurada "
                                   f"de antemano (aun así, el método convergió)."
                                   + (f" Un valor inicial más seguro sería x₀ = {_fmt(sugerido)}." if sugerido is not None else ""))
            cierre = (f"Por estas razones, x₀ = {X0} es un valor inicial apropiado para Newton-Raphson."
                      if fourier else
                      f"Por estas razones, x₀ = {X0} es un valor inicial aceptable (el método convergió), "
                      f"aunque no el más seguro para Newton-Raphson.")
            secciones.append({'titulo': (f'¿Por qué x₀ = {X0} es un valor inicial apropiado?' if fourier
                                         else f'¿Es apropiado el valor inicial x₀ = {X0}?'),
                              'texto': ' '.join(f"({i}) {r}" for i, r in enumerate(razones, 1)) + ' ' + cierre})

    elif metodo == 'secante':
        X0, X1 = _fmt(a), _fmt(b)
        f0, f1 = _evaluar(f, a), _evaluar(f, b)
        if f0 is not None and f1 is not None:
            if f0 * f1 < 0:
                razones.append(f"x₀ = {X0} y x₁ = {X1} encierran la raíz: f({X0}) = {_fmt(f0)} y f({X1}) = {_fmt(f1)} "
                               f"tienen signos opuestos (Teorema de Bolzano).")
            elif raiz is not None:
                razones.append(f"x₀ = {X0} y x₁ = {X1} están cerca de la raíz x* ≈ {raiz:.6f} "
                               f"(a distancias ≈ {_fmt(round(abs(a - raiz), 6))} y {_fmt(round(abs(b - raiz), 6))}).")
            if abs(f1 - f0) > 1e-12:
                razones.append(f"f(x₀) ≠ f(x₁), así que la primera secante no es horizontal y la fórmula "
                               f"x₂ = x₁ − f(x₁)(x₁ − x₀)/(f(x₁) − f(x₀)) no divide entre cero.")
            if ia is not None and min(a, b) >= ia - 1e-12 and max(a, b) <= ib + 1e-12 and mono:
                razones.append(f"Entre ambos valores la función es {mono}, así que solo hay una raíz cerca "
                               f"y el método no salta a otra.")
            cierre = f"Por estas razones, x₀ = {X0} y x₁ = {X1} son valores iniciales apropiados para la Secante."
            secciones.append({'titulo': f'¿Por qué x₀ = {X0} y x₁ = {X1} son apropiados?',
                              'texto': ' '.join(f"({i}) {r}" for i, r in enumerate(razones, 1)) + ' ' + cierre})

    # ---------- 3) Raíces de la ecuación y cuál se aproxima ----------
    try:
        texto_raices = describir_raices(f, raiz)
    except Exception:
        texto_raices = None
    if texto_raices:
        secciones.append({'titulo': 'Raíces de la ecuación y cuál se aproxima', 'texto': texto_raices})

    # ---------- 4) Resultado ----------
    if raiz is not None:
        fr = _evaluar(f, raiz)
        secciones.append({'titulo': 'Resultado', 'texto': (
            f"Con el método de {nombre} se obtuvo x ≈ {raiz:.8f} "
            f"en {iteraciones} iteraciones, con tolerancia {_cientifica(tol)}. "
            f"Comprobación: f({raiz:.8f}) ≈ {_cientifica(fr) if fr is not None else 'no definido'}.")})
    return secciones


# ============================================================
# PARTE IV · ECUACIONES FRACCIONARIAS Y FUNCIONES COMPUESTAS
# Restricciones del dominio ANTES de iterar, guardia que impide evaluar
# en puntos prohibidos y detección de asíntotas (falsas raíces).
# ============================================================
RANGO = (-10.0, 10.0)


def extraer_restricciones(expr):
    """Lista de (tipo, argumento) presentes en la expresión normalizada.
    tipo: 'den' (denominador ≠ 0), 'log' (argumento > 0), 'raiz' (radicando ≥ 0),
          'tan' (cos ≠ 0), 'cot' (sen ≠ 0)."""
    partes, vistos = [], set()

    def agregar(tipo, arg):
        clave = (tipo, arg)
        if 'x' in arg and clave not in vistos:
            vistos.add(clave)
            partes.append(clave)

    i = 0
    while i < len(expr):
        antes_ok = i == 0 or not expr[i - 1].isalpha()
        for nombre, tipo in (('log(', 'log'), ('sqrt(', 'raiz'), ('tan(', 'tan'),
                             ('sec(', 'tan'), ('cot(', 'cot'), ('csc(', 'cot')):
            if antes_ok and expr.startswith(nombre, i):
                arg, _ = _grupo(expr, i + len(nombre) - 1)
                agregar(tipo, arg)
        if expr[i] == '/' and not expr.startswith('/log(10)', i):
            j = i + 1
            if j < len(expr) and expr[j] == '(':
                den, _ = _grupo(expr, j)
            else:
                m = re.match(r'[A-Za-z_][A-Za-z0-9_]*(\([^()]*\))?|[\d.]+', expr[j:])
                den = m.group(0) if m else ''
            agregar('den', den)
        if expr.startswith('**(', i) or expr.startswith('**', i):
            # Potencias fraccionarias con denominador par: x**(1/2) -> radicando ≥ 0
            j = i + 2
            exp_txt = _grupo(expr, j)[0] if j < len(expr) and expr[j] == '(' else ''
            m = re.fullmatch(r'\s*-?\d+\s*/\s*(\d+)\s*', exp_txt)
            if m and int(m.group(1)) % 2 == 0:
                base = _base_de_potencia(expr, i)
                if base:
                    agregar('raiz', base)
        i += 1
    return partes


def _base_de_potencia(expr, i):
    """Base de la potencia que termina justo antes de expr[i] (los '**')."""
    if i > 0 and expr[i - 1] == ')':
        nivel = 0
        for k in range(i - 1, -1, -1):
            if expr[k] == ')':
                nivel += 1
            elif expr[k] == '(':
                nivel -= 1
                if nivel == 0:
                    return expr[k + 1:i - 1]
    m = re.search(r'[A-Za-z0-9_.]+$', expr[:i])
    return m.group(0) if m else ''


def _g(arg):
    return _funcion_de(arg)


def _valor(arg, x):
    try:
        return _evaluar(_g(arg), x)
    except Exception:
        return None


def _cond_corta(arg, tipo):
    """Condición sin repetir el argumento: 'x²-4 ≠ 0, es decir, x ≠ -2, x ≠ 2' -> 'x ≠ -2, x ≠ 2'."""
    c = _condicion(arg, tipo)
    return c.split('es decir, ')[-1]


def describir_restricciones(partes):
    """Texto de cada restricción, en notación de cuaderno."""
    textos = []
    for tipo, arg in partes:
        t = _texto_arg(arg)
        if tipo == 'den':
            m = re.fullmatch(r'(tan|sin)\((.*)\)', arg)
            if m:
                u = _texto_arg(m.group(2))
                textos.append(f"Denominador: {t} ≠ 0  →  {u} ≠ kπ")
            elif re.fullmatch(r'cos\((.*)\)', arg):
                u = _texto_arg(arg[4:-1])
                textos.append(f"Denominador: {t} ≠ 0  →  {u} ≠ π/2 + kπ")
            else:
                textos.append(f"Denominador: {t} ≠ 0  →  {_cond_corta(arg, '!=')}")
        elif tipo == 'log':
            textos.append(f"Logaritmo: ln({t}) necesita {t} > 0  →  {_cond_corta(arg, '>')}")
        elif tipo == 'raiz':
            c = _cond_corta(arg, '>=')
            textos.append(f"Radicando: √({t}) necesita {t} ≥ 0" + ("" if c.startswith(t) else f"  →  {c}"))
        elif tipo == 'tan':
            textos.append(f"Tangente/secante: cos({t}) ≠ 0  →  {t} ≠ π/2 + kπ")
        elif tipo == 'cot':
            textos.append(f"Cotangente/cosecante: sen({t}) ≠ 0  →  {t} ≠ kπ")
    return textos


def motivo_prohibido(partes, x):
    """Explica por qué f no se puede evaluar en x (o None si sí se puede)."""
    X = _fmt(round(x, 8))
    for tipo, arg in partes:
        v = _valor(arg, x)
        t = _texto_arg(arg)
        if tipo == 'den' and (v is None or abs(v) < 1e-12):
            return f"en x = {X} el denominador {t} vale 0 (división entre cero)"
        if tipo == 'log' and v is not None and v <= 0:
            return f"en x = {X} el argumento del logaritmo {t} vale {_fmt(round(v, 8))} ≤ 0"
        if tipo == 'raiz' and v is not None and v < 0:
            return f"en x = {X} el radicando {t} vale {_fmt(round(v, 8))} < 0"
        if tipo == 'tan':
            c = _valor(f"cos({arg})", x)
            if c is not None and abs(c) < 1e-12:
                return f"en x = {X} cos({t}) = 0 (la tangente no está definida)"
        if tipo == 'cot':
            sn = _valor(f"sin({arg})", x)
            if sn is not None and abs(sn) < 1e-12:
                return f"en x = {X} sen({t}) = 0 (la cotangente no está definida)"
    return None


def puntos_prohibidos(partes, xmin, xmax):
    """Ceros de denominadores (y de cos/sen en tan/cot) dentro del rango: asíntotas candidatas."""
    puntos = []
    for tipo, arg in partes:
        if tipo == 'den':
            g = _g(arg)
        elif tipo == 'tan':
            g = _g(f"cos({arg})")
        elif tipo == 'cot':
            g = _g(f"sin({arg})")
        else:
            continue
        h = lambda x, g=g: _evaluar(g, x) if _evaluar(g, x) is not None else float('nan')
        for r in _raices_aproximadas(h, xmin, xmax, n=4000):
            puntos.append(round(r, 6) if abs(r - round(r, 6)) < 1e-7 else r)
    unicos = []
    for p in sorted(puntos):
        if not unicos or abs(p - unicos[-1]) > 1e-6:
            unicos.append(p)
    return unicos


def intervalos_dominio(f, polos, xmin, xmax, n=4000, partes=None):
    """Tramos donde f está definida (sin contar los puntos aislados prohibidos)."""
    aislados = [p for p in polos
                if _evaluar(f, p - 1e-6 * max(1, abs(p))) is not None
                and _evaluar(f, p + 1e-6 * max(1, abs(p))) is not None]

    def definida(x):
        if any(abs(x - p) < 1e-9 for p in aislados):
            return True          # los puntos aislados (asíntotas) se reportan aparte
        if partes:
            # Se usan las restricciones matemáticas (no el desbordamiento numérico, como e^(1/x) cerca de 0)
            return motivo_prohibido(partes, x) is None
        return _evaluar(f, x) is not None

    tramos = []
    paso = (xmax - xmin) / n
    inicio = None
    previo = None
    for k in range(n + 1):
        x = xmin + k * paso
        ok = definida(x)
        if ok and inicio is None:
            inicio = xmin if k == 0 else _frontera(definida, previo, x)
        if not ok and inicio is not None:
            tramos.append((inicio, _frontera(definida, x, previo)))
            inicio = None
        previo = x
    if inicio is not None:
        tramos.append((inicio, xmax))
    return tramos


def _frontera(definida, x_no, x_si):
    """Punto donde f pasa de no definida a definida (bisección sobre 'está definida')."""
    for _ in range(60):
        m = (x_no + x_si) / 2
        if definida(m):
            x_si = m
        else:
            x_no = m
    r6 = round(x_si, 6)
    return float(r6) if abs(x_si - r6) < 1e-6 else x_si


def _fmt_x(p):
    """Muestra los múltiplos de π/2 como π/2, π, 3π/2… y el resto con _fmt."""
    k = p / (math.pi / 2)
    if abs(p) > 1e-9 and abs(k - round(k)) < 1e-6:
        k = int(round(k))
        signo = "−" if k < 0 else ""
        k = abs(k)
        if k % 2 == 0:
            n = k // 2
            return f"{signo}{'' if n == 1 else n}π"
        return f"{signo}{'' if k == 1 else k}π/2"
    return _fmt(p)


def texto_dominio(f, tramos, polos, xmin, xmax, partes=None):
    def incluido(x):
        return (motivo_prohibido(partes, x) is None) if partes else (_evaluar(f, x) is not None)

    if not tramos:
        return f"f no está definida en ningún punto de [{_fmt(xmin)}, {_fmt(xmax)}]."
    trozos = []
    for a, b in tramos:
        izq = "(−∞" if abs(a - xmin) < 1e-9 else ("[" if incluido(a) else "(") + _fmt(a)
        der = "∞)" if abs(b - xmax) < 1e-9 else _fmt(b) + ("]" if incluido(b) else ")")
        trozos.append(f"{izq}, {der}")
    texto = "D(f) = " + " ∪ ".join(trozos)
    excl = [p for p in polos if any(a < p < b for a, b in tramos)]
    if excl:
        lista = ", ".join(_fmt_x(p) for p in excl[:8]) + (", …" if len(excl) > 8 else "")
        texto += f", excepto x = {lista}"
    if len(tramos) > 1 or excl or any(abs(a - xmin) > 1e-9 or abs(b - xmax) > 1e-9 for a, b in tramos):
        texto += f"  (revisado en [{_fmt(xmin)}, {_fmt(xmax)}])"
    return texto


def asintotas_con_cambio_de_signo(f, polos):
    """Polos donde f cambia de signo: parecen raíces en la gráfica, pero NO lo son."""
    falsas = []
    for p in polos:
        h = 1e-4 * max(1.0, abs(p))
        izq, der = _evaluar(f, p - h), _evaluar(f, p + h)
        if izq is not None and der is not None and izq * der < 0:
            falsas.append(p)
    return falsas


def analizar_restricciones(ecuacion, xmin=RANGO[0], xmax=RANGO[1]):
    """Análisis completo del dominio para mostrar antes de iterar."""
    expr = normalizar_expresion(ecuacion)
    f, _, f_str, _ = obtener_funciones(ecuacion)
    partes = extraer_restricciones(expr)
    polos = puntos_prohibidos(partes, xmin, xmax)
    tramos = intervalos_dominio(f, polos, xmin, xmax, partes=partes)
    falsas = asintotas_con_cambio_de_signo(f, polos)
    return {
        'expr': expr, 'f': f, 'f_str': f_str, 'partes': partes,
        'restricciones': describir_restricciones(partes),
        'polos': polos, 'tramos': tramos,
        'dominio': texto_dominio(f, tramos, polos, xmin, xmax, partes),
        'falsas': falsas,
    }


# ------------------------------------------------------------
# 2) Guardia: nunca evaluar en puntos prohibidos
# ------------------------------------------------------------
class PuntoProhibido(ValueError):
    pass


def con_guardia(f, partes):
    def f_segura(x):
        motivo = motivo_prohibido(partes, x)
        if motivo is None:
            y = _evaluar(f, x)
            if y is not None:
                return y
            motivo = f"en x = {_fmt(round(x, 8))} la función no está definida"
        raise PuntoProhibido(motivo)
    return f_segura


def verificar_intervalo(f, partes, polos, a, b, metodo):
    """Antes de iterar: el intervalo (o los valores iniciales) deben estar dentro del dominio."""
    if metodo in ('biseccion', 'regla_falsa', 'secante'):
        lo, hi = min(a, b), max(a, b)
        for x in (lo, hi):
            motivo = motivo_prohibido(partes, x)
            if motivo or _evaluar(f, x) is None:
                raise PuntoProhibido(f"No se puede iniciar en x = {_fmt(x)}: "
                                     f"{motivo or 'la función no está definida ahí'}. "
                                     f"Elige valores dentro de D(f).")
        for p in polos:
            if lo < p < hi:
                motivo = motivo_prohibido(partes, p) or f"x = {_fmt(p)} no pertenece al dominio"
                h = 1e-6 * max(1, abs(p))
                izq, der = _evaluar(f, p - h), _evaluar(f, p + h)
                if izq is not None and der is not None and izq * der < 0:
                    extra = ("Ahí f cambia de signo por una asíntota (no es una raíz), así que no es continua "
                             "y no se puede aplicar Bolzano.")
                else:
                    extra = "Ese punto no pertenece al dominio, así que f no es continua en todo el intervalo."
                raise PuntoProhibido(
                    f"El intervalo [{_fmt(lo)}, {_fmt(hi)}] contiene un punto prohibido: {motivo}. {extra} "
                    f"Elige un intervalo que no contenga x = {_fmt(p)}.")
        if metodo != 'secante' and not _continua_en(f, lo, hi):
            malo = next((lo + (hi - lo) * k / 400 for k in range(401)
                         if _evaluar(f, lo + (hi - lo) * k / 400) is None), None)
            detalle = (motivo_prohibido(partes, malo) if malo is not None else None) or \
                "la función no está definida o da un salto dentro del intervalo"
            raise PuntoProhibido(f"El intervalo [{_fmt(lo)}, {_fmt(hi)}] no está completamente dentro "
                                 f"del dominio: {detalle}. Elige un intervalo dentro de D(f).")
    else:
        motivo = motivo_prohibido(partes, a)
        if motivo or _evaluar(f, a) is None:
            raise PuntoProhibido(f"No se puede iniciar Newton en x₀ = {_fmt(a)}: "
                                 f"{motivo or 'la función no está definida ahí'}.")


def puntos_grafica_dominio(f, polos, lo, hi, n=300, recorte=60.0):
    """Puntos para la gráfica, cortando la curva en las asíntotas para no unirlas."""
    pts = []
    for k in range(n + 1):
        x = lo + k * (hi - lo) / n
        if pts and any(pts[-1]['x'] < p <= x for p in polos):
            pts.append({'x': round(x - 1e-9, 5), 'y': None})
        y = _evaluar(f, x)
        if y is None or abs(y) > recorte:
            pts.append({'x': round(x, 5), 'y': None})
        else:
            pts.append({'x': round(x, 5), 'y': round(y, 5)})
    return pts


def sugerencias_seguras(f, polos, xmin=RANGO[0], xmax=RANGO[1], maximo=6):
    """Intervalos con extremos redondos que contienen una sola raíz y NINGÚN punto prohibido."""
    raices = [r for r in _raices_aproximadas(f, xmin, xmax)
              if not any(abs(r - p) < 1e-6 for p in polos)]
    sugerencias = []
    for r in raices:
        intervalo = intervalo_bonito(f, r, list(raices) + list(polos))
        if not intervalo:
            continue
        a, b = intervalo
        if any(a <= p <= b for p in polos):
            continue
        x0, fourier = punto_newton(f, a, b)
        sugerencias.append({
            'raiz': round(r, 6), 'a': _fmt(a), 'b': _fmt(b), 'x0_txt': _fmt(x0),
            'tipo': _tipo_raiz(r), 'fa': _fmt(_evaluar(f, a)), 'fb': _fmt(_evaluar(f, b)),
            'fourier': fourier,
        })
        if len(sugerencias) >= maximo:
            break
    return sugerencias


def datos_dominio(an):
    return {
        'restricciones': an['restricciones'],
        'dominio': an['dominio'],
        'polos': [_fmt_x(p) for p in an['polos'][:12]],
        'falsas': [_fmt_x(p) for p in an['falsas'][:12]],
    }


def _limpiar_str(v, default):
    if v is None:
        return default
    s = str(v).strip()
    return s if s else default


@bp_raices.route('/raices/graficar', methods=['POST'])
def raices_graficar():
    datos = request.get_json(silent=True) or {}
    try:
        f, _, f_str, _ = obtener_funciones(datos.get('ecuacion', ''))
        xmin = parse_float_flexible(datos.get('xmin'), -5.0)
        xmax = parse_float_flexible(datos.get('xmax'), 5.0)
        if xmin >= xmax:
            raise ValueError(
                "En 'Ver desde / hasta', el primer número debe ser menor que el segundo."
            )
        try:
            an = analizar_restricciones(datos.get('ecuacion', ''), min(xmin, -10.0), max(xmax, 10.0))
            polos = an['polos']
        except Exception:
            polos = []
        return jsonify(
            ok=True,
            puntos=puntos_grafica_dominio(f, polos, xmin, xmax) if polos else generar_puntos(f, xmin, xmax),
            interpretacion=bonito(f_str),
            asintotas=[p for p in polos if xmin < p < xmax][:30],
        )
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@bp_raices.route('/raices/sugerir', methods=['POST'])
def raices_sugerir():
    """Revisa el dominio (Parte IV) y sugiere intervalos seguros: dentro del dominio y sin asíntotas."""
    datos = request.get_json(silent=True) or {}
    try:
        an = analizar_restricciones(datos.get('ecuacion', ''))
        sugerencias = sugerencias_seguras(an['f'], an['polos'], -10.0, 10.0)
        rango = "[-10, 10]"
        if not sugerencias:
            sugerencias = sugerencias_seguras(an['f'], an['polos'], -100.0, 100.0)
            rango = "[-100, 100]"
        return jsonify(ok=True, sugerencias=sugerencias, rango=rango,
                       interpretacion=bonito(an['f_str']), **datos_dominio(an),
                       puntos=puntos_grafica_dominio(an['f'], an['polos'], -10.0, 10.0),
                       asintotas=an['polos'][:30])
    except Exception as e:
        return jsonify(ok=False, error=str(e))


# ============================================================
# JUSTIFICACIÓN CORTA (puntos breves para mostrar en pantalla)
# ============================================================
def justificacion_corta(f, df, metodo, a, b, raiz, tabla, tol, an=None):
    """Lista de puntos cortos {'titulo', 'texto'}: dominio, valores iniciales,
    método, raíz, convergencia y comprobación."""
    puntos = []
    cerrado = metodo in ('biseccion', 'regla_falsa')
    polos = an['polos'] if an else []

    # 1) Dominio
    if an and an.get('restricciones'):
        dom = re.sub(r'\s*\(revisado en[^)]*\)', '', an['dominio']).strip()
        puntos.append({'titulo': 'Dominio', 'texto': dom})
    else:
        puntos.append({'titulo': 'Dominio', 'texto': 'f está definida y es continua en todo ℝ.'})

    # 2) Intervalo o valores iniciales
    if cerrado:
        A, B = _fmt(min(a, b)), _fmt(max(a, b))
        fa, fb = _evaluar(f, min(a, b)), _evaluar(f, max(a, b))
        if _es_cero(f, min(a, b)) or _es_cero(f, max(a, b)):
            x0 = A if _es_cero(f, min(a, b)) else B
            puntos.append({'titulo': f'Intervalo [{A}, {B}]',
                           'texto': f'f({x0}) = 0: un extremo ya es la raíz. No hay cambio de signo, '
                                    f'así que no aplica Bolzano; la raíz se comprueba directamente.'})
        elif fa is not None and fb is not None:
            puntos.append({'titulo': f'Intervalo [{A}, {B}]',
                           'texto': f'f({A}) = {_fmt(fa)} y f({B}) = {_fmt(fb)}: cambio de signo, '
                                    f'hay una raíz en ({A}, {B}) por Bolzano.'})
    elif metodo == 'newton':
        X0 = _fmt(a)
        fx0, dfx0, f2 = _evaluar(f, a), _evaluar(df, a), _segunda_derivada(f, a)
        if dfx0 is not None:
            texto = f"f′({X0}) = {_fmt(dfx0)} ≠ 0"
            if fx0 is not None and f2 is not None:
                texto += ("; f(x₀)·f″(x₀) > 0, cumple la condición de Fourier." if fx0 * f2 > 0
                          else "; no cumple la condición de Fourier, pero el método convergió.")
            puntos.append({'titulo': f'Valor inicial x₀ = {X0}', 'texto': texto})
    elif metodo == 'secante':
        X0, X1 = _fmt(a), _fmt(b)
        f0, f1 = _evaluar(f, a), _evaluar(f, b)
        if f0 is not None and f1 is not None:
            texto = f"f({X0}) = {_fmt(f0)} y f({X1}) = {_fmt(f1)}"
            texto += (": tienen signos opuestos (encierran la raíz)." if f0 * f1 < 0
                      else ": son distintos, la primera secante no es horizontal.")
            puntos.append({'titulo': f'Valores iniciales x₀ = {X0}, x₁ = {X1}', 'texto': texto})

    # 3) Por qué el método
    porque = {
        'biseccion': 'Bisección: método cerrado, converge siempre que haya cambio de signo.',
        'regla_falsa': 'Falsa posición (regla falsa): método cerrado, usa la recta entre (a, f(a)) y (b, f(b)).',
        'newton': 'Newton-Raphson: converge muy rápido (orden 2) si f′(x₀) ≠ 0.',
        'secante': 'Secante: no necesita derivada y converge rápido (orden ≈ 1.618).',
    }
    if metodo in porque:
        puntos.append({'titulo': 'Método', 'texto': porque[metodo]})

    # 4) Raíz encontrada
    if raiz is not None:
        if abs(raiz) < 1e-9:
            texto = "x = 0"
        else:
            texto = f"x ≈ {raiz:.8f} ({'positiva' if raiz > 0 else 'negativa'})"
        try:
            todas = [r for r in _raices_aproximadas(f, -10.0, 10.0)
                     if not any(abs(r - p) < 1e-6 for p in polos)]
        except Exception:
            todas = []
        if len(todas) > 1:
            texto += (f". La ecuación tiene {len(todas)} raíces en [−10, 10]: "
                      + ", ".join(f"{r:.4f}" for r in todas[:6]))
        elif len(todas) == 1:
            texto += ". Es la única raíz real."
        puntos.append({'titulo': 'Raíz', 'texto': texto})

    # 5) Convergencia
    if tabla:
        ea = [fila['error_abs'] for fila in tabla]
        n = len(tabla)
        fr = _evaluar(f, raiz) if raiz is not None else None
        if ea[-1] >= tol and fr is not None and abs(fr) < 1e-12:
            texto = f"Se detuvo en la iteración {n} porque f(x) = 0 exactamente."
        elif metodo == 'biseccion':
            ancho = abs(b - a)
            texto = f"Ea se reduce a la mitad en cada iteración ({n} iteraciones"
            if ancho > 0 and tol > 0:
                texto += f"; teoría: n > log₂({_fmt(ancho)}/{_cientifica(tol)}) = {math.log2(ancho / tol):.2f}"
            texto += ")."
        else:
            PISO = 1e-13
            ordenes = []
            for k in range(2, n):
                if min(ea[k], ea[k - 1], ea[k - 2]) > PISO and ea[k - 1] != ea[k - 2]:
                    try:
                        ordenes.append(math.log(ea[k] / ea[k - 1]) / math.log(ea[k - 1] / ea[k - 2]))
                    except (ValueError, ZeroDivisionError):
                        pass
            if metodo == 'regla_falsa':
                razones = [ea[k] / ea[k - 1] for k in range(2, n) if ea[k - 1] > PISO]
                texto = (f"Ea_k / Ea_(k−1) ≈ {razones[-1]:.4f} (casi constante): convergencia lineal, {n} iteraciones."
                         if razones else f"Convergió en {n} iteraciones.")
            elif ordenes:
                teo = '2' if metodo == 'newton' else '1.618'
                texto = f"Orden observado p ≈ {ordenes[-1]:.2f} (teórico {teo}), {n} iteraciones."
            else:
                texto = f"Convergió en {n} iteraciones."
        texto = f"Ea final = {_cientifica(ea[-1])} < {_cientifica(tol)}. " + texto if ea[-1] < tol else texto
        puntos.append({'titulo': 'Convergencia', 'texto': texto})

    # 6) Comprobación
    if raiz is not None:
        fr = _evaluar(f, raiz)
        if fr is not None:
            xr = "0" if abs(raiz) < 1e-9 else f"{raiz:.8f}"
            if fr == 0:
                texto = f"f({xr}) = 0 exactamente."
            elif abs(fr) <= 1e-4:
                texto = f"f({xr}) ≈ {_cientifica(fr)} ≈ 0"
            else:
                texto = f"f({xr}) ≈ {_cientifica(fr)}, pequeño (el método para cuando Ea < tol en x)."
            puntos.append({'titulo': 'Comprobación', 'texto': texto})
    return puntos


@bp_raices.route('/raices', methods=['GET', 'POST'])
def raices():
    def_ecuacion = "x⁴ - 5x³ + 0.5x² - 11x + 10"
    def_metodo = "biseccion"
    def_a = "0.6"
    def_b = "1.0"
    def_tol = "0.000001"
    def_max_iter = "100"

    if request.method == 'GET':
        puntos_iniciales = []
        try:
            f, _, _, _ = obtener_funciones(def_ecuacion)
            lo, hi = rango_por_defecto(float(def_a), float(def_b), def_metodo)
            puntos_iniciales = generar_puntos(f, lo, hi)
        except Exception:
            pass
        return render_template(
            'raices.html', ecuacion=def_ecuacion, metodo=def_metodo,
            a=def_a, b=def_b, tol=def_tol, max_iter=def_max_iter,
            tabla=[], pasos=[], raiz_hallada=None, raices_secante=[],
            error=None, puntos_grafica=puntos_iniciales,
            derivada_tex="", interpretacion="", analisis=None, asintotas=[],
        )

    ecuacion_input = _limpiar_str(request.form.get('ecuacion'), def_ecuacion)
    metodo = _limpiar_str(request.form.get('metodo'), def_metodo)
    a_str = _limpiar_str(request.form.get('a'), def_a)
    b_str = _limpiar_str(request.form.get('b'), def_b)
    tol_str = _limpiar_str(request.form.get('tol'), def_tol)
    max_iter_str = _limpiar_str(request.form.get('max_iter'), def_max_iter)

    tabla, pasos, puntos_grafica, raices_secante = [], [], [], []
    raiz_hallada, error = None, None
    derivada_tex, interpretacion = "", ""
    justificacion = []
    just_corta = []
    analisis, asintotas, polos = None, [], []

    try:
        a_val = parse_float_flexible(a_str, 0.0)
        b_val = parse_float_flexible(b_str, a_val + 1.0)
        tol_val = parse_float_flexible(tol_str, 0.0001)
        if tol_val <= 0:
            raise ValueError("La tolerancia debe ser un número positivo.")
        max_iter = parse_int_flexible(max_iter_str, 20)

        f, df, f_str, df_str = obtener_funciones(ecuacion_input)
        interpretacion = bonito(f_str)
        derivada_tex = bonito(df_str)

        # Parte IV: identificar las restricciones del dominio ANTES de iterar
        an = analizar_restricciones(ecuacion_input)
        analisis = datos_dominio(an)
        partes, polos = an['partes'], an['polos']
        lo, hi = rango_por_defecto(a_val, b_val, metodo)
        asintotas = [p for p in polos if lo < p < hi][:30]
        puntos_grafica = puntos_grafica_dominio(f, polos, lo, hi) if polos else generar_puntos(f, lo, hi)
        verificar_intervalo(f, partes, polos, a_val, b_val, metodo)
        f_metodo = con_guardia(f, partes) if partes else f   # nunca evalúa en puntos prohibidos

        if metodo == 'biseccion':
            tabla, pasos, raiz_hallada = metodo_biseccion(f_metodo, a_val, b_val, tol_val, max_iter)
        elif metodo == 'regla_falsa':
            tabla, pasos, raiz_hallada = metodo_regla_falsa(f_metodo, a_val, b_val, tol_val, max_iter)
        elif metodo == 'newton':
            tabla, pasos, raiz_hallada = metodo_newton_raphson(f_metodo, df, a_val, tol_val, max_iter)
        elif metodo == 'secante':
            try:
                tabla, pasos, raiz_hallada = metodo_secante(f_metodo, a_val, b_val, tol_val, max_iter)
            except ValueError:
                raices_secante = detectar_raices_secante_intervalo(f, a_val, b_val, tol_val, max_iter)
                if raices_secante:
                    r0 = raices_secante[0]
                    delta = max(abs(b_val - a_val) * 0.05, 0.05)
                    tabla, pasos, raiz_hallada = metodo_secante(f_metodo, r0 - delta, r0 + delta * 0.5, tol_val, max_iter)
                else:
                    raise
            raices_secante = detectar_raices_secante_intervalo(
                f, a_val, b_val, tol_val, max_iter, raiz_hallada
            )
        else:
            raise ValueError(f"Método desconocido: {metodo}")

        if raiz_hallada is not None:
            raiz_hallada = float(raiz_hallada)
            if any(abs(raiz_hallada - p) < 1e-6 for p in polos):
                raise PuntoProhibido(
                    f"El método se acercó a x = {_fmt_x(raiz_hallada)}, que es una asíntota (punto prohibido), "
                    f"no una raíz: ahí f cambia de signo porque el denominador se anula. Elige otro intervalo.")
            try:
                justificacion = justificacion_examen(
                    f, df, interpretacion, derivada_tex, _es_polinomio(ecuacion_input),
                    metodo, a_val, b_val, raiz_hallada, len(tabla), tol_val,
                    expr=normalizar_expresion(ecuacion_input),
                )
            except Exception:
                justificacion = []
            if partes:
                seccion = {'titulo': 'Restricciones del dominio (antes de iterar)', 'texto': (
                    "; ".join(an['restricciones']) + ". " + an['dominio'] + ". "
                    + (f"En x = {', '.join(_fmt_x(p) for p in an['falsas'][:6])} f cambia de signo por una "
                       f"asíntota: esos puntos NO son raíces y se excluyeron. " if an['falsas'] else "")
                    + f"Durante las {len(tabla)} iteraciones el método evaluó f solo en puntos del dominio "
                      f"(ningún denominador cero ni radicando o argumento de logaritmo no permitido).")}
                justificacion = [seccion] + [x for x in justificacion if x['titulo'] != 'Dominio de la función']
            try:
                just_corta = justificacion_corta(f, df, metodo, a_val, b_val, raiz_hallada, tabla, tol_val, an)
            except Exception:
                just_corta = []

    except PuntoProhibido as e:
        error = f"🚧 Punto prohibido: {e}"
    except Exception as e:
        texto = str(e)
        if 'math domain error' in texto or 'complex' in texto.lower():
            texto = ("La función no está definida en un punto que visitó el método "
                     "(por ejemplo ln, √ o una división de un valor no permitido). "
                     "Revisa el dominio y prueba otro valor inicial o un método cerrado como Bisección.")
        elif isinstance(e, (ZeroDivisionError, OverflowError)):
            texto = ("El método llegó a una división entre cero o a un número demasiado grande. "
                     "Prueba con otros valores iniciales más cerca de la raíz.")
        error = f"Ocurrió un error: {texto}"

    return render_template(
        'raices.html', ecuacion=ecuacion_input, metodo=metodo,
        a=a_str, b=b_str, tol=tol_str, max_iter=max_iter_str,
        tabla=tabla, pasos=pasos, raiz_hallada=raiz_hallada,
        raices_secante=raices_secante, error=error,
        puntos_grafica=puntos_grafica, derivada_tex=derivada_tex,
        interpretacion=interpretacion, justificacion=justificacion, just_corta=just_corta,
        analisis=analisis, asintotas=asintotas,
    )