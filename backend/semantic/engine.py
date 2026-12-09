"""
Motor del modelo semantico.

Resuelve las tres cosas dificiles de una capa semantica de BI:

  1. RESOLUCION DE RUTAS con deteccion de ambiguedad. Cuando hay mas de un
     camino entre dos entidades, el motor NO elige uno en silencio: falla y
     obliga a decidir. Es la regla que evita que Astrolabio entregue un numero
     plausible pero equivocado.

  2. AGREGACION A PRUEBA DE FAN TRAP. Cada metrica se agrega en su propio CTE,
     a su propio grano, y solo despues se unen por las llaves de dimension. Un
     objetivo mensual nunca se multiplica por el numero de facturas del mes.

  3. ESTADOS ASOCIATIVOS (seleccionado / posible / alternativo / excluido) al
     estilo Qlik, calculados sobre SQL.

Distincion de diseño importante: la ambiguedad de rutas es un ERROR cuando se
agrega (dos caminos dan dos numeros distintos y hay que saber cual se quiere),
pero es una UNION cuando se calculan estados asociativos (un valor es alcanzable
si lo es por cualquier camino).
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Any

import sqlglot
import sqlglot.expressions as exp
import yaml

from semantic.formula import COL_ANIO, COL_PERIODO

#: Columna que dice con que mes se calcularon las metricas de tiempo cuando el mes
#: no estaba en el desglose. Se quita de las filas antes de devolverlas —no es un
#: dato pedido— pero viaja hasta arriba porque quien lee la cifra tiene derecho a
#: saber de que mes es, sobre todo cuando no lo eligio nadie.
COL_MES_USADO = "__mes_usado"

#: Prefijo de las cifras que se bajan escondidas para saber si un mes trae dato de
#: ELLAS. Ver `Compilador.compilar`. Nunca salen del compilador: se leen dentro del
#: propio SQL y no aparecen en el SELECT de arriba.
COL_BASE = "__base_"
#: Si una fila de la espina venia en los datos o se agrego al completar los meses.
COL_REAL = "__real"
from semantic.formula import Contexto, ContextoCompuesta, ErrorFormula
from semantic.formula import compilar as compilar_formula
from semantic.formula import Compuesta, MARCA_CAPA, compilar_compuesta
from semantic.formula import revisar as revisar_formula
from semantic.formula import revisar_compuesta


# --------------------------------------------------------------------------- #
# Excepciones de dominio: cada una representa una decision que el motor se
# niega a tomar por su cuenta.
# --------------------------------------------------------------------------- #

class ErrorModelo(Exception):
    """Base de los errores del modelo semantico."""


class RutaAmbigua(ErrorModelo):
    def __init__(self, desde: str, hasta: str, rutas: list[list[str]]):
        self.desde, self.hasta, self.rutas = desde, hasta, rutas
        opciones = "\n".join(
            f"    {i + 1}. " + " → ".join(r) for i, r in enumerate(rutas)
        )
        super().__init__(
            f"Hay {len(rutas)} caminos posibles de '{desde}' a '{hasta}' y dan "
            f"resultados distintos. Elige cual usar:\n{opciones}"
        )


class SinRuta(ErrorModelo):
    def __init__(self, desde: str, hasta: str):
        self.desde, self.hasta = desde, hasta
        super().__init__(
            f"'{desde}' no tiene ninguna relacion con '{hasta}', asi que esa "
            f"metrica no se puede desglosar por esa dimension."
        )


# --------------------------------------------------------------------------- #
# Modelo
# --------------------------------------------------------------------------- #

@dataclass
class Campo:
    nombre: str
    tipo: str
    rol: str
    etiqueta: str | None = None
    visible: bool = True
    pii: bool = False
    #: No se repite, aunque no sea la clave primaria. Ver `CampoDef.unico`.
    unico: bool = False
    #: Que periodo identifica, si identifica alguno. Ver `CampoDef.grano_tiempo`.
    grano_tiempo: str | None = None
    #: Por que otra columna se ordenan sus valores. Ver `CampoDef.ordenar_por`.
    ordenar_por: str | None = None


@dataclass
class Entidad:
    nombre: str
    tipo: str
    tabla: str
    campos: dict[str, Campo]
    clave_primaria: str | None = None
    grano: list[str] = dc_field(default_factory=list)
    #: Toda la tabla es una foto y el periodo no toca ninguna de sus cifras. Lo
    #: heredan todas sus metricas. Ver `EntidadDef.ignora_periodo`.
    ignora_periodo: bool = False


@dataclass
class Relacion:
    entidad_a: str
    campo_a: str
    entidad_b: str
    campo_b: str
    cardinalidad: str
    direccion_filtro: str
    #: Solo las activas se recorren al consultar. Ver `RelacionDef.activa`.
    activa: bool = True

    @property
    def clave(self) -> str:
        """Como se nombra esta relacion desde una metrica. Ver `Metrica.uniones`."""
        return (f"{self.entidad_a}.{self.campo_a} -> "
                f"{self.entidad_b}.{self.campo_b}")

    @property
    def par(self) -> tuple[str, str]:
        return tuple(sorted((self.entidad_a, self.entidad_b)))  # type: ignore[return-value]


@dataclass
class Metrica:
    nombre: str
    etiqueta: str
    #: El hecho del que se agrega, y por tanto el FROM de su CTE. `None` la marca
    #: como COMPUESTA: no lee ninguna tabla, solo combina otras metricas, y se
    #: calcula despues de unirlas. Ver `Compilador.compilar`.
    entidad: str | None
    expresion: str
    formato: str = "numero"
    #: Relaciones que ESTA metrica usa en vez de la activa. Ver `Modelo.grafo_con`.
    uniones: tuple[str, ...] = ()
    #: El periodo no la toca: es una foto, no un flujo. Ver `MetricaDef.ignora_periodo`
    #: y `Compilador.compilar`.
    ignora_periodo: bool = False
    #: Vale CERO cuando no hay dato, en vez de quedarse vacia. Ver
    #: `MetricaDef.sin_dato_cero`.
    sin_dato_cero: bool = False
    #: La tabla de medidas donde el usuario la guardo, si la guardo en alguna. El
    #: compilador no la mira: es para agrupar en la interfaz. Una compuesta no sale
    #: de ningun hecho, asi que es lo unico que la ordena.
    tabla_medidas: str | None = None
    #: Campos cuyos filtros no la tocan. Ver `MetricaDef.ignora_filtros`.
    ignora_filtros: tuple[str, ...] = ()

    def ignora_filtro(self, campo: str) -> bool:
        """Si el filtro sobre `campo` ("Entidad.campo") no aplica a esta metrica."""
        if not self.ignora_filtros:
            return False
        solo = campo.split(".", 1)[-1]
        return campo in self.ignora_filtros or solo in self.ignora_filtros

    @property
    def compuesta(self) -> bool:
        return self.entidad is None


class Modelo:
    def __init__(self, ruta: str | Path):
        crudo = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
        self.nombre: str = crudo["modelo"]
        self.version: int = crudo["version"]

        self.entidades: dict[str, Entidad] = {}
        for e in crudo["entidades"]:
            campos = {
                c["nombre"]: Campo(
                    nombre=c["nombre"], tipo=c["tipo"], rol=c["rol"],
                    etiqueta=c.get("etiqueta"), visible=c.get("visible", True),
                    pii=c.get("pii", False), unico=c.get("unico", False),
                    grano_tiempo=c.get("grano_tiempo"),
                    ordenar_por=c.get("ordenar_por"),
                )
                for c in e["campos"]
            }
            self.entidades[e["nombre"]] = Entidad(
                nombre=e["nombre"], tipo=e["tipo"], tabla=e["origen"]["tabla"],
                campos=campos, clave_primaria=e.get("clave_primaria"),
                grano=e.get("grano", []),
                ignora_periodo=bool(e.get("ignora_periodo", False)),
            )

        # .get y no [...]: un modelo recien creado en la interfaz tiene entidades
        # y todavia ninguna relacion, y tiene que poder guardarse asi.
        self.relaciones: list[Relacion] = [
            Relacion(r["desde"][0], r["desde"][1], r["hasta"][0], r["hasta"][1],
                     r["cardinalidad"], r.get("direccion_filtro", "ambas"),
                     r.get("activa", True))
            for r in crudo.get("relaciones", [])
        ]

        self.metricas: dict[str, Metrica] = {
            m["nombre"]: Metrica(m["nombre"], m["etiqueta"], m.get("entidad"),
                                 m["expresion"], m.get("formato", "numero"),
                                 tuple(m.get("uniones", []) or ()),
                                 bool(m.get("ignora_periodo", False)),
                                 bool(m.get("sin_dato_cero", False)),
                                 m.get("tabla_medidas"),
                                 tuple(m.get("ignora_filtros") or ()))
            for m in crudo.get("metricas", [])
        }

        # Las politicas se guardan crudas: las interpreta la capa de politicas
        # (app/politicas.py), que es la unica que conoce al usuario.
        self.politicas: list[dict] = crudo.get("politicas", [])

        # Grafo no dirigido: entidad -> [(vecina, relacion)]
        # Solo las activas. Una inactiva esta escrita en el modelo —se ve en el
        # lienzo y se puede activar— pero no es un camino: si lo fuera, tener
        # tres fechas contra el calendario haria ambigua cualquier consulta que
        # pase por ahi, que es justo lo que `activa` viene a evitar.
        self.grafo: dict[str, list[tuple[str, Relacion]]] = {n: [] for n in self.entidades}
        for r in self.relaciones:
            if not r.activa:
                continue
            self.grafo[r.entidad_a].append((r.entidad_b, r))
            self.grafo[r.entidad_b].append((r.entidad_a, r))

        # Formulas ya traducidas a SQL, por texto de expresion. Una metrica que
        # referencia a otra recompila la referenciada cada vez, y una consulta
        # con seis metricas encima de la misma base lo haria seis veces.
        self._sql_formula: dict[str, str] = {}
        #: Lo mismo para las compuestas, por nombre: su SQL y de que dependen.
        self._sql_compuesta: dict[str, Compuesta] = {}
        #: Grafos alternos, por juego de uniones pedidas. Ver `grafo_con`.
        self._grafos: dict[tuple[str, ...], dict] = {}
        #: Las tablas de fechas, la primera vez que alguien pregunte. Ver `calendarios`.
        self._calendarios: set[str] | None = None

    def ignora_periodo(self, metrica: Metrica | str) -> bool:
        """
        Si a esta metrica el periodo no la toca: porque ella lo dice, o porque lo
        dice su hecho.

        Las dos y no una: la tabla entera es lo normal —un inventario es una foto
        completa— pero un hecho mixto existe, y ahi la bandera va en la metrica. Se
        resuelve en un solo sitio para que el compilador, las sondas de vacio y el
        diagnostico no puedan contestar cosas distintas a la misma pregunta.
        """
        met = self.metricas[metrica] if isinstance(metrica, str) else metrica
        if met.entidad is None:
            return False                     # una compuesta no lee ninguna tabla
        return met.ignora_periodo or self.entidades[met.entidad].ignora_periodo

    def calendarios(self) -> set[str]:
        """
        Las tablas de fechas del modelo: las dimensiones con alguna columna que
        identifique un periodo.

        Son las que una metrica marcada con `ignora_periodo` deja de mirar. Se
        reconocen por `grano_tiempo` y no por el nombre: es el mismo dato con el
        que el motor ya sabe que columna es «el mes», asi que no hay una segunda
        definicion de calendario que se pueda desincronizar de la primera.

        Solo dimensiones. Un hecho con una fecha marcada —la factura tiene la
        suya— no es un calendario, y tomarlo por uno haria que ignorar el periodo
        se llevara por delante el desglose por hecho.
        """
        if self._calendarios is None:
            self._calendarios = {
                e.nombre for e in self.entidades.values()
                if e.tipo == "dimension"
                and any(c.grano_tiempo for c in e.campos.values())
            }
        return self._calendarios

    # ---------------- metricas ----------------

    def contexto(self, entidad: str) -> Contexto:
        """
        Contra que se resuelve una formula: los campos de su entidad y las demas
        metricas de ESA entidad.

        Solo las de la misma entidad a proposito. Pegar dentro de una metrica de
        ventas la expresion de una que vive en objetivos daria SQL que compila
        —son columnas con nombre distinto— sobre una tabla que no las tiene, y el
        error saldria como «columna inexistente» en vez de decir lo que pasa.

        Las columnas de las DEMAS entidades tambien se pueden nombrar, pero con
        prefijo: `DIM_ORIGEN_VENTA.categoria_canal`. Sin prefijo no, y eso es
        deliberado — dos tablas suelen tener una columna con el mismo nombre, y
        adivinar de cual se hablaba es justo la clase de decision que este motor
        no toma en silencio.
        """
        e = self.entidades[entidad]
        return Contexto(
            campos=set(e.campos),
            metricas={m.nombre: m.expresion for m in self.metricas.values()
                      if m.entidad == entidad},
            entidad=entidad,
            externos={n: set(o.campos) for n, o in self.entidades.items()
                      if n != entidad},
        )

    def contexto_compuesta(self) -> ContextoCompuesta:
        """
        Contra que se resuelve una compuesta: TODAS las metricas del modelo,
        vengan del hecho que vengan. Ese es justamente su motivo de ser.

        Se incluye tambien la que se esta compilando. Quitarla parecia la forma
        barata de impedir que se llamara a si misma, y lo que hacia era romper la
        recursion: al resolver `ida`, `vuelta` ya no encontraba a `ida` y el error
        salia como «no hay ninguna metrica llamada ida» en vez de decir que se
        llaman en circulo. De cortar el ciclo se encarga `_en_curso`, que es lo
        unico que sabe por donde se ha pasado.
        """
        return ContextoCompuesta(
            metricas={m.nombre: (m.expresion if m.compuesta else None)
                      for m in self.metricas.values()},
            ceros=frozenset(m.nombre for m in self.metricas.values()
                            if m.sin_dato_cero),
        )

    def sql_compuesta(self, metrica: Metrica) -> Compuesta:
        """El SQL de una compuesta, de que depende, y que hay que calcular antes."""
        if metrica.nombre not in self._sql_compuesta:
            try:
                self._sql_compuesta[metrica.nombre] = compilar_compuesta(
                    metrica.expresion, self.contexto_compuesta(),
                    (metrica.nombre,))
            except ErrorFormula as e:
                raise ErrorModelo(
                    f"La formula de la metrica compuesta '{metrica.nombre}' no "
                    f"se puede compilar: {e}") from e
        return self._sql_compuesta[metrica.nombre]

    def dependencias_base(self, nombre: str) -> list[str]:
        """
        Las metricas NO compuestas de las que depende, ya aplanadas.

        Son las que hay que calcular de verdad: una compuesta no agrega nada, asi
        que pedirla es pedir estas.
        """
        metrica = self.metricas[nombre]
        if not metrica.compuesta:
            return [nombre]
        return self.sql_compuesta(metrica).dependencias

    def sql_de(self, metrica: Metrica) -> str:
        """La formula de la metrica, ya como SQL de DuckDB."""
        if metrica.expresion not in self._sql_formula:
            try:
                sql = compilar_formula(metrica.expresion,
                                       self.contexto(metrica.entidad))
            except ErrorFormula as e:
                # Se traduce a ErrorModelo para que salga por el mismo camino que
                # una ruta ambigua: es un error de quien definio el modelo, la
                # respuesta es 422 y el texto se le enseña tal cual.
                raise ErrorModelo(
                    f"La formula de la metrica '{metrica.nombre}' no se puede "
                    f"compilar: {e}") from e
            self._sql_formula[metrica.expresion] = sql
        return self._sql_formula[metrica.expresion]

    # ---------------- rutas ----------------

    def relaciones_nombrables(self, entidad: str) -> list[Relacion]:
        """
        Las relaciones INACTIVAS que tocan a esta entidad.

        Son las unicas que una metrica puede pedir: la activa ya se usa sin decir
        nada, y nombrarla no cambiaria nada.
        """
        return [r for r in self.relaciones
                if not r.activa and entidad in (r.entidad_a, r.entidad_b)]

    def grafo_con(self, uniones: tuple[str, ...]) -> dict[str, list[tuple[str, Relacion]]]:
        """
        El grafo como lo ve una metrica que pidio unirse por otras relaciones.

        Un hecho toca el calendario por mas de una fecha mas a menudo de lo que
        parece: el contacto tiene fecha de primera visita, de asignacion y de
        prueba de manejo, y cada indicador cuenta por la suya. Solo UNA puede
        estar activa —si mandaran dos, cada consulta tendria dos caminos igual de
        validos y el total dependeria de cual eligiera el compilador—, asi que las
        demas se dejan dibujadas e inactivas y la metrica dice cual es la suya.

        Activar la pedida no basta: hay que APAGAR la que estaba activa entre ese
        mismo par de entidades. Si no, quedan dos caminos a la vez y el modelo
        vuelve a ser ambiguo justo donde se queria precision.
        """
        if not uniones:
            return self.grafo
        if uniones not in self._grafos:
            pedidas = {r.clave: r for r in self.relaciones if r.clave in uniones}
            pares = {r.par for r in pedidas.values()}
            grafo: dict[str, list[tuple[str, Relacion]]] = {n: [] for n in self.entidades}
            for r in self.relaciones:
                activa = r.clave in pedidas or (r.activa and r.par not in pares)
                if not activa:
                    continue
                grafo[r.entidad_a].append((r.entidad_b, r))
                grafo[r.entidad_b].append((r.entidad_a, r))
            self._grafos[uniones] = grafo
        return self._grafos[uniones]

    def rutas_minimas(self, desde: str, hasta: str, tope: int = 6,
                      atravesar_hechos: bool = False,
                      grafo: dict | None = None) -> list[list[str]]:
        """
        Rutas de longitud minima entre dos entidades.

        `atravesar_hechos` marca la diferencia entre los dos usos del grafo:

          False (agregacion) — una tabla de hechos es un TERMINAL, no un puente.
            Que cat_sucursal y dim_calendario se toquen "a traves de" fact_venta
            no es una ruta: es la definicion de un esquema en estrella. Permitir
            esos saltos genera decenas de ambiguedades falsas.

          True (estados asociativos) — los hechos SI son el puente. Es
            precisamente como se propaga una seleccion de Modelo hasta Estado.
        """
        if desde == hasta:
            return [[desde]]
        g = self.grafo if grafo is None else grafo
        encontradas: list[list[str]] = []
        mejor = tope

        def dfs(actual: str, camino: list[str]):
            nonlocal mejor
            if len(camino) - 1 > mejor:
                return
            for vecina, rel in g[actual]:
                if vecina in camino:
                    continue
                # Para agregar, cada salto debe ir del lado "muchos" al lado
                # "uno". Ir de uno a muchos (p.ej. marca -> vehiculo) expande
                # filas en vez de agrupar: produce un numero sin significado.
                if not atravesar_hechos and rel.cardinalidad == "muchos_a_uno":
                    if not (rel.entidad_a == actual and rel.entidad_b == vecina):
                        continue
                nuevo = camino + [vecina]
                if vecina == hasta:
                    largo = len(nuevo) - 1
                    if largo < mejor:
                        mejor, encontradas[:] = largo, [nuevo]
                    elif largo == mejor:
                        encontradas.append(nuevo)
                elif len(nuevo) - 1 < mejor:
                    # Un hecho intermedio solo se atraviesa si se permite.
                    if not atravesar_hechos and self.entidades[vecina].tipo == "hecho":
                        continue
                    dfs(vecina, nuevo)

        dfs(desde, [desde])
        return encontradas

    def ruta_unica(self, desde: str, hasta: str,
                   grafo: dict | None = None) -> list[str]:
        """Ruta unica para agregar, o error. Nunca elige en silencio."""
        rutas = self.rutas_minimas(desde, hasta, grafo=grafo)
        if not rutas:
            raise SinRuta(desde, hasta)
        if len(rutas) > 1:
            raise RutaAmbigua(desde, hasta, rutas)
        return rutas[0]

    def relacion_entre(self, a: str, b: str,
                       grafo: dict | None = None) -> Relacion:
        for vecina, rel in (self.grafo if grafo is None else grafo)[a]:
            if vecina == b:
                return rel
        raise SinRuta(a, b)

    # ---------------- diagnostico del modelo ----------------

    def diagnosticar(self) -> list[dict[str, Any]]:
        """Problemas que deben verse ANTES de construir un dashboard."""
        problemas: list[dict[str, Any]] = []

        for nombre in self.entidades:
            if not self.grafo[nombre]:
                problemas.append({
                    "tipo": "tabla_huerfana",
                    "gravedad": "advertencia",
                    "entidad": nombre,
                    "mensaje": f"'{nombre}' no tiene ninguna relacion: queda "
                               f"aislada del resto del analisis.",
                })

        # Una dimension con columnas de medida es, casi siempre, un hecho mal
        # marcado. Importa porque el editor de metricas solo ofrece hechos en
        # «Calcula desde»: los objetivos estan ahi, con sus seis columnas de
        # medida, y no se puede escribir una sola metrica sobre ellos. Y no se ve
        # como un error, se ve como que la tabla «no aparece en la lista».
        for nombre, e in self.entidades.items():
            if e.tipo != "dimension":
                continue
            medidas = [c.nombre for c in e.campos.values()
                       if c.rol == "medida_base"]
            if medidas:
                problemas.append({
                    "tipo": "dimension_con_medidas",
                    "gravedad": "critico",
                    "entidad": nombre,
                    "mensaje": f"'{nombre}' esta marcada como dimension pero "
                               f"tiene {len(medidas)} columna(s) de medida "
                               f"({', '.join(sorted(medidas)[:4])}"
                               f"{'…' if len(medidas) > 4 else ''}). Una metrica "
                               f"solo se puede calcular desde un hecho, asi que "
                               f"esas columnas no se pueden sumar: cambiale el "
                               f"tipo a hecho.",
                })

        # Los dos lados de una union tienen que ser del mismo tipo. Comparar un
        # texto con un entero no falla siempre —el motor a veces convierte— y
        # cuando no falla es peor: no casa ninguna fila y la cifra sale vacia o a
        # cero, sin una sola señal de por que.
        for r in self.relaciones:
            a = self.entidades.get(r.entidad_a)
            b = self.entidades.get(r.entidad_b)
            if a is None or b is None:
                continue
            ca, cb = a.campos.get(r.campo_a), b.campos.get(r.campo_b)
            if ca is None or cb is None or ca.tipo == cb.tipo:
                continue
            problemas.append({
                "tipo": "tipos_que_no_casan",
                "gravedad": "critico",
                "entidad": f"{r.entidad_a} → {r.entidad_b}",
                "mensaje": f"La union {r.entidad_a}.{r.campo_a} ({ca.tipo}) con "
                           f"{r.entidad_b}.{r.campo_b} ({cb.tipo}) compara dos "
                           f"tipos distintos. Arreglalo en la transformacion: si "
                           f"no casa ninguna fila, la cifra sale vacia sin "
                           f"avisar.",
            })

        # Una fecha guardada como texto. Se ordena mal —'10/01' antes que
        # '9/12'—, no se puede unir contra un calendario de fechas de verdad, y
        # ninguna comparacion de periodos funciona encima.
        for nombre, e in self.entidades.items():
            for c in e.campos.values():
                if c.tipo == "texto" and "fecha" in c.nombre.lower():
                    problemas.append({
                        "tipo": "fecha_como_texto",
                        "gravedad": "advertencia",
                        "entidad": f"{nombre}.{c.nombre}",
                        "mensaje": f"'{nombre}.{c.nombre}' parece una fecha y "
                                   f"esta guardada como texto. Asi no se puede "
                                   f"unir al calendario ni comparar contra otro "
                                   f"mes, y ordena mal. Conviertela en la "
                                   f"transformacion.",
                    })

        # Solo importa la ambiguedad hecho → dimension: es la unica que puede
        # afectar a una consulta real, porque toda metrica nace en un hecho.
        hechos = [n for n, e in self.entidades.items() if e.tipo == "hecho"]
        dims = [n for n, e in self.entidades.items() if e.tipo == "dimension"]
        for h in hechos:
            for d in dims:
                rutas = self.rutas_minimas(h, d)
                if len(rutas) > 1:
                    problemas.append({
                        "tipo": "ruta_ambigua",
                        "gravedad": "critico",
                        "entidad": f"{h} → {d}",
                        "mensaje": f"Hay {len(rutas)} caminos de igual longitud "
                                   f"de '{h}' a '{d}'; pueden dar cifras "
                                   f"distintas.",
                        "rutas": [" → ".join(r) for r in rutas],
                    })

        # Las inactivas se listan a proposito. No son un error —se marcan para
        # que el modelo tenga un solo camino— pero quien mire el lienzo y vea una
        # linea punteada tiene que poder saber que existe, que esta apagada y que
        # ninguna consulta pasa por ahi.
        for r in self.relaciones:
            if not r.activa:
                problemas.append({
                    "tipo": "relacion_inactiva",
                    "gravedad": "informativo",
                    "entidad": f"{r.entidad_a} ↔ {r.entidad_b}",
                    "mensaje": f"'{r.entidad_a}.{r.campo_a}' → "
                               f"'{r.entidad_b}.{r.campo_b}' esta inactiva: "
                               f"queda escrita en el modelo, pero al agregar no "
                               f"se usa. Manda la relacion activa entre esas dos "
                               f"tablas.",
                })

        # El lado «uno» tiene que ser de verdad uno. Es el aviso mas util del
        # modelo y hasta ahora solo existia en la pantalla: quien abre el YAML a
        # mano, o mira el diagnostico, no se enteraba. No basta con ser la clave
        # primaria —una entidad tiene una sola y suele haber varios
        # identificadores que tampoco se repiten—, asi que vale cualquiera de las
        # dos declaraciones.
        for r in self.relaciones:
            if r.cardinalidad != "muchos_a_uno" or not r.activa:
                continue
            destino = self.entidades.get(r.entidad_b)
            if destino is None:
                continue
            campo = destino.campos.get(r.campo_b)
            if destino.clave_primaria == r.campo_b or (campo and campo.unico):
                continue
            problemas.append({
                "tipo": "uno_sin_garantia",
                "gravedad": "advertencia",
                "entidad": f"{r.entidad_a} → {r.entidad_b}",
                "mensaje": f"'{r.entidad_b}.{r.campo_b}' esta del lado 'uno' de "
                           f"una relacion muchos-a-uno, pero no consta que sea "
                           f"unica: no es la clave primaria de '{r.entidad_b}' "
                           f"ni esta marcada como unica. Si se repitiera, esta "
                           f"union multiplicaria filas y los totales saldrian "
                           f"inflados.",
            })

        for r in self.relaciones:
            if r.cardinalidad == "muchos_a_muchos":
                problemas.append({
                    "tipo": "muchos_a_muchos",
                    "gravedad": "advertencia",
                    "entidad": f"{r.entidad_a} ↔ {r.entidad_b}",
                    "mensaje": f"Relacion muchos-a-muchos entre "
                               f"'{r.entidad_a}.{r.campo_a}' y "
                               f"'{r.entidad_b}.{r.campo_b}': revisa que no "
                               f"duplique filas al agregar.",
                })

        # Las formulas. Una metrica mal escrita no rompe nada hasta que alguien
        # la pone en un tablero, y para entonces el error le sale como «no se
        # pudo consultar» a quien solo estaba mirando una cifra.
        #
        # Se revisa entera y no solo si compila: un campo que no existe o uno
        # suelto fuera de la agregacion SI compilan, y son los dos errores que de
        # verdad se cometen.
        for m in self.metricas.values():
            if m.compuesta:
                fallos = revisar_compuesta(m.expresion,
                                           self.contexto_compuesta(), m.nombre)
            elif m.entidad in self.entidades:
                fallos = revisar_formula(m.expresion, self.contexto(m.entidad))
            else:
                continue                       # ya lo dice revisar_referencias
            for fallo in fallos:
                problemas.append({
                    "tipo": "formula",
                    "gravedad": ("critico" if fallo["gravedad"] == "error"
                                 else "advertencia"),
                    "entidad": (m.nombre if m.compuesta
                                else f"{m.entidad}.{m.nombre}"),
                    "mensaje": f"Metrica '{m.nombre}', linea {fallo['linea']}: "
                               f"{fallo['mensaje']}",
                })

        # Una condicion que nombra la columna de otra tabla necesita camino hasta
        # ella. La formula por si sola no puede saberlo —no conoce las
        # relaciones— asi que sin esto el error saldria la primera vez que
        # alguien pusiera la metrica en un tablero, y le saldria a quien solo
        # estaba mirando una cifra.
        for m in self.metricas.values():
            if m.compuesta or m.entidad not in self.entidades:
                continue
            try:
                sql_m = self.sql_de(m)
            except ErrorModelo:
                continue                       # ya lo dijo la revision de arriba
            grafo_m = self.grafo_con(m.uniones)
            for ent in _entidades_nombradas(sql_m, set(self.entidades)):
                if ent == m.entidad:
                    continue
                try:
                    self.ruta_unica(m.entidad, ent, grafo_m)
                except ErrorModelo as e:
                    problemas.append({
                        "tipo": "condicion_sin_camino",
                        "gravedad": "critico",
                        "entidad": f"{m.entidad}.{m.nombre}",
                        "mensaje": f"La metrica '{m.nombre}' filtra por una "
                                   f"columna de '{ent}', y desde "
                                   f"'{m.entidad}' no se llega bien ahi: {e}",
                    })

        # Lo que hay que arreglar primero, arriba. `.get` con un tope al final
        # para que una gravedad nueva se coloque sola en vez de reventar la
        # pantalla entera de diagnostico.
        orden = {"critico": 0, "advertencia": 1, "informativo": 2}
        return sorted(problemas, key=lambda p: orden.get(p["gravedad"], 9))


# --------------------------------------------------------------------------- #
# Compilador de consultas
# --------------------------------------------------------------------------- #

def _cita(x: str) -> str:
    return '"' + x.replace('"', '""') + '"'


def _calificar(expresion: str, alias: str, campos: set[str],
               dialecto: str = "duckdb",
               alias_entidad: dict[str, str] | None = None) -> str:
    """
    Antepone el alias de tabla a cada columna de una expresion de metrica.

    Se hace sobre el arbol sintactico con SQLGlot, no con reemplazo de texto: un
    reemplazo ingenuo convierte 'monto_bonus_cancel' en 't."monto_bonus"_cancel'
    porque 'monto_bonus' es prefijo suyo. Trabajar sobre el AST tambien es lo que
    despues permite traducir la misma expresion a otro motor sin reescribirla.

    `alias_entidad` traduce los prefijos que escribio quien definio la metrica
    —`DIM_ORIGEN_VENTA.categoria_canal`— al alias con que esa tabla quedo unida.
    Se resuelve ANTES de mirar `campos` y sin caer en el, que es lo que importa:
    `id_origen` existe en el hecho y en la dimension, y sin esto una condicion
    sobre la de la dimension acabaria leyendo la del hecho.
    """
    arbol = sqlglot.parse_one(expresion, read=dialecto)
    mapa = {k.lower(): v for k, v in (alias_entidad or {}).items()}
    for col in arbol.find_all(exp.Column):
        if col.table:
            destino = mapa.get(col.table.lower())
            if destino is not None:
                col.set("table", exp.to_identifier(destino, quoted=False))
            continue
        if col.name in campos:
            col.set("table", exp.to_identifier(alias, quoted=False))
    return arbol.sql(dialect=dialecto, identify=True)


def _entidades_nombradas(sql: str, entidades: set[str],
                         dialecto: str = "duckdb") -> list[str]:
    """
    Las entidades del modelo que la formula nombra con prefijo, en orden estable.

    Es lo que le dice al compilador que tiene que unir esa tabla dentro del CTE
    del hecho aunque el desglose no la pida: una metrica que filtra por el canal
    no puede esperar a que alguien ponga el canal en las filas del tablero.
    """
    por_minuscula = {e.lower(): e for e in entidades}
    salida: list[str] = []
    for col in sqlglot.parse_one(sql, read=dialecto).find_all(exp.Column):
        if not col.table:
            continue
        real = por_minuscula.get(col.table.lower())
        if real is not None and real not in salida:
            salida.append(real)
    return salida


def _calificar_metricas(expresion: str, donde: dict[str, str],
                        dialecto: str = "duckdb") -> str:
    """
    En la formula de una compuesta, antepone a cada metrica el CTE que la calculo.

    `DIVIDIR([a], [b])` llega aqui como `"a" / NULLIF("b", 0)`, con `a` y `b`
    puestas como columnas por `compilar_compuesta`. Cada una vive en el CTE de su
    propio hecho, asi que sale `m0."a" / NULLIF(m1."b", 0)` — y ahi esta todo el
    asunto: son dos tablas distintas, ya agregadas cada una a su grano, y por eso
    el cociente no multiplica una por las filas de la otra.
    """
    arbol = sqlglot.parse_one(expresion, read=dialecto)
    for col in arbol.find_all(exp.Column):
        if col.name in donde:
            col.set("table", exp.to_identifier(donde[col.name], quoted=False))
    return arbol.sql(dialect=dialecto, identify=True)


def _indice_de_mes(columna: str, tipo: str) -> tuple[str, str]:
    """
    `(indice de mes, año)` a partir de la columna de periodo del desglose.

    El indice es un numero que crece de uno en uno por mes y no se reinicia en
    enero —`2026*12 + 3`—, que es lo que hace que «tres meses atras» cruce el
    cambio de año sin un caso especial. Es tambien lo que permite usar `RANGE` en
    la ventana: como el marco compara VALORES, un mes que falta sale vacio en vez
    de correr la cuenta una posicion.

    Se aceptan las dos formas en que suele venir un mes: una fecha, y el entero
    `202601`, que es como lo trae casi cualquier calendario heredado.
    """
    if tipo == "fecha":
        return (f"(YEAR({columna}) * 12 + MONTH({columna}))", f"YEAR({columna})")
    # `202601` -> año 2026, mes 1. `//` y no `/`: en DuckDB la barra sencilla es
    # division REAL, asi que `201601 / 100` da 2016.01 y el indice sale con
    # decimales — entonces `RANGE 1 PRECEDING` no encuentra nunca el mes de antes
    # y cada mes queda ademas en su propio año. Sale todo vacio, sin error.
    return (f"((CAST({columna} AS BIGINT) // 100) * 12 + "
            f"(CAST({columna} AS BIGINT) % 100))",
            f"(CAST({columna} AS BIGINT) // 100)")


def _resolver_ventanas(expresion: str, periodo: str, anio: str,
                       otras_dims: list[str], dialecto: str = "duckdb") -> str:
    """
    Rellena las ventanas de tiempo: por que se ordenan y dentro de que grupo.

    La formula llega con `__periodo__` y `__anio__` de relleno porque quien la
    escribio no sabe —ni tiene por que— por que columna se va a desglosar la
    consulta. El `PARTITION BY` de las demas dimensiones es lo que hace que el
    mes anterior de una sucursal sea el mes anterior DE ESA SUCURSAL, y no la
    fila que le tocara al lado.
    """
    arbol = sqlglot.parse_one(expresion, read=dialecto)
    marcas = {COL_PERIODO: periodo, COL_ANIO: anio}

    for ventana in arbol.find_all(exp.Window):
        previas = list(ventana.args.get("partition_by") or [])
        ventana.set("partition_by",
                    [sqlglot.parse_one(d, read=dialecto) for d in otras_dims]
                    + previas)
    for col in arbol.find_all(exp.Column):
        if col.name in marcas and not col.table:
            col.replace(sqlglot.parse_one(marcas[col.name], read=dialecto))
    return arbol.sql(dialect=dialecto, identify=True)


def _abarca_varios_meses(sql: str, dialecto: str = "duckdb") -> bool:
    """
    Si alguna ventana suma mas de un mes.

    `MESANTERIOR` es `RANGE BETWEEN 1 PRECEDING AND 1 PRECEDING`: un mes suelto,
    y sumar un solo valor no cambia nada. El acumulado del año y el promedio de
    tres meses si suman varios, y ahi la cifra tiene que poder sumarse.
    """
    for ventana in sqlglot.parse_one(sql, read=dialecto).find_all(exp.Window):
        spec = ventana.args.get("spec")
        if spec is None:
            continue
        inicio, fin = spec.args.get("start"), spec.args.get("end")
        if str(inicio).upper() == "UNBOUNDED" or str(inicio) != str(fin):
            return True
    return False


def _en_ventanas_anchas(sql: str, dialecto: str = "duckdb") -> set[str]:
    """
    Las metricas que quedan DENTRO de una ventana que abarca mas de un mes.

    Hace falta para no exigir de mas. La revision de «esto no se puede sumar por
    meses» valia para todas las dependencias de la formula en cuanto una sola
    ventana era ancha, y eso rechaza cosas correctas: en

        SI(ESVACIO([Objetivo del mes]), PROMEDIOMESES([Utilidad media], 3),
           [Objetivo del mes])

    lo unico que se suma en tres meses es la utilidad media. El objetivo del mes se
    lee del propio mes —esta en la condicion, fuera de la ventana— asi que si es un
    promedio no importa, y aun asi la formula entera quedaba rechazada.
    """
    dentro: set[str] = set()
    for ventana in sqlglot.parse_one(sql, read=dialecto).find_all(exp.Window):
        spec = ventana.args.get("spec")
        if spec is None:
            continue
        inicio, fin = spec.args.get("start"), spec.args.get("end")
        if str(inicio).upper() != "UNBOUNDED" and str(inicio) == str(fin):
            continue                      # un mes suelto: sumar uno no cambia nada
        dentro.update(c.name for c in ventana.find_all(exp.Column))
    return dentro


def _es_aditiva(sql: str, dialecto: str = "duckdb") -> bool:
    """
    Si sumar los valores de varios meses da el valor del conjunto.

    Una suma si; un conteo de valores distintos no —el mismo cliente en enero y
    en febrero es UN cliente, no dos— y un promedio tampoco. Importa solo para
    las ventanas que abarcan mas de un mes: `MESANTERIOR` mira un mes suelto, y
    sumar un solo valor es ese valor.
    """
    arbol = sqlglot.parse_one(sql, read=dialecto)
    agregados = list(arbol.find_all(exp.AggFunc))
    if not agregados:
        return False
    for a in agregados:
        if isinstance(a, exp.Sum):
            continue
        if isinstance(a, exp.Count) and a.find(exp.Distinct) is None:
            continue
        return False
    return True


@dataclass
class Consulta:
    """Peticion en terminos del modelo, no en SQL."""
    dimensiones: list[str]                       # "entidad.campo"
    metricas: list[str]                          # nombres de metrica
    filtros: list[dict] = dc_field(default_factory=list)
    rutas_elegidas: dict[str, str] = dc_field(default_factory=dict)
    limite: int = 5000
    #: Sacar tambien las filas del desglose que no tienen ninguna cifra.
    #:
    #: Por omision las filas salen de las CIFRAS: sin cifras no hay filas, y en vez de
    #: una tabla vacia el widget dice por que. Eso esta bien para explorar, pero no
    #: para un informe de una sucursal fija: ahi un renglon en cero es la respuesta, y
    #: un recuadro explicando que no hay datos es un hueco en la hoja.
    #:
    #: Con esto los valores del desglose salen de sus propias tablas —pasando por los
    #: mismos filtros y las mismas politicas por fila, que es lo que impide que un
    #: widget sin datos revele los nombres que alguien no puede ver— y las cifras se
    #: le pegan por la izquierda. Es el «mostrar elementos sin datos» de Power BI.
    filas_sin_cifras: bool = False
    #: Por que columna ordenar el resultado, y en que sentido.
    #:
    #: Importa porque el `limite` corta DESPUES de ordenar: sin esto, «las ultimas
    #: cien facturas» no se puede pedir —salen las cien primeras que el motor
    #: encuentre— y ordenar en pantalla la tabla ya recibida solo reordena esas
    #: cien. Es una columna del RESULTADO: una dimension pedida
    #: («entidad.campo») o el nombre de una metrica pedida. Cualquier otra cosa es
    #: un error, no un ORDER BY a ciegas.
    orden: str | None = None
    descendente: bool = False


@dataclass
class ConsultaCompilada:
    """
    SQL mas parametros ligados. Nunca se interpolan valores en el texto: ni los
    filtros del usuario ni los predicados de seguridad por fila.
    """
    sql: str
    parametros: list


class Compilador:
    def __init__(self, modelo: Modelo):
        self.m = modelo

    # -- joins ---------------------------------------------------------------

    def _sql_join(self, ruta: list[str], alias: dict[str, str],
                  grafo: dict | None = None, izquierda: bool = False) -> str:
        partes = []
        for i in range(len(ruta) - 1):
            a, b = ruta[i], ruta[i + 1]
            rel = self.m.relacion_entre(a, b, grafo)
            if rel.entidad_a == a:
                ca, cb = rel.campo_a, rel.campo_b
            else:
                ca, cb = rel.campo_b, rel.campo_a
            partes.append(
                f"{'LEFT JOIN' if izquierda else 'JOIN'} "
                f"{_cita(self.m.entidades[b].tabla)} AS {alias[b]} "
                f"ON {alias[a]}.{_cita(ca)} = {alias[b]}.{_cita(cb)}"
            )
        return "\n  ".join(partes)

    def _plan_alcance(self, ent_base: str, objetivos: list[str],
                      rutas_elegidas: dict[str, str],
                      grafo: dict | None = None,
                      opcionales: set[str] | None = None,
                      ) -> tuple[dict[str, str], list[str]]:
        """
        Alias de tabla y JOINs para alcanzar `objetivos` partiendo de `ent_base`.

        Lo usan la agregacion y la muestra de filas. Comparten esto a proposito:
        las dos tienen que aplicar las mismas politicas de seguridad, y si cada
        una resolviera sus rutas por su cuenta acabarian uniendo por caminos
        distintos — es decir, lo que un usuario puede ver dependeria de por que
        pantalla lo pregunta.

        `opcionales` son las entidades que solo se unen porque una CONDICION de
        una metrica las nombra. Esas van con LEFT JOIN, y no es un detalle: en el
        mismo CTE viven las demas metricas del hecho, y un JOIN normal les
        quitaria de en medio las filas cuya clave no casa —un origen nulo, un
        codigo que no esta en el catalogo— cambiando totales que nadie habia
        pedido filtrar. Con LEFT la condicion sale nula para esas filas, la
        metrica acotada no las cuenta, y el total sigue siendo el total.
        """
        opcionales = opcionales or set()
        necesarias = {ent_base}
        rutas: dict[str, list[str]] = {}
        for ent in objetivos:
            if ent == ent_base:
                rutas[ent] = [ent_base]
                continue
            clave = f"{ent_base}->{ent}"
            if clave in rutas_elegidas:
                ruta = rutas_elegidas[clave].split(" → ")
            else:
                ruta = self.m.ruta_unica(ent_base, ent, grafo)
            rutas[ent] = ruta
            necesarias.update(ruta)

        alias = {e: f"t{i}" for i, e in enumerate(sorted(necesarias))}
        vistos = {ent_base}
        joins: list[str] = []
        for ent, ruta in rutas.items():
            # Si el destino se une solo por una condicion, todos los tramos
            # nuevos de ESE camino van por la izquierda. Basta con que uno fuera
            # normal para que volviera a descartar filas del hecho.
            izquierda = ent in opcionales
            tramo = [ruta[0]]
            for paso in ruta[1:]:
                tramo.append(paso)
                if paso in vistos:
                    continue
                joins.append(self._sql_join(tramo[-2:], alias, grafo, izquierda))
                vistos.add(paso)
        return alias, joins

    def _alcanza(self, desde: str, hasta: str) -> bool:
        """
        Si `hasta` se alcanza desde `desde` SIN atravesar un hecho.

        Es la pregunta que separa «filtrar el catalogo» de «filtrar por lo que hay en
        los hechos»: cat_sucursal llega a cat_region por una relacion suya, y a
        dim_calendario solo pasando por las facturas — y eso ultimo no es un atributo
        de la sucursal, es su actividad.
        """
        if desde == hasta:
            return True
        try:
            return bool(self.m.rutas_minimas(desde, hasta))
        except ErrorModelo:                      # pragma: no cover
            return False

    def sondas_de_vacio(self, c: Consulta, predicados: list | None = None,
                        ) -> list[dict]:
        """
        Con que consultas se averigua POR QUE una consulta no devolvio ni una fila.

        Vacio se ve igual en pantalla venga de donde venga, y viene de sitios muy
        distintos: la tabla no se ha cargado, la union no encuentra pareja —un codigo
        que en un lado es texto con ceros delante y en el otro un entero—, una
        politica tapa todo, o los filtros no dejan nada. Las cuatro se arreglan en
        cuatro sitios distintos, asi que «Sin datos» a secas manda a buscar a ciegas.

        Se devuelve el plan, no el resultado: aqui no se ejecuta nada. Por cada hecho
        del que sale una cifra, tres conteos —la tabla sola, unida al desglose sin
        filtros, y lo mismo con las politicas puestas— y con quien se une, para poder
        nombrarlo.
        """
        predicados = predicados or []
        dims = [tuple(d.split(".")) for d in c.dimensiones]
        sondas: list[dict] = []
        vistas: set[str] = set()
        for nombre in c.metricas:
            met = self.m.metricas.get(nombre)
            if met is None:
                continue
            bases = ([self.m.metricas[b] for b in self.m.dependencias_base(nombre)]
                     if met.compuesta else [met])
            for base in bases:
                if base.entidad is None or base.entidad in vistas:
                    continue
                vistas.add(base.entidad)
                ent = self.m.entidades[base.entidad]
                # Una metrica a la que el periodo no la toca no se une al
                # calendario, y sondearla como si lo hiciera fallaria por falta de
                # ruta justo cuando se esta averiguando por que no hay filas.
                dims_base = ([d for d in dims if d[0] not in self.m.calendarios()]
                             if self.m.ignora_periodo(base) else dims)
                cuerpo, _ = self._cte_metrica(
                    base.entidad, [base], dims_base, [], c.rutas_elegidas)
                con_pol, params_pol = self._cte_metrica(
                    base.entidad, [base], dims_base, [], c.rutas_elegidas,
                    predicados)
                sondas.append({
                    "entidad": base.entidad,
                    "metrica": base.etiqueta,
                    # Con quien se une para llegar al desglose, en palabras: es el
                    # dato con el que se revisa una union que no casa.
                    "uniones": self._uniones_legibles(base, dims, c.rutas_elegidas),
                    "sola": (f"SELECT COUNT(*) FROM {_cita(ent.tabla)}", []),
                    "unida": (f"SELECT COUNT(*) FROM (\n{cuerpo}\n)", []),
                    "permitida": (f"SELECT COUNT(*) FROM (\n{con_pol}\n)",
                                  params_pol),
                })
        return sondas

    def _uniones_legibles(self, met: Metrica, dims: list[tuple[str, str]],
                          rutas_elegidas: dict[str, str]) -> list[str]:
        """Las uniones que atraviesa esta metrica, escritas para leer."""
        if met.entidad is None:
            return []
        grafo = self.m.grafo_con(met.uniones)
        fuera: list[str] = []
        salta = self.m.calendarios() if self.m.ignora_periodo(met) else set()
        for destino in {e for e, _ in dims} - {met.entidad} - salta:
            clave = f"{met.entidad}->{destino}"
            try:
                ruta = (rutas_elegidas[clave].split(" → ") if clave in rutas_elegidas
                        else self.m.ruta_unica(met.entidad, destino, grafo))
            except ErrorModelo:
                continue
            for a, b in zip(ruta, ruta[1:]):
                rel = self.m.relacion_entre(a, b, grafo)
                ca, cb = ((rel.campo_a, rel.campo_b) if rel.entidad_a == a
                          else (rel.campo_b, rel.campo_a))
                texto = f"{a}.{ca} → {b}.{cb}"
                if texto not in fuera:
                    fuera.append(texto)
        return fuera

    def compilar_grano(self, entidad: str) -> ConsultaCompilada:
        """
        Cuenta filas y combinaciones distintas del grano declarado.

        El grano es una AFIRMACION: «estas columnas juntas identifican una fila».
        Hasta ahora se guardaba y nadie la comprobaba, asi que una tabla de
        objetivos con el mes cargado dos veces duplicaba el objetivo en silencio y
        el porcentaje de logro salia a la mitad. Comparar el conteo con el de
        combinaciones distintas lo dice en una consulta.

        No pasa por politicas a proposito: es una revision del MODELO, no una
        consulta de datos, y filtrar filas cambiaria justo lo que se esta
        contando. Solo devuelve dos numeros, ninguna fila.
        """
        e = self.m.entidades[entidad]
        if not e.grano:
            raise ErrorModelo(
                f"'{entidad}' no declara grano, asi que no hay nada que "
                f"comprobar. El grano son las columnas que juntas identifican "
                f"una fila.")
        faltan = [c for c in e.grano if c not in e.campos]
        if faltan:
            raise ErrorModelo(
                f"El grano de '{entidad}' menciona {', '.join(faltan)}, que no "
                f"es campo suyo.")
        cols = ", ".join(_cita(c) for c in e.grano)
        return ConsultaCompilada(
            f"SELECT COUNT(*) AS filas, "
            f"COUNT(DISTINCT ({cols})) AS combinaciones\n"
            f"FROM {_cita(e.tabla)}", [])

    def compilar_muestra(self, entidad: str, limite: int,
                         predicados: list | None = None,
                         filtros: list[dict] | None = None,
                         orden: str | None = None,
                         descendente: bool = False) -> ConsultaCompilada:
        """
        Unas filas de una entidad, tal como estan en su tabla, sin agregar nada.

        Contesta «¿que hay aqui dentro?», que es la pregunta previa a escribir la
        primera metrica: sin ver una fila no se sabe si `Fecha_Factura` trae
        fechas o trae texto, ni si `Tipo_Venta` dice 'Contado' o 'CONTADO'.

        Pasa por la seguridad por fila igual que cualquier otra lectura. Una
        muestra sin filtrar seria la puerta trasera perfecta: justo las filas que
        las politicas tapan en el resto de la aplicacion, servidas en una tabla.
        """
        if entidad not in self.m.entidades:
            raise ErrorModelo(f"La entidad '{entidad}' no esta en el modelo.")
        ent = self.m.entidades[entidad]
        predicados = predicados or []

        alias, joins = self._plan_alcance(entidad, [p.entidad for p in predicados], {})
        base = alias[entidad]

        where: list[str] = []
        params: list = []
        for p in predicados:
            campos_prot = set(self.m.entidades[p.entidad].campos)
            where.append(_calificar(p.sql, alias[p.entidad], campos_prot))
            params.extend(p.parametros)

        columnas = [c.nombre for c in ent.campos.values() if c.visible]

        # Los filtros de quien mira, ademas de los de seguridad. Van al servidor y
        # no a la tabla ya recibida porque el LIMITE corta despues: filtrar las
        # quinientas filas que llegaron es filtrar la muestra, no los datos, y de
        # las dos cosas la pantalla se ve igual.
        for f in (filtros or []):
            campo = str(f.get("campo", ""))
            duena, _, col = campo.partition(".")
            if duena != entidad or col not in columnas:
                raise ErrorModelo(
                    f"No se puede filtrar por '{campo}': no es una columna visible "
                    f"de '{entidad}'.")
        mios, params_mios = self._predicados_sql(
            filtros or [], f"{base}.", por_columna=True)
        where.extend(mios)
        params.extend(params_mios)

        # DISTINCT solo si una politica obligo a unir otra tabla: ese JOIN puede
        # multiplicar filas, y una muestra con la misma fila repetida seis veces
        # por culpa de un permiso no se parece a los datos que describe.
        sel = ", ".join(f"{base}.{_cita(c)} AS {_cita(c)}" for c in columnas)
        sql = (f"SELECT {'DISTINCT ' if joins else ''}{sel}"
               f"\nFROM {_cita(ent.tabla)} AS {base}")
        if joins:
            sql += "\n  " + "\n  ".join(joins)
        if where:
            sql += "\nWHERE " + " AND ".join(where)
        if orden:
            # Por posicion, igual que en la agregada: ni un identificador del
            # usuario dentro del SQL, ni un ORDER BY que el motor tenga que
            # resolver entre la columna de salida y la de la tabla.
            col = orden.split(".", 1)[1] if orden.startswith(f"{entidad}.") else orden
            if col not in columnas:
                raise ErrorModelo(
                    f"No se puede ordenar por '{orden}': no es una columna visible "
                    f"de '{entidad}'.")
            sql += (f"\nORDER BY {columnas.index(col) + 1}"
                    f" {'DESC' if descendente else 'ASC'} NULLS LAST")
        sql += f"\nLIMIT {int(limite)}"
        return ConsultaCompilada(sql, params)

    def _cte_metrica(self, ent_metrica: str, metricas: list[Metrica],
                     dims: list[tuple[str, str]], filtros: list[dict],
                     rutas_elegidas: dict[str, str],
                     predicados: list | None = None) -> tuple[str, list]:
        """
        CTE que agrega las metricas de UNA entidad a su propio grano, ya
        desglosadas por las dimensiones pedidas. Aqui es donde se evita el fan
        trap: la agregacion ocurre antes de tocar cualquier otra tabla de hechos.

        `predicados` son las reglas de seguridad por fila ya resueltas para el
        usuario. Si una regla protege una entidad que esta consulta no habria
        unido, se une a la fuerza: la regla se aplica siempre, no solo cuando la
        dimension aparece en el desglose.

        Lo mismo con los filtros del usuario, y por una razon mas fuerte: un
        filtro que no se puede aplicar tiene que hacer FALLAR la consulta, no
        colarse ignorado. Un tablero que filtra por marca y devuelve el total sin
        filtrar es peor que uno que no filtra: nadie lo nota.
        """
        predicados = predicados or []

        # Una columna de OTRO hecho que este hecho tambien tiene (mismo nombre y
        # tipo) se lee de aqui. Es la misma columna repetida en cada hecho —el
        # segmento, el modelo, la serie—: desglosar las ventas y el trafico por
        # segmento es desglosar cada uno por SU segmento. Ir a buscarla al otro hecho
        # obligaria a unir hecho con hecho, que nunca da una cifra correcta (cada
        # venta repetida por cada visita) y casi siempre ni siquiera tiene un solo
        # camino. Asi lo hace Qlik, donde un campo es el mismo en toda tabla que lo
        # tenga. La columna de salida conserva su nombre: es por la que se alinean
        # despues las cifras de los distintos hechos.
        propios = self.m.entidades[ent_metrica].campos

        def de_donde(e: str, c: str) -> str:
            otro = self.m.entidades.get(e)
            if (e != ent_metrica and otro is not None and otro.tipo == "hecho"
                    and c in propios and c in otro.campos
                    and propios[c].tipo == otro.campos[c].tipo):
                return ent_metrica
            return e

        lee = [(de_donde(e, c), c, e) for e, c in dims]
        filtros = [dict(f, campo="{}.{}".format(
                       de_donde(*str(f["campo"]).split(".", 1)),
                       str(f["campo"]).split(".", 1)[1]))
                   if "." in str(f["campo"]) else f
                   for f in filtros]

        # Entidades a alcanzar: las de las dimensiones pedidas, MAS las de los
        # filtros, MAS las protegidas por una politica que aplique a este usuario.
        objetivos = []
        for e, _c, _o in lee:
            if e not in objetivos:
                objetivos.append(e)
        for f in filtros:
            ent_filtro = str(f["campo"]).split(".")[0]
            if ent_filtro not in objetivos:
                objetivos.append(ent_filtro)
        for p in predicados:
            if p.entidad not in objetivos:
                objetivos.append(p.entidad)

        # Y las que nombra la propia formula. `CALCULAR(SUMA(Unidades),
        # DIM_ORIGEN_VENTA.categoria_canal = 'Digital')` necesita esa dimension
        # unida aqui dentro, donde ocurre la agregacion: acotar por ella despues
        # ya no puede, porque para entonces el hecho esta sumado.
        sql_metricas = {met.nombre: self.m.sql_de(met) for met in metricas}
        opcionales: set[str] = set()
        for sql_met in sql_metricas.values():
            for ent in _entidades_nombradas(sql_met, set(self.m.entidades)):
                if ent == ent_metrica or ent in objetivos:
                    continue
                objetivos.append(ent)
                opcionales.add(ent)

        # Todas las metricas de este CTE comparten uniones: `compilar` las agrupa
        # por eso, precisamente para poder unir aqui de una sola forma. Sin ninguna
        # metrica esto no agrega nada: son los VALORES del desglose que sobreviven a
        # los filtros y a las politicas, que es de donde salen las filas de una tabla
        # que quiere mostrar tambien lo que no tiene cifras.
        grafo = self.m.grafo_con(metricas[0].uniones if metricas else ())
        alias, joins = self._plan_alcance(ent_metrica, objetivos, rutas_elegidas,
                                          grafo, opcionales)

        sel_dims = [
            f"{alias[e]}.{_cita(c)} AS {_cita(f'{o}.{c}')}" for e, c, o in lee
        ]
        campos_ent = set(self.m.entidades[ent_metrica].campos)

        def cuerpo(met: Metrica) -> str:
            return _calificar(sql_metricas[met.nombre], alias[ent_metrica],
                              campos_ent, alias_entidad=alias)

        sel_mets = [f"{cuerpo(met)} AS {_cita(met.nombre)}" for met in metricas]

        where: list[str] = []
        params: list = []

        # Filtros del usuario — siempre ligados como parametros.
        for f in filtros:
            ent, campo = f["campo"].split(".")
            if ent not in alias:
                # No deberia pasar: la entidad del filtro se agrego a los
                # objetivos del join. Si pasa, es que no habia ruta, y callarlo
                # devolveria una cifra sin filtrar con toda la pinta de estar
                # filtrada.
                raise SinRuta(ent_metrica, ent)
            op = str(f["op"]).upper()
            if op not in {"=", "!=", ">", ">=", "<", "<=", "LIKE", "ILIKE", "IN"}:
                raise ErrorModelo(f"Operador no soportado: {f['op']}")
            if op == "IN":
                valores = list(f["valor"])
                marcas = ", ".join("?" for _ in valores)
                where.append(f"{alias[ent]}.{_cita(campo)} IN ({marcas})")
                params.extend(valores)
            else:
                where.append(f"{alias[ent]}.{_cita(campo)} {op} ?")
                params.append(f["valor"])

        # Seguridad por fila. El predicado viene escrito en terminos de columnas
        # de la entidad protegida, asi que se califica con su alias.
        for p in predicados:
            campos_prot = set(self.m.entidades[p.entidad].campos)
            where.append(_calificar(p.sql, alias[p.entidad], campos_prot))
            params.extend(p.parametros)

        grupo = [f"{alias[e]}.{_cita(c)}" for e, c, _o in lee]
        sql = (
            f"SELECT\n    " + ",\n    ".join(sel_dims + sel_mets) +
            f"\n  FROM {_cita(self.m.entidades[ent_metrica].tabla)} AS {alias[ent_metrica]}"
        )
        if joins:
            sql += "\n  " + "\n  ".join(joins)
        if where:
            sql += "\n  WHERE " + " AND ".join(where)
        if grupo:
            sql += "\n  GROUP BY " + ", ".join(grupo)
        return sql, params

    def _con_tiempo(self, nombre: str, sql: str, deps: list[str],
                    dims: list[tuple[str, str]], prefijo: str = "e.") -> str:
        """
        Resuelve las ventanas de tiempo de una compuesta contra ESTE desglose.

        Una metrica de tiempo no significa nada sin una columna de periodo en el
        desglose: «el mes anterior» de un total sin meses no existe. Se exige, y
        se dice cual falta — devolver el total repetido seria dar un numero que
        parece una comparacion.
        """
        periodos = [(e, col) for e, col in dims
                    if self.m.entidades[e].campos[col].grano_tiempo == "mes"]
        if len(periodos) != 1:
            candidatas = [f"{e.nombre}.{c.nombre}"
                          for e in self.m.entidades.values()
                          for c in e.campos.values()
                          if c.grano_tiempo == "mes"]
            if not periodos:
                raise ErrorModelo(
                    f"La metrica '{nombre}' compara contra otro mes, asi que el "
                    f"desglose tiene que llevar una columna de meses. "
                    + (f"Agrega {' o '.join(candidatas)}." if candidatas else
                       "Ninguna columna del modelo esta marcada como mes: "
                       "marca la del calendario con grano de tiempo «mes»."))
            raise ErrorModelo(
                f"La metrica '{nombre}' compara contra otro mes y el desglose "
                f"lleva {len(periodos)} columnas de meses "
                f"({', '.join(f'{e}.{col}' for e, col in periodos)}). "
                f"Deja una sola: con dos no se sabe cual manda.")

        ent, col = periodos[0]
        columna = f"{prefijo}{_cita(f'{ent}.{col}')}"
        periodo, anio = _indice_de_mes(
            columna, self.m.entidades[ent].campos[col].tipo)
        # Las columnas del calendario que salen del mes —el nombre del mes, el
        # año, el trimestre— no parten la ventana: el mes anterior de «Diciembre»
        # es noviembre, no el diciembre del año pasado.
        otras = [f"{prefijo}{_cita(f'{e2}.{c2}')}" for e2, c2 in dims
                 if (e2, c2) != (ent, col)
                 and not self._sale_del_mes(e2, c2, (ent, col))]

        # Sumar varios meses solo vale si la cifra se puede sumar. El caso que
        # importa es un conteo de clientes distintos: el mismo cliente en enero y
        # en febrero es UNO, y el acumulado del año lo contaria dos veces.
        if _abarca_varios_meses(sql):
            # Solo las que estan DENTRO de la ventana ancha. Una dependencia que se
            # lee del propio mes —la de una condicion, por ejemplo— no se suma en
            # tres meses, asi que da igual que sea un promedio.
            anchas = _en_ventanas_anchas(sql)
            for d in deps:
                met = self.m.metricas[d]
                if d not in anchas:
                    continue
                if met.compuesta or _es_aditiva(self.m.sql_de(met)):
                    continue
                raise ErrorModelo(
                    f"'{nombre}' suma varios meses de '{d}', y '{d}' no se puede "
                    f"sumar asi: cuenta valores distintos o promedia, y el mismo "
                    f"valor en dos meses no son dos. Compara contra un solo mes "
                    f"(MESANTERIOR, MISMOMESANIOANTERIOR) o calcula el acumulado "
                    f"desde una metrica que sume.")

        return _resolver_ventanas(sql, periodo, anio, otras)

    #: Operadores que se aceptan en un filtro. Uno solo, en un sitio solo.
    OPS = {"=", "!=", ">", ">=", "<", "<=", "LIKE", "ILIKE", "IN"}

    def _predicados_sql(self, filtros: list[dict], prefijo: str,
                        por_columna: bool = False) -> tuple[list[str], list]:
        """
        Los filtros escritos contra columnas ya calculadas —`"ent.col"`—, no contra
        las tablas. Sirve para volver a aplicarlos una capa mas arriba.

        Con `por_columna` se escriben contra la tabla de origen, usando el nombre
        pelado de la columna: hace falta para volver a aplicarlos sobre el
        calendario, que ahi todavia no ha pasado por ningun CTE.
        """
        donde: list[str] = []
        params: list = []
        for f in filtros:
            campo = str(f["campo"])
            col = f"{prefijo}{_cita(campo.split('.', 1)[1] if por_columna else campo)}"
            op = str(f["op"]).upper()
            if op not in self.OPS:
                raise ErrorModelo(f"Operador no soportado: {f['op']}")
            if op == "IN":
                valores = list(f["valor"])
                donde.append(f"{col} IN ({', '.join('?' for _ in valores)})")
                params.extend(valores)
            elif op in ("LIKE", "ILIKE"):
                # `ESCAPE` explicito: sin el, un `%` dentro del valor es un
                # comodin y no un por ciento, y peor todavia, `\%` no casa con
                # nada —comprobado— asi que escaparlo a mano no arregla nada.
                donde.append(f"{col} {op} ? ESCAPE '\\'")
                params.append(f["valor"])
            else:
                donde.append(f"{col} {op} ?")
                params.append(f["valor"])
        return donde, params

    def _posicion_del_orden(self, c: "Consulta",
                            columnas: list[str]) -> int | None:
        """
        La columna por la que ordenar, devuelta como POSICION en el SELECT.

        Por posicion y no por nombre porque en la capa final conviven la columna de
        salida y la del CTE de donde salio, con el mismo nombre: un ORDER BY por
        nombre deja en manos del motor cual de las dos, y aqui no hay nada que
        adivinar. De paso, ningun texto del usuario acaba dentro del SQL.

        Se exige que sea una columna PEDIDA. Ordenar por algo que no esta en la
        tabla se puede escribir en SQL, pero el resultado seria un orden que no se
        puede ver ni explicar: la fila de arriba estaria arriba por un motivo
        invisible.
        """
        if not c.orden:
            return None
        if c.orden not in columnas:
            raise ErrorModelo(
                f"No se puede ordenar por '{c.orden}': no es ninguna de las "
                f"columnas de esta consulta. Las que hay son: "
                f"{', '.join(columnas)}.")
        return columnas.index(c.orden) + 1

    @staticmethod
    def _order_by(pos: int | None, c: "Consulta", por_omision: str) -> str:
        """
        El ORDER BY final. Los vacios SIEMPRE al final, suba o baje el resto: es la
        misma regla que sigue la ordenacion en pantalla, y que una tabla ordenara
        distinto segun quien la ordeno seria peor que no poder ordenarla.

        `NULLS LAST` va explicito aunque hoy sea el valor por omision de DuckDB:
        es un ajuste de sesion, y el dia que alguien lo cambie no se tiene que
        mover el orden de los informes.
        """
        if pos is None:
            return por_omision
        return f"{pos} {'DESC' if c.descendente else 'ASC'} NULLS LAST"

    def _sale_del_mes(self, ent: str, col: str, mes: tuple[str, str]) -> bool:
        """
        Si una columna del desglose la determina el mes: otra columna de la misma
        tabla de fechas —el nombre del mes, el año, el trimestre— que no sea de
        dias. Cada mes tiene un solo valor de ella, asi que no es un grupo aparte
        para las comparaciones de tiempo: es otra forma de escribir el mes.
        """
        if ent != mes[0] or col == mes[1]:
            return False
        campo = self.m.entidades[ent].campos.get(col)
        if campo is None:
            return False
        return campo.grano_tiempo != "dia" and campo.tipo != "fecha"

    def _mes_del_contexto(
        self, c: Consulta, dims: list[tuple[str, str]], con_ventana: bool,
    ) -> tuple[tuple[str, str] | None, list[dict], list[dict], list[tuple[str, str]]]:
        """
        De donde sale «el mes actual» cuando la tabla no lleva una columna de meses.

        Una metrica de tiempo necesita meses para poder mirar al de al lado. Si el
        desglose los trae, cada fila es su propio mes y no hay nada que decidir. Si
        no los trae —una tabla de una fila por sucursal, con «Ventas Mes Anterior»
        al lado, que es como se lee un informe de verdad— el mes lo pone el
        **contexto**: se mete la columna de meses en la capa de dentro, escondida,
        donde la ventana si puede calcular, y arriba se deja unicamente el mes que
        manda. Es lo que hace Power BI, donde el periodo sale del filtro de la
        pagina y no de las filas de la tabla.

        Cual manda: el **maximo** de los meses que sobreviven a los filtros. Con un
        mes filtrado, ese; con un año filtrado, su ultimo mes; sin filtro de fecha
        ninguno, el ultimo mes con datos. Los filtros del calendario se levantan de
        la capa de dentro —si no, no habria mes anterior que mirar, igual que
        `TODO()` levanta un filtro en DAX— y se vuelven a aplicar solo para elegir
        el mes.

        Se levanta **todo** el calendario, no solo la columna marcada como mes.
        Filtrar por año y por nombre del mes en dos columnas distintas es lo normal
        en un informe, y son la misma seleccion de periodo escrita de otra forma:
        dejar una dentro deja la capa de dentro con un mes solo, y entonces el mes
        anterior sale vacio. Es la tabla de fechas entera la que se levanta, como en
        DAX.

        Devuelve `(mes escondido, filtros del calendario, filtros para el CTE, dims
        de dentro)`. Con `mes escondido = None` nada cambia respecto de siempre.
        """
        if not con_ventana:
            return None, [], c.filtros, dims

        def grano(e: str, col: str) -> str | None:
            ent = self.m.entidades.get(e)
            campo = ent.campos.get(col) if ent else None
            return campo.grano_tiempo if campo else None

        # Si el desglose ya trae los meses, esto no pinta nada: manda la fila.
        if any(grano(e, col) == "mes" for e, col in dims):
            return None, [], c.filtros, dims

        meses = [(e.nombre, cc.nombre) for e in self.m.entidades.values()
                 for cc in e.campos.values() if cc.grano_tiempo == "mes"]
        # Con ninguna o con varias no se puede elegir por nadie. Se deja seguir para
        # que `_con_tiempo` lo cuente con su mensaje, que ya dice cual falta.
        if len(meses) != 1:
            return None, [], c.filtros, dims

        mes = meses[0]
        # El calendario es la entidad donde vive esa columna: la tabla de fechas.
        cal = self.m.entidades[mes[0]]
        periodo = [f for f in c.filtros
                   if str(f["campo"]).split(".", 1)[0] == mes[0]]
        resto = [f for f in c.filtros if f not in periodo]

        # Un filtro de dias no se puede levantar sin cambiar de que se habla: el
        # periodo pasaria a ser el mes entero, y la cifra de al lado —las unidades,
        # el objetivo— saldria del mes cuando se pidio un dia. Se dice, en vez de
        # devolver el mes con pinta de dia.
        for f in periodo:
            col = str(f["campo"]).split(".", 1)[1]
            campo = cal.campos.get(col)
            if campo is not None and (campo.grano_tiempo == "dia"
                                      or (campo.grano_tiempo is None
                                          and campo.tipo == "fecha")):
                raise ErrorModelo(
                    f"Esta tabla compara contra otro mes y no lleva una columna de "
                    f"meses, asi que el periodo lo pone el filtro — y el filtro de "
                    f"'{mes[0]}.{col}' es de dias. El mes anterior de un dia no "
                    f"existe: filtra por mes o por año, o agrega "
                    f"{mes[0]}.{mes[1]} a la tabla.")

        # Lo unico que baja escondido es el mes. Las columnas de los filtros NO
        # bajan como dimensiones: una que no sea del grano del mes —un dia— partiria
        # las cifras en pedazos mas chicos, y la ventana se calcularia por pedazo.
        # Para elegir el mes se vuelven a aplicar contra el calendario, que es donde
        # esos filtros significan algo.
        dentro = list(dims) + ([mes] if mes not in dims else [])
        return mes, periodo, resto, dentro

    def _cte_periodos(self, cols_cal: list[str], cols_dim: list[str],
                      ctes: list[tuple[str, str, list[str], list[str]]],
                      filtros_periodo: list[dict], filtros_cte: list[dict],
                      params: list) -> str:
        """
        De donde salen los periodos en los que se reparte una cifra sin periodo.

        Una foto —el inventario de hoy— no pertenece a ningun mes, asi que para
        poder salir al lado de una comparacion mensual hay que decidir en que meses
        aparece. Los ponen las metricas que SI viven en el tiempo: si la tabla habla
        de mayo, junio y julio, la foto sale en esos tres. No se sacan del calendario
        entero a proposito — el calendario suele llegar a diciembre, y entonces la
        tabla ganaria cinco meses vacios que nadie pidio.

        Solo cuando ninguna metrica vive en el tiempo se lee el calendario, porque
        entonces no hay nadie mas que lo diga. Ahi si se le aplican los filtros de
        fecha: son la unica cosa que acota esa lista.
        """
        cols = ", ".join(_cita(cd) for cd in cols_cal)
        normales = [n for n, _, _, cols_n in ctes if cols_n == cols_dim]
        if normales:
            cuerpo = "\n  UNION\n  ".join(
                f"SELECT DISTINCT {cols} FROM {n}" for n in normales)
            return f"periodos AS (\n  {cuerpo}\n)"

        entidades = {cd.split(".", 1)[0] for cd in cols_cal}
        if len(entidades) != 1:
            raise ErrorModelo(
                f"Esta tabla desglosa por dos calendarios "
                f"({', '.join(sorted(entidades))}) y ninguna de sus cifras "
                f"depende del periodo, asi que no hay de donde sacar las "
                f"combinaciones de fechas. Deja un calendario, o agrega una "
                f"metrica que si se calcule por mes.")
        ent = entidades.pop()
        tabla = self.m.entidades[ent].tabla
        mios = [f for f in list(filtros_periodo) + list(filtros_cte)
                if str(f["campo"]).split(".", 1)[0] == ent]
        donde, ps = self._predicados_sql(mios, "k.", por_columna=True)
        params.extend(ps)
        sel = ", ".join(f"k.{_cita(cd.split('.', 1)[1])} AS {_cita(cd)}"
                        for cd in cols_cal)
        cuerpo = f"SELECT DISTINCT {sel} FROM {_cita(tabla)} AS k"
        if donde:
            cuerpo += " WHERE " + " AND ".join(donde)
        return f"periodos AS (\n  {cuerpo}\n)"

    def compilar(self, c: Consulta,
                 predicados: list | None = None) -> ConsultaCompilada:
        dims_vistas = [tuple(d.split(".")) for d in c.dimensiones]
        dims = dims_vistas

        # Las compuestas no agregan nada: se calculan al final, sobre las cifras
        # que ya dejo cada hecho. Lo que hay que meter en los CTE son sus
        # dependencias, esten o no pedidas — quien pide «% Logro Unidades» no ha
        # pedido las unidades ni el objetivo, pero sin ellos no hay cociente.
        compuestas: list[Metrica] = []
        pedidas: list[str] = []
        for nombre in c.metricas:
            if nombre not in self.m.metricas:
                raise ErrorModelo(f"La metrica '{nombre}' no existe en el modelo.")
            met = self.m.metricas[nombre]
            if met.compuesta:
                compuestas.append(met)
                pedidas.extend(self.m.dependencias_base(nombre))
            else:
                pedidas.append(nombre)

        # ¿Alguna de las pedidas abre una ventana de tiempo? De eso depende que haga
        # falta bajar los meses a la capa de dentro. Y de que cifras salen esas
        # ventanas, porque «el ultimo mes con datos» significa el ultimo mes con
        # ESAS cifras: un objetivo cargado hasta diciembre no hace que diciembre sea
        # el mes del que hablar cuando lo que se compara son ventas.
        con_ventana = False
        bases_ventana: list[str] = []
        for met in compuestas:
            comp = self.m.sql_compuesta(met)
            if COL_PERIODO in comp.sql or any(
                    COL_PERIODO in i for i in comp.intermedias.values()):
                con_ventana = True
                for d in self.m.dependencias_base(met.nombre):
                    # Una foto no dice cual es el ultimo mes con datos: el
                    # inventario de hoy tiene cifra en todos los meses del
                    # calendario, y si contara, el mes que manda seria el ultimo
                    # del calendario y las ventas de ese mes saldrian en blanco.
                    if d not in bases_ventana and not self.m.ignora_periodo(d):
                        bases_ventana.append(d)

        mes_oculto, filtros_periodo, filtros_cte, dims = self._mes_del_contexto(
            c, dims_vistas, con_ventana)

        # Por entidad Y por uniones, no solo por entidad: dos metricas del mismo
        # hecho que se unen al calendario por fechas distintas —una por la primera
        # visita y otra por la asignacion— no pueden compartir CTE, porque el CTE
        # es justamente donde se decide por donde se une.
        # Y por si ignora el periodo: una foto y un flujo del mismo hecho no pueden
        # compartir CTE, porque el CTE es donde se agrupa por meses y donde se
        # aplica el filtro de fechas — que es justo de lo que la foto se libra.
        cals = self.m.calendarios()
        cols_dim = [f"{e}.{cc}" for e, cc in dims]
        cols_cal = [f"{e}.{cc}" for e, cc in dims if e in cals]
        # Si esta consulta no tiene tiempo por ningun lado, la bandera no cambia
        # nada y no se parte ningun CTE: el SQL sale igual que siempre.
        hay_periodo = bool(cols_cal) or any(
            str(f["campo"]).split(".", 1)[0] in cals for f in filtros_cte)

        por_grupo: dict[tuple[str, tuple[str, ...], bool, tuple[str, ...]], list[Metrica]] = {}
        vistas: set[str] = set()
        for nombre in pedidas:
            if nombre in vistas:
                continue
            vistas.add(nombre)
            met = self.m.metricas[nombre]
            libre = self.m.ignora_periodo(met) and hay_periodo
            # Las que ignoran el filtro de algun campo van en su propio CTE, que es
            # donde se aplican los filtros. Solo cuenta lo que de verdad se ignora:
            # sin filtro sobre ese campo, comparte CTE como cualquier otra.
            sin = tuple(sorted(str(f["campo"]) for f in filtros_cte
                               if met.ignora_filtro(str(f["campo"]))))
            por_grupo.setdefault((met.entidad, met.uniones, libre, sin), []).append(met)

        # Cada CTE recuerda por que columnas de dimension quedo agrupado: las del
        # calendario no estan en los que ignoran el periodo, y de eso depende tanto
        # la espina como por donde se unen despues.
        ctes: list[tuple[str, str, list[str], list[str]]] = []
        parametros: list = []
        for i, ((ent, _u, libre, sin), mets) in enumerate(por_grupo.items()):
            dims_cte = [d for d in dims if not (libre and d[0] in cals)]
            filtros_i = [f for f in filtros_cte
                         if not (libre
                                 and str(f["campo"]).split(".", 1)[0] in cals)
                         and str(f["campo"]) not in sin]
            cuerpo, params = self._cte_metrica(
                ent, mets, dims_cte, filtros_i, c.rutas_elegidas, predicados
            )
            ctes.append((f"m{i}", cuerpo, [m.nombre for m in mets],
                         [f"{e}.{cc}" for e, cc in dims_cte]))
            parametros.extend(params)          # el orden importa: CTE por CTE

        # Los valores del desglose, cuando se piden tambien las filas sin cifras. Uno
        # por entidad —las columnas de una misma tabla salen juntas y no se cruzan
        # consigo mismas— y despues se cruzan entre si. Se piden por el mismo camino
        # que una metrica (`_cte_metrica` sin ninguna): mismas rutas, mismos filtros y
        # mismas politicas. Si cada uno resolviera lo suyo, lo que alguien puede ver
        # dependeria de por que pantalla lo pregunta.
        piezas_dim: list[str] = []
        de_donde: dict[str, str] = {}
        if c.filas_sin_cifras and dims:
            for j, ent in enumerate(dict.fromkeys(e for e, _ in dims)):
                mias = [d for d in dims if d[0] == ent]

                # Un filtro que solo llega a esta tabla ATRAVESANDO un hecho no se
                # aplica aqui, y no es un descuido: «las sucursales de 2099» a traves
                # de las facturas son «las sucursales que facturaron en 2099», que es
                # justo lo contrario de lo que se pidio. Un filtro de fecha no borra
                # sucursales del catalogo. Sin esto la opcion revienta con «no hay
                # relacion» en cuanto la hoja filtra por mes, que es siempre.
                suyos = [f for f in filtros_cte
                         if self._alcanza(ent, str(f["campo"]).split(".", 1)[0])]

                # Con las politicas NO se hace lo mismo: si una protege algo que desde
                # aqui no se alcanza, no se emite la lista —se falla cerrado— porque
                # saltarsela seria publicar los valores que tapa.
                for pr in (predicados or []):
                    if not self._alcanza(ent, pr.entidad):
                        raise ErrorModelo(
                            f"No se pueden mostrar las filas sin cifras de "
                            f"'{ent}': la politica '{pr.politica}' protege "
                            f"'{pr.entidad}', que desde ahi solo se alcanza pasando "
                            f"por un hecho, y la lista de valores saldria sin ese "
                            f"permiso aplicado. Quita esa opcion en este widget.")

                cuerpo_d, params_d = self._cte_metrica(
                    ent, [], mias, suyos, c.rutas_elegidas, predicados)
                piezas_dim.append(f"u{j} AS (\n  {cuerpo_d}\n)")
                for e2, cc2 in mias:
                    de_donde[f"{e2}.{cc2}"] = f"u{j}"
                parametros.extend(params_d)

        # Sin un solo CTE no hay ninguna tabla que leer, y el SQL saldria como
        # `WITH  SELECT … FROM`, que no es SQL. Pasa con una compuesta que no
        # depende de nada —`0.05`, un objetivo escrito a mano— pedida sola: es
        # una constante, y una constante no tiene filas propias. Acompañada de
        # cualquier otra metrica funciona sin mas, porque entonces si hay CTE.
        if not ctes:
            sueltas = ", ".join(c.metricas)
            raise ErrorModelo(
                f"Esta consulta no pide ninguna cifra que salga de una tabla"
                + (f": {sueltas} no depende de ninguna metrica de un hecho. "
                   f"Pidela junto a la cifra con la que se compara."
                   if c.metricas else ". Elige al menos una metrica."))

        # Donde quedo cada metrica base, para poder nombrarla desde fuera.
        donde = {m: n for n, _, ms, _c in ctes for m in ms}

        # Lo que hay que calcular una capa antes: las ventanas de tiempo metidas
        # dentro de otras. Se juntan las de todas las metricas pedidas, porque la
        # capa es una sola para la consulta entera.
        # Se guarda tambien de que depende cada una: la capa de abajo tambien
        # suma meses, asi que le toca la misma revision —no se acumula un conteo
        # de valores distintos— y sin las dependencias esa revision no puede
        # correr.
        intermedias: dict[str, tuple[str, list[str], str]] = {}
        for nombre in c.metricas:
            met = self.m.metricas[nombre]
            if met.compuesta:
                comp = self.m.sql_compuesta(met)
                for marca, sql_i in comp.intermedias.items():
                    intermedias[marca] = (sql_i, comp.dependencias, nombre)

        def expresion(nombre: str, sitio: dict[str, str], prefijo: str) -> str:
            met = self.m.metricas[nombre]
            # `sin_dato_cero` tambien al mostrarla: una celda vacia y un cero se leen
            # distinto, y quien marco la bandera dijo que aqui no hay «no se sabe»,
            # hay cero. Lo de dentro de una compuesta ya lo envolvio el compilador de
            # formulas, en cada sitio donde se lee.
            def cero(sql: str) -> str:
                return f"COALESCE({sql}, 0)" if met.sin_dato_cero else sql
            if not met.compuesta:
                return cero(f"{sitio[nombre]}.{_cita(nombre)}")
            comp = self.m.sql_compuesta(met)
            sql_c = _calificar_metricas(comp.sql, sitio)
            if COL_PERIODO in sql_c:
                sql_c = self._con_tiempo(nombre, sql_c, comp.dependencias, dims,
                                         prefijo)
            return cero(sql_c)

        def columnas_pedidas(sitio: dict[str, str], prefijo: str) -> list[str]:
            """
            Solo lo que se pidio, en el orden en que se pidio.

            Las dependencias que se metieron para poder calcular una compuesta se
            quedan dentro: quien pide el porcentaje de logro pidio una columna, no
            tres.
            """
            # El alias tambien cuando la cifra viene envuelta: una metrica de un
            # hecho se llamaba sola —la columna del CTE ya tiene su nombre— pero
            # `COALESCE(m0."x", 0)` no, y la columna salia llamandose asi en la
            # cabecera y en el Excel.
            return [f"{expresion(n, sitio, prefijo)} AS {_cita(n)}"
                    if (self.m.metricas[n].compuesta
                        or self.m.metricas[n].sin_dato_cero)
                    else expresion(n, sitio, prefijo)
                    for n in c.metricas]

        if not dims:
            # Sin desglose: los CTE tienen una sola fila cada uno. Una metrica con
            # capa intermedia no llega aqui: `_con_tiempo` ya exige una columna de
            # meses en el desglose, y sin desglose no hay ninguna.
            froms = ", ".join(n for n, _, _, _ in ctes)
            partes = ",\n".join(f"{n} AS (\n  {b}\n)" for n, b, _, _ in ctes)
            return ConsultaCompilada(
                f"WITH {partes}\nSELECT "
                + ", ".join(columnas_pedidas(donde, "e.")) +
                f"\nFROM {froms}", parametros
            )

        # Espina dorsal: todas las combinaciones de dimension que aparecen en
        # cualquiera de las metricas. Asi no se pierde un mes con objetivo pero
        # sin venta, ni al contrario.
        # La foto se REPARTE en cada periodo del desglose: cien unidades en el patio
        # son cien en la fila de julio y cien en la de junio, porque la cifra no es
        # de ningun mes. Los periodos salen de las metricas que si viven en el
        # tiempo, que son las que dicen de que meses habla esta consulta.
        libres = [x for x in ctes if len(x[3]) != len(cols_dim)]
        partes_espina: list[str] = []
        params_periodos: list = []
        for n, _, _ms, cols_n in ctes:
            if not libres or cols_n == cols_dim:
                partes_espina.append(
                    f"SELECT " + ", ".join(f"{_cita(cd)}" for cd in cols_dim)
                    + f" FROM {n}")
                continue
            propias = set(cols_n)
            partes_espina.append(
                "SELECT " + ", ".join(
                    f"{'l' if cd in propias else 'c'}.{_cita(cd)} AS {_cita(cd)}"
                    for cd in cols_dim)
                + f" FROM {n} AS l CROSS JOIN periodos AS c")

        # Y las combinaciones del desglose que no tienen ni una cifra. Van a la espina
        # como una rama mas, asi que las que si tienen cifras no se duplican: es un
        # UNION.
        if piezas_dim:
            partes_espina.append(
                "SELECT " + ", ".join(
                    f"{de_donde[cd]}.{_cita(cd)} AS {_cita(cd)}" for cd in cols_dim)
                + " FROM " + ", ".join(sorted(set(de_donde.values()))))

        espina = "\n  UNION\n  ".join(partes_espina)

        # Con el mes escondido, la espina se completa: cada combinacion del desglose
        # en cada mes. Sin esto, una sucursal sin ventas en el mes elegido perdia su
        # fila aunque tuviera mes anterior o acumulado del año —su fila de ese mes
        # no salia de ningun CTE—, y el informe la omitia donde Qlik la muestra con
        # cero en el mes y su acumulado. `__real` dice si la combinacion venia en los
        # datos; las que se agregan aqui solo se quedan si alguna cifra no es cero.
        nombre_mes = f"{mes_oculto[0]}.{mes_oculto[1]}" if mes_oculto else None

        # Una ventana dentro de otra lee la capa de abajo en OTRO mes: el
        # acumulado del año pasado es el acumulado de noviembre de hace un año,
        # leido desde el renglon de ese noviembre. Si ese mes no trajo una sola
        # cifra no hay renglon, y la ventana de arriba sale vacia aunque el
        # acumulado de ese mes exista —es lo que se junto de enero a octubre—.
        # Por eso, con capa intermedia, la espina lleva TODOS los meses del
        # calendario entre el primero y el ultimo con datos. Los renglones que se
        # agregan solo sirven para calcular: no salen en el resultado.
        mes_denso: str | None = None
        if intermedias:
            mes_denso = nombre_mes or next(
                (f"{e}.{cc}" for e, cc in dims
                 if self.m.entidades[e].campos[cc].grano_tiempo == "mes"), None)
            nombre_mes = mes_denso or nombre_mes
        otras = [cd for cd in cols_dim if cd != nombre_mes]
        completar = (bool(mes_oculto) and nombre_mes in cols_dim and bool(otras)
                     ) or bool(mes_denso)
        params_densa: list = []
        if completar:
            lista = ", ".join(_cita(cd) for cd in cols_dim)
            densa = ", ".join(
                (f"p.{_cita(cd)}" if cd == nombre_mes else f"o.{_cita(cd)}")
                for cd in cols_dim)
            if mes_denso:
                ent_m, col_m = mes_denso.split(".", 1)
                # Los filtros de ese calendario que siguen en pie —con el mes a la
                # vista— tambien acotan los meses que se agregan: un mes quitado por
                # filtro no vuelve por la puerta de atras.
                suyos = [f for f in filtros_cte
                         if str(f["campo"]).split(".", 1)[0] == ent_m]
                donde_m, params_densa = self._predicados_sql(
                    suyos, "k.", por_columna=True)
                rango = (f"k.{_cita(col_m)} BETWEEN "
                         f"(SELECT MIN({_cita(mes_denso)}) FROM ({espina}) AS b3) AND "
                         f"(SELECT MAX({_cita(mes_denso)}) FROM ({espina}) AS b4)")
                meses_sql = (
                    f"SELECT DISTINCT k.{_cita(col_m)} AS {_cita(mes_denso)} "
                    f"FROM {_cita(self.m.entidades[ent_m].tabla)} AS k WHERE "
                    + " AND ".join([rango] + donde_m))
            else:
                meses_sql = (f"SELECT DISTINCT {_cita(nombre_mes)} "
                             f"FROM ({espina}) AS b2")
            origen = (f"(SELECT DISTINCT {', '.join(_cita(cd) for cd in otras)} "
                      f"FROM ({espina}) AS b1) AS o CROSS JOIN ({meses_sql}) AS p"
                      if otras else f"({meses_sql}) AS p")
            espina = (
                f"SELECT {lista}, BOOL_OR(r) AS {_cita(COL_REAL)} FROM (\n"
                f"    SELECT {lista}, TRUE AS r FROM ({espina}) AS b\n"
                f"    UNION ALL\n"
                f"    SELECT {densa}, FALSE AS r FROM {origen}\n"
                f"  ) AS t GROUP BY {lista}")

        joins = []
        for n, _, _ms, cols_n in ctes:
            # Se une por las columnas que ESE CTE tiene. La foto no tiene mes, asi
            # que se une solo por la sucursal y su cifra cae en los doce meses.
            cond = " AND ".join(
                f"e.{_cita(cd)} IS NOT DISTINCT FROM {n}.{_cita(cd)}"
                for cd in cols_n
            ) or "TRUE"
            joins.append(f"LEFT JOIN {n} ON {cond}")

        piezas = [f"{n} AS (\n  {b}\n)" for n, b, _, _ in ctes] + piezas_dim
        if libres and cols_cal:
            piezas.append(self._cte_periodos(
                cols_cal, cols_dim, ctes, filtros_periodo, filtros_cte,
                params_periodos))
            parametros = parametros + params_periodos
        # La espina va despues de todos los CTE, y con ella sus parametros.
        parametros = parametros + params_densa
        partes = ",\n".join(piezas)

        if intermedias:
            # Dos capas. Abajo se calcula el acumulado de cada mes; arriba se
            # desplaza doce meses. En una sola no cabe: una ventana no puede ir
            # dentro de otra, y ensanchar el marco no vale porque el ancho
            # dependeria del mes de cada fila.
            sel_capa = (
                [f"e.{_cita(cd)} AS {_cita(cd)}" for cd in cols_dim]
                + ([f"e.{_cita(COL_REAL)} AS {_cita(COL_REAL)}"] if completar else [])
                + [f"{n}.{_cita(m)} AS {_cita(m)}" for n, _, ms, _c in ctes for m in ms]
                + [f"{self._con_tiempo(duena, _calificar_metricas(sql_i, donde), deps, dims)}"
                   f" AS {_cita(k)}"
                   for k, (sql_i, deps, duena) in intermedias.items()]
            )
            arriba = {**{m: "b" for _n, _b, ms, _c in ctes for m in ms},
                      **{k: "b" for k in intermedias}}
            cuerpo_final = (
                f"WITH {partes},\nespina AS (\n  {espina}\n),\n"
                f"capa1 AS (\n  SELECT\n    " + ",\n    ".join(sel_capa) +
                f"\n  FROM espina AS e\n  " + "\n  ".join(joins) + "\n)"
            )
            sel = ([f"b.{_cita(cd)}" for cd in cols_dim]
                   + ([f"b.{_cita(COL_REAL)}"] if completar and mes_oculto else [])
                   + columnas_pedidas(arriba, "b."))
            fuente, alias_f, sitio_final = "capa1 AS b", "b", arriba
        else:
            cuerpo_final = f"WITH {partes},\nespina AS (\n  {espina}\n)"
            sel = ([f"e.{_cita(cd)}" for cd in cols_dim]
                   + ([f"e.{_cita(COL_REAL)}"] if completar and mes_oculto else [])
                   + columnas_pedidas(donde, "e."))
            fuente = "espina AS e\n" + "\n".join(joins)
            alias_f, sitio_final = "e", donde

        # El caso normal: se devuelve el desglose tal cual, ordenado por sus
        # columnas. La espina repite los CTE en su UNION, pero SQL los referencia
        # por nombre: los parametros se ligan una vez, en el orden de los CTE.
        if not mes_oculto:
            # El orden pedido gana sobre el orden por dimensiones, y va aqui —no en
            # pantalla— porque el LIMITE corta despues: «las ultimas cien facturas»
            # no se puede contestar reordenando las cien primeras.
            pos = self._posicion_del_orden(c, cols_dim + list(c.metricas))
            if completar:
                # Los meses que se agregaron para la capa intermedia no se
                # pidieron: la tabla sale con los mismos renglones de siempre. Se
                # quitan UNA capa mas afuera, porque un WHERE junto a las ventanas
                # se aplica antes que ellas, y las dejaria otra vez sin el mes que
                # tenian que leer.
                cuerpo_final += (
                    f",\nvisible AS (\n  SELECT\n    " + ",\n    ".join(
                        sel + [f"{alias_f}.{_cita(COL_REAL)} AS {_cita(COL_REAL)}"])
                    + f"\n  FROM {fuente}\n)")
                sel = [f"v.{_cita(x)}" for x in cols_dim + list(c.metricas)]
                fuente = f"visible AS v\nWHERE v.{_cita(COL_REAL)}"
                alias_f = "v"
            sql = (
                f"{cuerpo_final}\nSELECT\n  " + ",\n  ".join(sel) +
                f"\nFROM {fuente}"
                + f"\nORDER BY " + self._order_by(
                    pos, c,
                    ", ".join(f"{alias_f}.{_cita(cd)}" for cd in cols_dim)) +
                f"\nLIMIT {int(c.limite)}"
            )
            return ConsultaCompilada(sql, parametros)

        # Con el mes escondido hay una capa más: lo de dentro esta calculado mes a
        # mes —hace falta, o no habria mes anterior que mirar— y aqui se deja solo
        # el mes que manda. El maximo de los que sobreviven a los filtros de fecha:
        # con un mes filtrado ese, con un año filtrado su ultimo mes, y sin filtro
        # de fecha el ultimo mes con datos.
        col_mes = _cita(f"{mes_oculto[0]}.{mes_oculto[1]}")
        # Las cifras de las que sale la comparacion, escondidas en el detalle. No
        # las pidio nadie: estan para saber si el mes trae dato de ELLAS. Van CRUDAS,
        # sin el cero de `sin_dato_cero`: si un cero inventado contara como dato, el
        # mes que manda seria siempre el ultimo del calendario. Un mes con
        # objetivo cargado y sin una sola venta no es «el ultimo mes con datos»
        # cuando lo que se compara son ventas — la fila saldria en blanco.
        bases = [b for b in bases_ventana if b in sitio_final]
        col_base = {b: f"{COL_BASE}{b}" for b in bases}
        sel = sel + [f"{sitio_final[b]}.{_cita(b)} AS {_cita(col_base[b])}"
                     for b in bases]
        # Los filtros del calendario se vuelven a aplicar sobre el calendario, no
        # sobre el detalle: ahi estan todas sus columnas —el año, el nombre del mes,
        # el dia— y no solo la que bajo escondida. De ahi salen los meses que la
        # seleccion deja en pie, y de esos manda el ultimo que tenga datos.
        cal = self.m.entidades[mes_oculto[0]]
        donde_cal, params_mes = self._predicados_sql(
            filtros_periodo, "k.", por_columna=True)
        elegibles = (
            f"\n  WHERE d.{col_mes} IN (SELECT k.{_cita(mes_oculto[1])}"
            f" FROM {_cita(cal.tabla)} AS k WHERE " + " AND ".join(donde_cal) + ")"
        ) if donde_cal else ""
        # El ultimo mes CON esas cifras; y si ninguno las tiene, el ultimo que haya,
        # que es mejor que devolver la tabla vacia sin decir por que.
        con_dato = " OR ".join(f"d.{_cita(col_base[b])} IS NOT NULL" for b in bases)
        cual_mes = (f"COALESCE(MAX(CASE WHEN {con_dato} THEN d.{col_mes} END), "
                    f"MAX(d.{col_mes}))") if bases else f"MAX(d.{col_mes})"
        cols_vistas = [f"{e}.{cc}" for e, cc in dims_vistas]
        # Con una columna que sale del mes en el desglose —el nombre del mes, mes
        # a mes a lo ancho— cada fila habla de su propio mes: manda el ultimo de
        # cada «Noviembre», «Diciembre», y no uno solo para toda la tabla.
        por_mes = [f"{e}.{cc}" for e, cc in dims_vistas
                   if self._sale_del_mes(e, cc, mes_oculto)]
        sel_mes = "".join(f", d.{_cita(cd)}" for cd in por_mes)
        agrupa_mes = (" GROUP BY " + ", ".join(f"d.{_cita(cd)}" for cd in por_mes)
                      if por_mes else "")
        une_mes = "".join(f" AND d.{_cita(cd)} IS NOT DISTINCT FROM x.{_cita(cd)}"
                          for cd in por_mes)
        # El mes que se uso viaja en su propia columna. Cuando no lo eligio nadie
        # —sin filtro de fecha— la cifra depende de hasta donde llegan los datos, y
        # eso hay que poder verlo en el informe y no adivinarlo.
        sel_arriba = ([f"d.{_cita(cd)}" for cd in cols_vistas]
                      + [f"d.{col_mes} AS {_cita(COL_MES_USADO)}"]
                      + [f"d.{_cita(n)}" for n in c.metricas])
        # MATERIALIZED: `detalle` se lee dos veces —para elegir el mes y para
        # devolver las filas— y sin esto DuckDB lo calcula dos veces, con todas sus
        # ventanas de tiempo. Medido en un tablero real: de 23 s a la mitad.
        sql = (
            f"{cuerpo_final},\ndetalle AS MATERIALIZED (\n  SELECT\n    "
            + ",\n    ".join(sel) + f"\n  FROM {fuente}\n),\n"
            f"mes_que_manda AS (\n  SELECT {cual_mes} AS mes{sel_mes} FROM detalle AS d"
            + elegibles + agrupa_mes + "\n)\n"
            f"SELECT\n  " + ",\n  ".join(sel_arriba) +
            f"\nFROM detalle AS d"
            f"\nJOIN mes_que_manda AS x ON d.{col_mes} IS NOT DISTINCT FROM x.mes{une_mes}"
            + (f"\nWHERE d.{_cita(COL_REAL)} OR " + " OR ".join(
                f"COALESCE(TRY_CAST(d.{_cita(n)} AS DOUBLE), 0) <> 0"
                for n in c.metricas)
               if completar and c.metricas and not c.filas_sin_cifras else "")
            + ("\nORDER BY " + self._order_by(
                self._posicion_del_orden(
                    c, cols_vistas + [COL_MES_USADO] + list(c.metricas)),
                c, ", ".join(f"d.{_cita(cd)}" for cd in cols_vistas))
               if (cols_vistas or c.orden) else "")
            + f"\nLIMIT {int(c.limite)}"
        )
        # Los parametros de `mes_que_manda` van al final porque su CTE va despues.
        return ConsultaCompilada(sql, parametros + params_mes)


# --------------------------------------------------------------------------- #
# Estados asociativos
# --------------------------------------------------------------------------- #

class MotorAsociativo:
    """
    Calcula los estados verde / blanco / gris claro / gris de Qlik.

      seleccionado : el usuario lo eligio explicitamente
      posible      : sobrevive a las selecciones de OTROS campos
      alternativo  : seria posible, pero hay una seleccion en su propio campo
                     que no lo incluye
      excluido     : no sobrevive a las selecciones de otros campos
    """

    def __init__(self, modelo: Modelo, con):
        self.m = modelo
        self.con = con

    def _valores(self, entidad: str, campo: str,
                 ordenar_por: str | None = None) -> list[Any]:
        """
        Los valores del campo, en el orden en que se van a leer.

        Por su propio valor, salvo que alguien diga por cual otro: «enero, febrero,
        marzo» no es el orden alfabetico, y un filtro de meses ordenado por su nombre
        empieza en abril. Se agrupa y se ordena por el MINIMO de esa otra columna
        —cada nombre de mes aparece en muchas filas— y el valor queda de desempate,
        para que el orden sea siempre el mismo aunque la otra columna repita.

        `ordenar_por` lo manda quien pregunta —un panel de filtros de un tablero— y
        gana sobre lo que diga el modelo: el orden es presentacion, y quien arma la
        hoja tiene que poder decidirlo sin publicar una version del modelo para todos.
        Tiene que ser una columna de ESTA entidad; cualquier otra cosa se ignora, que
        es mas seguro que interpolarla en el SQL.
        """
        ent = self.m.entidades[entidad]
        por = ent.campos[campo].ordenar_por if campo in ent.campos else None
        if ordenar_por:
            por = ordenar_por if ordenar_por in ent.campos else por
        col = _cita(campo)
        if por:
            sql = (f"SELECT {col} FROM {_cita(ent.tabla)} WHERE {col} IS NOT NULL "
                   f"GROUP BY {col} ORDER BY MIN({_cita(por)}), {col}")
        else:
            sql = (f"SELECT DISTINCT {col} FROM {_cita(ent.tabla)} "
                   f"WHERE {col} IS NOT NULL ORDER BY 1")
        return [f[0] for f in self.con.execute(sql).fetchall()]

    def _alcanzables(self, entidad: str, campo: str,
                     selecciones: dict[str, list[Any]]) -> set[Any] | None:
        """
        Valores del campo alcanzables dadas las selecciones. Devuelve None si no
        hay ninguna seleccion relevante (todo es posible).

        A diferencia de la agregacion, aqui la ambiguedad de rutas se resuelve
        por UNION: un valor es alcanzable si lo es por cualquier camino.
        """
        relevantes = {k: v for k, v in selecciones.items()
                      if v and k != f"{entidad}.{campo}"}
        if not relevantes:
            return None

        alcanzables: set[Any] | None = None
        for sel_campo, valores in relevantes.items():
            ent_sel, campo_sel = sel_campo.split(".")
            # atravesar_hechos=True: aqui los hechos SI son el puente. Es como
            # una seleccion de Modelo alcanza a Estado pasando por fact_venta.
            rutas = self.m.rutas_minimas(entidad, ent_sel, atravesar_hechos=True)
            if not rutas:
                raise SinRuta(entidad, ent_sel)

            por_este_campo: set[Any] = set()
            for ruta in rutas:                       # union sobre rutas
                alias = {e: f"t{i}" for i, e in enumerate(ruta)}
                sql = (
                    f"SELECT DISTINCT {alias[entidad]}.{_cita(campo)}\n"
                    f"FROM {_cita(self.m.entidades[entidad].tabla)} AS {alias[entidad]}\n"
                )
                comp = Compilador(self.m)
                if len(ruta) > 1:
                    sql += "  " + comp._sql_join(ruta, alias) + "\n"
                marcas = ", ".join("?" for _ in valores)
                sql += f"WHERE {alias[ent_sel]}.{_cita(campo_sel)} IN ({marcas})"
                filas = self.con.execute(sql, valores).fetchall()
                por_este_campo.update(f[0] for f in filas)

            # Interseccion entre campos distintos: las selecciones se acumulan.
            alcanzables = por_este_campo if alcanzables is None else (alcanzables & por_este_campo)
        return alcanzables

    def estados(self, entidad: str, campo: str,
                selecciones: dict[str, list[Any]],
                ordenar_por: str | None = None) -> dict[str, list[Any]]:
        clave = f"{entidad}.{campo}"
        todos = self._valores(entidad, campo, ordenar_por)
        propias = set(selecciones.get(clave) or [])
        alcanzables = self._alcanzables(entidad, campo, selecciones)
        universo = set(todos) if alcanzables is None else alcanzables

        res: dict[str, list[Any]] = {
            "seleccionado": [], "posible": [], "alternativo": [], "excluido": [],
        }
        for v in todos:
            if v in propias:
                res["seleccionado"].append(v)
            elif v not in universo:
                res["excluido"].append(v)
            elif propias:
                res["alternativo"].append(v)
            else:
                res["posible"].append(v)
        return res
