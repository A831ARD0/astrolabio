# Manual de usuario

Para quien va a usar Astrolabio: traer datos, transformarlos, modelarlos y
publicar tableros. No hace falta saber programar; sí ayuda saber qué significan
tus datos.

Si lo que buscas es instalarlo o mantenerlo, ese es el
[manual técnico](manual-tecnico.md).

**Índice**

1. [Entrar, y qué puede hacer cada quién](#1-entrar-y-qué-puede-hacer-cada-quién)
2. [Conectar a un origen](#2-conectar-a-un-origen)
3. [Traer una tabla: el dataset](#3-traer-una-tabla-el-dataset)
4. [Mantener los datos al día](#4-mantener-los-datos-al-día)
5. [Transformar](#5-transformar)
6. [El modelo: cómo se cruzan las tablas](#6-el-modelo-cómo-se-cruzan-las-tablas)
7. [Tableros](#7-tableros)
8. [Quién ve qué](#8-quién-ve-qué)
9. [Avisos cuando algo falla](#9-avisos-cuando-algo-falla)
10. [Preguntas frecuentes](#10-preguntas-frecuentes)

---

## 1. Entrar, y qué puede hacer cada quién

Hay tres roles. No se eligen por pantalla: los asigna un administrador.

| Rol | Puede |
|---|---|
| **Lector** | Ver los tableros publicados, filtrar y exportar. Solo las filas que le corresponden |
| **Editor** | Todo lo anterior, más conexiones, datos, transformaciones, modelo y tableros |
| **Administrador** | Todo, más usuarios, políticas y auditoría. **Las políticas no le aplican**: siempre ve todo |

Ese último punto importa: un administrador no puede comprobar una política mirando
sus propias pantallas. Para eso está el simulador (§8).

La primera vez, el administrador que se crea al arrancar sale en el registro del
servidor con una contraseña temporal. **Cámbiala al entrar**: no se vuelve a mostrar.

---

## 2. Conectar a un origen

![Pantalla de conexiones](img/conexiones.png)

**Conexiones → + Nueva conexión.** Hay tres tipos:

- **MySQL / MariaDB** — el conector nativo, el más rápido.
- **Archivos** — una carpeta del servidor con CSV, Excel o Parquet. Solo se lee de
  dentro de esa carpeta.
- **ODBC** — el comodín: Pervasive/Actian, SQL Server, Informix, PostgreSQL… Elige
  primero el **origen** y el formulario pide solo lo que ese driver necesita, porque
  cada uno llama distinto a lo mismo.

### Probar y luego guardar, en ese orden

El botón **Guardar** no se enciende hasta que la prueba sale bien, y **cualquier
cambio en la configuración invalida la prueba anterior**. No es una molestia: evita
probar contra un servidor, cambiar el servidor y guardar apoyado en un visto bueno
que ya no vale.

Si un botón está apagado, la línea de al lado dice por qué. Siempre.

### Las contraseñas

Se guardan cifradas y **no vuelven a salir nunca**, ni enmascaradas de forma
reversible.

Para cambiar una —rotar una contraseña, mover el servidor de máquina— está el botón
**Editar** de la conexión. Dos cosas que conviene saber:

- **El campo de contraseña sale en blanco, y en blanco significa "no la toques".**
  No se puede mostrar la guardada, así que se enseña vacía. Solo se cambia si
  escribes una nueva. Cambiar el puerto no te obliga a volver a teclear la
  contraseña.
- **El tipo y, en ODBC, el origen no se cambian.** Serían otra conexión, y los
  datasets que cuelgan de esta dejarían de tener sentido. Para eso, crea una nueva.

Editar prueba antes de guardar, igual que crear: si el cambio no conecta, no se
guarda y la conexión anterior sigue funcionando. Cambiar solo el nombre no necesita
prueba —el nombre es una etiqueta tuya, el servidor de datos no lo ve.

> Antes esto no existía y había que borrar la conexión y volver a crearla, **lo que
> se llevaba por delante todos sus datasets**: su historial, sus horarios y sus
> columnas elegidas.

> **Pide siempre un usuario de solo lectura** para cada origen. Astrolabio nunca
> escribe en tus sistemas, y un usuario con permisos de escritura solo puede
> hacer daño si algo sale mal.

---

## 3. Traer una tabla: el dataset

**Conexiones → Explorar → elige una tabla → Traer una tabla.**

Un *dataset* es una tabla de tu origen ya copiada a Parquet local. Se configura una
vez y a partir de ahí recargarla es un botón.

Lo que se decide al crearlo —y que **también se puede cambiar después**, en el panel
del dataset, bajo «Columnas de carga»:

| Campo | Para qué | Consejo |
|---|---|---|
| **Nombre** | Con el que lo verás después | Sin espacios; es también el nombre del directorio |
| **Columnas** | Cuáles traer | Por defecto **todas**, y eso es lo que conviene dejar salvo que la tabla sea muy ancha |
| **Partir por** | Una columna de fecha | Permite recargar un mes sin tocar los demás |
| **Columna incremental** | Un id o fecha que solo crece | Hace que la segunda carga traiga solo lo nuevo |

### Sobre elegir columnas

La vista de muestra **se vuelve a pedir al origen** con las columnas elegidas, así
que ves exactamente lo que vas a traer. Si dejas todas, se guarda «todas» y no la
lista: así, cuando el origen agregue una columna el mes que viene, llegará sola.

Dos cosas que la pantalla no te deja hacer, porque fallarían de madrugada: dejar
fuera la columna de partición o la incremental, y dejarlo todo fuera.

### La columna de partición tiene que ser una fecha de verdad

Si no lo es, no falla: **es peor**. La carga termina en verde y todas las filas caen
en una partición basura llamada `sin_fecha`, porque la fecha no se pudo interpretar.
A partir de ahí la ventana móvil no recarga nada —borra meses que no existen y le
pide al origen un rango de fechas contra una columna que no lo es— y el dataset se
queda congelado sin una sola señal.

Pasa sobre todo con orígenes antiguos, donde las fechas suelen venir como **enteros
con forma 20260914** o como texto. Ahí no vale con elegir esa columna: hay que
convertirla antes, o partir por otra.

Por eso una carga completa que no consigue fechar **ninguna** fila ahora falla y lo
dice, con el nombre de la columna. En un lote incremental pequeño se deja pasar: que
tres filas traigan la fecha vacía es raro pero posible, y tumbar la carga por eso
sería peor que el problema.

### Qué dice el historial

Cuatro resultados, y cada uno con su color, porque confundirlos cuesta tiempo:

| resultado | qué significa |
|---|---|
| **éxito** | terminó y escribió |
| **corriendo** | sigue trabajando, con las filas que lleva traídas |
| **cancelada** | la paró alguien. No es una avería y no sale en rojo |
| **error** | falló, con el motivo del origen |

Una ejecución **no se queda en «corriendo» para siempre**. Su renglón se confirma
antes de empezar —a propósito: con la transacción abierta durante toda la ingesta,
SQLite deja fuera a cualquier otro escritor, y crear un flujo mientras corría una
extracción daba Error 500— así que un fallo por un camino imprevisto ya no se lo
lleva ningún `rollback`. Cuando eso pasa, el renglón se cierra con el motivo. Y si
el servicio se reinicia a media carga, al arrancar se cierran las que quedaron
abiertas diciendo «Interrumpida: el servicio se reinició mientras corría».

### Mientras la carga corre

Se ve **cuántas filas lleva traídas**, actualizándose cada dos segundos. No hay
porcentaje ni barra: el origen no dice cuántas filas va a devolver sin contarlas
antes —lo que costaría otra consulta entera— y una barra que se inventa el total
miente justo cuando más se la mira.

Y el orden importa, porque es lo que hace que una caída no cueste datos: **primero
se trae todo, y sólo cuando están todas las filas se borra y se escribe.** Si la
conexión con el origen se cae a mitad de la lectura —que es donde se cae— la carga
falla y lo que había en disco sigue intacto. La ventana de riesgo es lo que tarda en
escribir, ya en local y con los datos en la mano.

Por eso mismo **una carga suelta que ya arrancó no se puede cancelar**: cortar a
media escritura es lo único que sí deja el dataset a medias. Un flujo sí se para,
pero entre pasos: la tabla en curso se termina.

### Cuando la fecha no es una fecha

Debajo de «Partir por» se elige **«Cómo guarda la fecha el origen»**:

| lo que trae el origen | qué elegir |
|---|---|
| una fecha de verdad (DATE, DATETIME) | Es una fecha |
| `20260914`, `2026-09-14`, `14/09/2026` (texto) | Texto con formato: `%Y%m%d`, `%Y-%m-%d`, `%d/%m/%Y`… |
| `20260914`, `202609` (número) | Número con formato: `%Y%m%d`, `%Y%m` |
| `46279` (serial de Excel) | Días contados desde una fecha: el número `0` corresponde al `1899-12-30` |
| `739873` (Pervasive, Btrieve, ordinal) | Días contados desde una fecha: el número `719163` corresponde al `1970-01-01` |
| cualquier otra cosa | Expresión propia (avanzado), ver abajo |

**Elegir la forma, en vez de escribir una expresión, hace rápidas las ventanas.**
Con la forma, Astrolabio sabe escribir el rango como lo entiende el origen
(`"Dt Emissao" >= '20260701'`) y le pide solo los meses que va a reemplazar. Con una
expresión propia no puede: trae la tabla entera y recorta después. El resultado es el
mismo, pero dos meses de facturas cuestan lo que diez años. Medido sobre un DMS
Pervasive: la recarga de 5 meses de una tabla de facturas pasó de 517 s a 17 s.

El filtro en el origen funciona cuando comparar los valores equivale a comparar las
fechas: texto o número en orden año-mes-día, y días. Con `%d/%m/%Y` no
(`'01/08/2026'` es menor que `'31/07/2026'` como texto), así que ahí se trae la tabla
y se recorta, igual que con una expresión.

#### Expresión propia

Si la fecha no tiene ninguna de esas formas, se elige «Expresión propia» y se escribe
una expresión que convierte esa columna. Existe porque la lista de formatos raros no
acaba nunca: el mismo `03/04` es marzo o abril según el país, y hay codificaciones
que no son un formato sino una cuenta.

| lo que trae el origen | qué escribir |
|---|---|
| `20260914` (entero) | `try_strptime(CAST("Dt Movim" AS VARCHAR), '%Y%m%d')` |
| `14/09/2026` (texto) | `try_strptime("fecha", '%d/%m/%Y')` |
| `09/14/2026` (texto) | `try_strptime("fecha", '%m/%d/%Y')` |
| `1260914` (siglo aparte) | `try_strptime(CAST("fecha" + 19000000 AS VARCHAR), '%Y%m%d')` |
| `739873` (número de día) | `CASE WHEN CAST("Dt" AS BIGINT) BETWEEN 693596 AND 766645 THEN DATE '1970-01-01' + to_days(CAST("Dt" AS INTEGER) - 719163) END` |
| fecha + hora en dos columnas | `try_strptime(CAST("Dt" AS VARCHAR) \|\| lpad(CAST("Hr" AS VARCHAR), 6, '0'), '%Y%m%d%H%M%S')` |

El **número de día** es el más común en los orígenes antiguos: no es un formato,
es la cuenta de días desde el 1 de enero del año 1 (el 1970-01-01 es el 719163). Ahí
el `CASE` no es adorno — un valor imposible, un `0` o un entero enorme, no daría
vacío sino que **tumbaría la carga entera** con «Date and time not in timestamp
range», y el `try_` de fuera no llega a tiempo porque quien revienta es la suma. El
`BETWEEN` acota a fechas creíbles (1900–2100) y lo que no encaje va a `sin_fecha`.

Las columnas se nombran como en el origen, **entre comillas dobles**. La expresión es
SQL de DuckDB y se evalúa sobre las filas ya traídas, así que puede usar varias
columnas.

**Usa `try_strptime`, no `strptime`.** La diferencia importa: `strptime` lanza un
error con el primer valor vacío o ilegible y tumba la carga entera, mientras que
`try_strptime` deja esa fila vacía y la manda a la partición `sin_fecha`. Un origen
con un 1% de celdas vacías es lo normal, y no es motivo para no cargar el otro 99%.

Al guardar se prueba con **50 filas de verdad** y se dice cuántas dieron fecha, con
dos ejemplos de la conversión: `20260914 → 2026-09-14`. Eso es lo que deja ver de un
vistazo si el formato se interpretó al derecho o al revés. Si no se feche ninguna, no
se guarda.

Una consecuencia que conviene conocer: **con expresión, la ventana móvil y la recarga
por rango no filtran en el origen.** Allí la fecha no es una fecha y el driver
rechaza la comparación —un Pervasive contesta «Error converting to numeric type»—,
así que se lee la tabla entera y el recorte se hace al escribir. Se lee de más, pero
se lee bien. Con una columna de fecha de verdad, el filtro sí viaja al origen.

### Recargar un rango

Reemplaza **meses completos**, no días. El Parquet está partido por año/mes y esa es
la pieza mínima que se puede sustituir, así que pedir «del 15 al 20 de marzo» recarga
**marzo entero**: el rango se estira solo hasta el día 1 y el último día del mes, y
eso es lo que verás en el historial.

No es un detalle cosmético. Antes se borraba por meses pero se volvía a traer por las
fechas exactas, y lo que quedaba entre el día 1 y el inicio del rango no lo reponía
nadie: la carga terminaba en verde y el mes se quedaba con una parte de sus filas.

Las bajas en el origen también se reflejan: los meses que toca el rango quedan igual
que allá, incluso si allá ya no hay filas. Por eso las particiones se calculan del
rango pedido y no de los datos traídos.

### Poner la partición después

Un dataset que ya está cargado puede quedarse sin «Partir por» —al crearlo no se
sabía todavía qué columna era la fecha buena— y entonces **la ventana móvil ni
siquiera aparece**: la ventana reemplaza particiones, así que sin particiones no hay
nada que reemplazar y la sección no se dibuja.

Se arregla en el panel del dataset, en «Columnas de carga»: eliges la columna de
fecha, guardas, y la sección «Ventana móvil» aparece debajo.

Al guardar te dice que hay que **«Recargar completo» una vez**, y hay que hacerlo:
partir cambia la forma de lo que se escribe —carpetas `anio=/mes=` en vez de un
archivo suelto— y los dos formatos no pueden convivir en el mismo sitio. Si
conviven, leer el dataset falla con «Hive partition mismatch» y deja de servir
también para los tableros que lo usan.

La carga completa es **la única que vacía el destino**, y por eso es la única que
puede cambiar el formato. Mientras el disco esté en un formato y la configuración
pida otro, las demás cargas se niegan y explican por qué. Antes no se negaban: el
aviso decía «la siguiente carga será completa» y no lo era —si el dataset tiene
ventana móvil, la ventana gana y esa recarga no vacía nada—, así que escribía el
formato nuevo al lado del viejo y rompía el dataset.

**Si cambias las columnas de un dataset que ya cargó, la siguiente carga será
completa** y reescribirá todo. El archivo en disco tiene las columnas viejas, y
mezclar dos juegos haría que leerlo fallara o —peor— devolviera nulos.

### Cargar no bloquea la pantalla

**Cargar** y **Recargar completo** lanzan la carga y contestan enseguida: puedes
cerrar la ventana, o el navegador. El resultado aparece en el historial de ese
mismo panel, que se actualiza solo mientras corre.

Como los flujos, las cargas **hacen cola**: dos a la vez sobre el mismo origen no
acaban antes. Y **el mismo dataset dos veces a la vez se rechaza** — serían dos
procesos escribiendo los mismos archivos.

### ¿La primera carga trae todo?

Sí. El modo no se elige: sale del estado del dataset.

- Sin carga previa → **completa**.
- Con marca previa e incremental → **incremental** (solo lo nuevo).
- Con ventana móvil → **recarga de particiones** (ver abajo).

---

## 4. Mantener los datos al día

Hay cuatro formas, y sirven para cosas distintas:

| | Cómo | Cuándo |
|---|---|---|
| **A mano** | El botón «Cargar» | Probando, o corrigiendo algo puntual |
| **Horario del dataset** | Un cron por dataset | Una tabla que no depende de nada |
| **Horario del flujo** | Un cron para la cadena completa | **Lo normal.** Es el equivalente de una tarea de Qlik Sense |
| **Ventana móvil** | No es un disparador: es *qué* se recarga | Tablas donde las filas viejas cambian |

### Ventanas móviles

Una carga incremental trae lo **nuevo** y nunca vuelve a mirar lo que **cambió**. Si
una venta de hace tres semanas se corrige o se cancela, su id no cambia y el dato
se queda viejo para siempre.

Una ventana dice «recarga siempre este rango»: `el mes en curso`, `el mes en curso y
el anterior`, `los últimos 2 años`, `solo el día anterior`, `los últimos N días`…

El rango **se calcula cada vez que corre**, con la zona horaria del dataset. La
pantalla te dice qué haría hoy: *«El mes en curso y el anterior: del 2026-07-01 al
2026-08-05. Se recalcula en cada corrida.»*

«Cargar» respeta la ventana; **«Recargar completo» se la salta**.

### Pegar una consulta SQL

**Transformar → Pegar SQL.** Se puede escribir SQL normal contra lo que ya tienes:

```sql
SELECT * FROM SUC_CENTRAL__ventas WHERE anio = 2026
```

El nombre que pongas en el `FROM` se busca entre **lo que existe aquí**: las tablas
del motor, los datasets ya cargados, los resultados de otras transformaciones y las
tablas que llegaron de varias conexiones. No hace falta saber si detrás hay una
tabla o un Parquet particionado.

⚠️ **Tiene que existir aquí, no en la base de la que salieron los datos.** Una tabla
de tu MySQL o de tu Pervasive no se puede nombrar en una consulta hasta que la hayas
traído como dataset. Si el nombre no existe, la pantalla lo dice y sugiere el más
parecido, en vez de dejarte con un error del motor.

Dos botones: **Convertir a pasos** la traduce a la vista visual —y si algo no se
puede representar, dice exactamente qué—, y **Usar como SQL** la deja tal cual.

### Flujos

![Pantalla de flujos](img/flujos.png)

Un flujo es «cada día a las 6, carga estas tablas y **luego** recalcula estas
transformaciones». Los pasos van en orden y **si uno falla, los siguientes no
corren**: seguir recalculando sobre datos que no se cargaron produce un número que
parece fresco y no lo es.

En la lista de la izquierda, **lo que ya está en el flujo lleva una palomita** y
el título dice cuántas van («12 / 35»). Con cuarenta sucursales por veintiocho
tablas esa lista es de mil renglones: hay un filtro por nombre y una casilla
*Solo las que faltan* para no ir contando a ojo.

El botón **Ordenar solo** propone el orden correcto leyendo de qué lee cada
transformación. Es una propuesta, no un cambio automático.

⚠️ Un dataset con horario propio que además es paso de un flujo **se carga dos
veces**. A veces es lo que se quiere; conviene saberlo.

#### Encadenar flujos: que uno empiece cuando el otro acabe

Un flujo también puede ser **un paso de otro**. En la lista de flujos, el **+**
que aparece al pasar por encima lo pone como paso del que estás editando.

Es la respuesta a «primero la sucursal A, y cuando termine, la B». Con horarios no
se puede decir: no sabes cuánto va a tardar cada una, y cuarenta crones a las 6:00
no las ponen en fila — las ponen a pelearse por el mismo Pervasive. Un flujo
maestro que llame a los cuarenta sí lo dice exacto, y lleva **un solo horario**.

Cada eslabón corre entero, con **sus** reintentos y **su** regla al fallar, y deja
su propia entrada en su propio historial: en el maestro ves «hijo_a · 28 pasos ·
1,204,331 filas», y para saber cuál de esos 28 falló abres el hijo. Si un hijo
falla, el maestro se detiene igual que con cualquier otro paso.

Dos cosas que no se pueden hacer, y se avisan al guardar: que un flujo **se llame
a sí mismo**, y que dos flujos se llamen **en círculo**. Eso no daría un error
visible — daría un servidor dando vueltas de madrugada sin nadie mirando.

*Ordenar solo* no toca los pasos de tipo flujo: desde fuera no se puede saber qué
trae dentro cada uno.

**Se ve de dónde viene cada cosa.** En Tareas, un flujo al que llama un maestro ya
no dice «a mano» —era falso—: dice *dentro de «EXTRACTOR_ALL»*, y debajo del nombre
*lo llama «EXTRACTOR_ALL»*. Si además tiene horario propio, la columna dice las dos
cosas, porque entonces corre dos veces. En su historial, esas corridas aparecen como
*desde «EXTRACTOR_ALL»* en vez de *manual*, así que se puede reconstruir quién
disparó qué. Y el filtro *Sin horario* ya no los acusa: sí corren solos.

#### El horario se elige por partes, no en cron

Se elige **cada cuánto** (cada hora, todos los días, de lunes a viernes o a sábado,
un día de la semana, un día del mes), **a qué hora** en a. m./p. m., y **en qué
zona**. El cron se escribe solo y queda a la vista; si escribes ahí algo que no
encaja en esas formas —`*/15 * * * *`, por ejemplo— el selector se pone en
*Avanzado* en vez de mentir sobre lo que hay guardado.

La **zona** antes estaba fija en `America/Mexico_City`: era el valor por omisión de
la base de datos, no una elección. Ahora se elige de una lista con las once de
México por su nombre de a pie —Cancún, Hermosillo, Tijuana…— y el resto del mundo
debajo; un horario nuevo arranca en la zona de **tu navegador**, y si la guardada es
otra, la pantalla te dice cuál es la tuya. Importa: «las 6:00» en Cancún y en
Tijuana son tres horas de diferencia.

⚠️ El día del mes llega hasta **28** a propósito. Un `30` o un `31` se salta
febrero, y una carga que no corre un mes al año es de las que nadie nota.

#### Detener una cadena que ya arrancó

El botón **Detener** —en Flujos, junto al nombre, y también en el aviso de Tareas—
para un flujo que ya va corriendo.

**No corta la tabla en curso.** La que se está trayendo se termina, y los pasos que
faltan quedan como *detenidos*. Eso no es prudencia de más: el destino de una carga
**se borra antes de escribir**, así que una recarga completa cortada en el momento
justo dejaría el dataset **vacío**. Esperar la tabla en curso son minutos;
recuperar un dataset vacío, no.

En un maestro, detenerlo detiene también al hijo que esté corriendo —termina su tabla
y para—, y los hijos que faltaban no se lanzan.

La corrida queda como **detenido**, no como *falló*: en gris, no en rojo, y **sin
mandar el aviso de fallo**. Un correo de alarma por algo que acabas de hacer tú es la
forma de que esos correos se dejen de leer. En Tareas hay un filtro *Detenidos*.

#### Continuar donde se quedó

En el historial del flujo, una corrida **detenida o fallida** trae un botón
**Continuar**, con lo que va a hacer escrito al lado: *salta 19 · corre 19 · lo hecho
tiene 12 minutos*.

Continuar **se salta los pasos que ya salieron bien** y corre los demás. Los pasos
saltados aparecen como *ya estaba*, que no es lo mismo que *éxito* — el historial
tiene que poder decir cuál de las dos cosas fue.

Sirve igual para lo que **falló**, y ese es el caso frecuente: la sucursal 20 estaba
apagada a las 6, los pasos 1–19 salieron bien y del 21 al 38 quedaron omitidos.
Continuar arranca en el 20 en vez de volver a traer las 38.

Tres cosas que conviene entender:

- **Las transformaciones se rehacen siempre**, aunque hubieran salido bien. Continuar
  mezcla dos momentos —lo traído a la 1 y lo traído a las 6—; para cuarenta sucursales
  independientes eso da igual, pero una transformación que ya corrió con los datos de
  la 1 se quedaría vieja mientras sus orígenes se actualizan. Eso es justo el número
  que parece fresco y no lo es. Rehacerla cuesta poco: lee Parquet local.
- **La antigüedad se dice, no se prohíbe.** Si lo completado tiene tres días, la
  pantalla lo dice y tú decides. No hay un límite en horas porque cualquier número
  ahí sería inventado.
- **Los pasos se reconocen por lo que son, no por su número.** Si editas el flujo
  mientras está pausado, continuar sigue saltándose las tablas correctas, corre las
  nuevas, y te avisa de las que estaban en esa corrida y ya no están en el flujo.

Una corrida solo se puede continuar **una vez**: la que la continuó queda anotada
(*continúa #41*), y un segundo intento se rechaza diciendo cuál ya la retomó. Si de
verdad hay que repetirlo todo, se ejecuta el flujo completo.

⚠️ **Una carga suelta no se puede detener.** No tiene pasos donde pararse: o termina,
o se corta a la mitad. La pantalla lo dice en vez de ofrecer un botón que no
funcionaría.

#### Reintentos

Con cuarenta sucursales, que una esté apagada a las 6 de la mañana pasa seguido —
y a los dos minutos ya no lo está. Cada flujo dice **cuántas veces se reintenta
un paso** antes de darlo por fallido, y cuánto espera entre intentos.

Por omisión son **cero**, a propósito: reintentar sin que nadie lo pida esconde
un origen que va mal, y la primera vez que algo falla hay que verlo. Súbelo
cuando sepas que ese origen se cae a ratos.

Un éxito al tercer intento **no es lo mismo** que un éxito: el historial dice
cuántos intentos hicieron falta. Si un paso empieza a necesitar tres cada noche,
el problema no es el reintento.

#### Traer todo (una recarga completa programada)

Una carga con **ventana** trae solo los últimos meses: es lo que la hace rápida.
Lo que cambia en el origen fuera de esa ventana —una factura de hace un año que se
cancela— ya no vuelve a llegar. Para eso, en un paso de carga marca **traer todo**:
ese paso trae la tabla entera, sin ventana ni incremental.

Lo normal es ponerlo en **un flujo aparte** con sus propias cargas marcadas y
programarlo poco: por ejemplo el último día de cada mes por la tarde
(en el horario, `0 18 last * *`). El flujo de
todos los días sigue con su ventana, y a la mañana siguiente el mes cerrado ya
trae todo corregido.

### Tareas

**Tareas** es la pantalla de la mañana: todo lo que corre solo, en una sola tabla.
Los flujos y las cargas con horario propio aparecen juntos, porque a las 8 de la
mañana lo que importa es qué corrió anoche y cómo salió, no de qué tipo era.

Cada fila dice el horario, cuándo corrió por última vez, cómo salió y cuándo vuelve
a correr. El triángulo de la izquierda **despliega los pasos en su orden**, así que
no hay que abrir el flujo para saber qué hace.

Lo que falló sale arriba. Los filtros de la barra —*Fallaron*, *Corriendo*, *Bien*,
*Sin correr*, *Sin horario*— y el buscador, que también busca por tabla y por
conexión, sirven para responder «¿quién carga esta tabla?».

Aquí no se edita nada: **Abrir** lleva a Flujos o a Conexiones **con esa tarea ya abierta** — no hay que volver a buscarla entre las demás. **Ejecutar** lanza un flujo a mano.

#### Ejecutar a mano: corre en segundo plano

**Ejecutar** no se queda esperando. Un flujo de veintiocho tablas por el puente
tarda minutos; tener la pantalla esperando todo ese rato terminaba en un *Error
502* del proxy aunque el servidor siguiera trabajando. Ahora la corrida se lanza
y se sigue por el historial: **puedes cerrar la pantalla, o el navegador**.

Si ya hay algo corriendo, Astrolabio pregunta:

- **Esperar turno** (lo normal). Se pone en cola y arranca cuando acabe lo de
  antes. Si los dos leen del mismo servidor de origen, lanzarlos a la vez no
  acaba antes — y a veces acaba peor.
- **Correr ya, a la par**. Arranca de inmediato. Tiene sentido cuando son
  sucursales en servidores distintos.

Mientras corre **se ve por dónde va**: el paso en curso queda marcado como
*trayendo…*, los que ya acabaron enseñan sus filas y su tiempo, y arriba dice
«va por el paso 7 de 28». Se actualiza solo, sin recargar.

Arriba de la tabla aparece una barra con lo que corre y lo que espera turno; de
la cola se puede sacar algo que **todavía no empezó**. Lo que ya arrancó no se
corta: a mitad de una ingesta, cortar deja el destino a medias.

**El mismo flujo dos veces a la vez se rechaza**, y eso no se pregunta: serían
dos procesos escribiendo los mismos archivos.

### Etiquetas: de qué sucursal viene cada fila

**Conexiones → Etiquetas.**

Cuarenta agencias con el mismo sistema dan cuarenta veces la misma tabla. Una vez
juntas, nada dice de cuál venía cada fila — y ese dato no está en el origen,
porque allá cada base es «la base».

Una etiqueta es una **constante de la conexión** que sale como **columna** al leer
cualquiera de sus datasets: `id_sucursal = 3` en una, `= 5` en otra. Es el
equivalente exacto de la variable por sucursal de un script de Qlik.

Se editan **todas juntas**, en una tabla de conexiones × etiquetas: ir una por una
cuarenta veces es justo el trabajo que esto quita. La flecha ↓ copia el primer
valor a las vacías, para las etiquetas que casi siempre son la misma (la marca,
el país). Si dos conexiones acaban con el mismo valor, la celda se marca en
ámbar: casi siempre es un dedazo.

**No se escriben en los archivos.** Se agregan al leer, así que corregir un
número no obliga a volver a extraer nada.

> Si una etiqueta se llama igual que una columna de la tabla, la transformación
> se detiene y lo dice. Cámbiale el nombre a la etiqueta.

### La misma tabla de todas las conexiones

En **Transformar**, la lista de orígenes tiene un apartado *La misma tabla en
varias conexiones*: eliges `Funcionarios` una vez y se apilan las cuarenta, cada
una con las etiquetas de su conexión. No hay que enumerar cuarenta datasets ni
acordarse de agregar el cuarenta y uno cuando abra una agencia nueva.

- Se apila **por nombre de columna**: una sucursal con una columna de más —o de
  menos— no tumba a las otras treinta y nueve. Lo que falte llega en nulo.
- Si a alguna le faltan datos, **se detiene y la nombra**. Devolver un total al
  que le faltan sucursales sin que nadie lo note hace más daño que un fallo.

El contador `38/40` de al lado dice cuántas están cargadas.

Con eso, el `If(...)` de tu script de Qlik es una **columna calculada** y la
variable de sucursal es la etiqueta:

```sql
CASE
  WHEN LEFT("Nm Funcionario", 3) = 'HU-'  THEN 3
  WHEN LEFT("Nm Funcionario", 4) = 'PTO-' THEN 5
  WHEN LEFT("Nm Funcionario", 3) = 'VW-'  THEN 1
  ELSE id_sucursal
END
```

---

## 5. Transformar

![Pantalla del ETL](img/etl.png)

**Transformar** es donde se limpia y se resume: filtrar, unir, agrupar, derivar
columnas, apilar, ordenar. Dos formas de trabajar, y se puede saltar de una a otra:

- **Por pasos**, eligiendo de listas que salen del esquema real (no se puede elegir
  una columna que no existe).
- **Pegando SQL**, si ya lo tienes escrito. Y se puede convertir de vuelta a pasos.

### Lo que más vas a usar: el conteo por paso

```
origen: fact_venta                 500,000
unir con sucursales (izquierda)    500,000
filtrar: 1 condición(es)           469,985    -30,015
derivar: neto                      469,985
agrupar: por 1, 3 agregado(s)           36   -469,949
```

De un vistazo se ve que **la unión no duplicó filas** (500,000 → 500,000, o sea que
de verdad es muchos-a-uno), que el filtro quitó 30,015 cancelaciones y que quedaron
36 sucursales. Un join que duplica filas es la causa número uno de un total
inflado, y aquí se ve antes de publicar nada.

### Al convertir SQL a pasos: no se adivina

Si algo no se puede representar (funciones de ventana, `HAVING`, subconsultas,
CTEs…), **se dice cuál y por qué**, y no se convierte. Una conversión aproximada es
peor que ninguna: seguirías editando unos pasos que dicen otra cosa.

### Cambiar el nombre

El nombre no es solo una etiqueta: es la **carpeta en disco** donde vive el resultado
y el nombre con el que **otras transformaciones lo leen**. Aun así se puede cambiar.

Escribe el nombre nuevo en el cuadro de arriba y aparece un botón **Renombrar**. Al
pulsarlo se mueven los datos y se arreglan solas las transformaciones que la leían;
después la pantalla te dice exactamente qué se tocó.

Lo que no se toca, a propósito:

- **Las versiones del modelo.** Son instantáneas que no se reescriben, para que un
  tablero publicado no cambie de significado porque alguien renombró algo. Si alguna
  nombra esa tabla, **no se renombra** y se te dice qué modelo es. La salida es sacar
  esa entidad del modelo, o crear otra transformación con el nombre nuevo.
- **El alias de los orígenes.** Es el nombre con el que tu consulta o tu paso de unir
  la llaman por dentro; cambiarlo rompería el SQL que escribiste.

Un nombre que ya use otra transformación o un dataset se rechaza: los dos escribirían
en el mismo sitio. Y renombrar **no** lo hace el botón *Guardar* — guardar cambia qué
calcula, renombrar mueve archivos, y son dos cosas distintas.

### Proyectos y secciones

Una transformación sola está bien para una cosa suelta. Cuando son dieciocho que van
juntas —limpiar series, armar el calendario, calcular los hechos de venta, los de
servicio— tenerlas sueltas en una lista plana no dice qué va con qué, y con cuarenta
sucursales deja de ser manejable.

Para eso está el **proyecto**: un grupo de transformaciones que corren en orden, con
un solo horario. Es lo mismo que un script con secciones.

```
▾ PROYECTOS                              1
  ▾ TRANSFORMADOR_VENTAS              4    ▶
      éxito  tramo desde 3   8/8/2026, 6:04 a.m.
      1 ● series                    int
      2 ● calendario                int
      3 ● hechos_venta          469,985
      4 ● hechos_servicio       128,400
    + Sección      Borrar proyecto
▾ SIN PROYECTO                           2
```

- **Crear uno**: escribe el nombre abajo de la lista y pulsa *Crear*. Nace vacío.
- **Meterle transformaciones**: despliega el proyecto y pulsa el `+` de cualquiera de
  las de *Sin proyecto*. O pulsa *+ Sección* para crear una nueva ya dentro.
- **Ordenarlas**: con `↑` y `↓`. **El número que se ve es el paso en el que corre.**
- **Sacar una**: la `✕` la deja suelta. **No la borra** y no toca sus datos: sacar
  algo de una carpeta no es tirarlo.

El punto de color de cada sección dice cómo salió la última vez, así que de un golpe
se ve cuál de las dieciocho es la que rompe.

Borrar el proyecto borra el orden y el horario. **Las secciones quedan sueltas, con
sus datos**: pueden estar alimentando un tablero.

Lo que ya tenías no cambia. Las transformaciones de antes siguen donde estaban, ahora
bajo *Sin proyecto*, y se mueven cuando tú decidas dónde van.

#### Ejecutar solo una parte

El `▶` del proyecto corre las secciones en orden, de la primera a la última.

El `▶` de una **sección** corre **de ahí al final**. Es lo que se usa a diario:
cuando estás afinando la sección 12 de dieciocho, rehacer las once anteriores son
veinte minutos de espera por nada.

Las secciones anteriores quedan anotadas como **«no se pidió»** —que no es lo mismo
que «salió bien» ni que «se omitió por un fallo»— y la corrida se marca **«tramo
desde 3»**. Esa marca importa: sin ella, dos secciones en verde de dieciocho se leen
como *el proyecto está al día*, y no lo está. Los datos de las que no se pidieron son
de antes.

Por lo mismo, un tramo que sale bien no manda el correo de «ya se arregló»: lo que
fallaba puede ser justo lo que no se pidió.

#### Secciones intermedias

Marca **intermedia** una sección que es andamiaje: un mapeo de códigos, la tabla de
series, un calendario auxiliar. Su resultado se sigue calculando y guardando —es lo
que permite ejecutarla sola y ver sus filas— pero **solo se ofrece como origen dentro
de su propio proyecto**, y no aparece en las listas de datos ni se puede usar en un
modelo.

Con dieciocho secciones por sucursal, sin esta marca el catálogo se llena de tablas
de andamiaje que nadie va a graficar.

#### Conservar la historia: la foto de cada mes

Hay orígenes que solo saben **cómo están hoy**: las existencias de un almacén, un
saldo, los pedidos abiertos. Para comparar contra el mes anterior hace falta haber
guardado la foto de entonces. En **conservar historia por** se escribe una columna
del resultado —por ejemplo el mes de la foto— y cada ejecución reemplaza solo los
valores de esa columna que trae: hoy reescribe la foto de diciembre y deja intactas
las de noviembre, octubre y las anteriores. Corriendo cada día, queda guardada la
última foto de cada mes.

- La historia empieza el día en que se activa: lo que el origen ya no sabe no se
  puede recuperar.
- Las columnas se juntan por nombre. Si la consulta gana una columna, en las fotos
  viejas sale vacía; si pierde una, las fotos viejas la conservan.
- Las filas viejas con esa columna vacía se descartan.
- Vacío, cada ejecución reescribe el resultado entero, como siempre.

#### Un proyecto dentro de un flujo

Por dentro, un proyecto **es** un flujo al que solo se le pueden poner
transformaciones. De ahí que tenga horario propio, salga en *Tareas* y se detenga con
el mismo botón que todo lo demás.

Y de ahí también que un flujo pueda llamarlo como un paso, que es el caso útil: el
maestro trae las cuarenta sucursales y después llama al proyecto que las transforma.
En la pantalla de *Flujos*, los proyectos salen en su propia lista y solo se pueden
encadenar — editarlos se hace aquí, donde sus pasos son secciones.

### Renombrar a un nombre que ya existe

No se deja, y el motivo merece contarse porque cuesta caro. `Renombrar` compila a «trae
todas las columnas menos ésta, y añádela con el nombre nuevo». Si el nombre nuevo ya
existía, el motor **no falla**: desambigua, y la columna nueva acaba llamándose
`Nombre_1`. El renombre no surtió efecto, y la columna que creías haber creado sigue
siendo la de antes.

Y eso sigue funcionando durante meses. Se rompe el día que un cambio ajeno —un origen
principal distinto, un paso que quita la otra columna— hace desaparecer a la original: el
renombre por fin se hace, la columna pasa a traer otro dato, y media docena de widgets se
quedan en blanco sin que nada señale la causa.

Así que ahora se rechaza al previsualizar y al ejecutar, diciendo cuál estorba. Se
comprueba contra las columnas que **llegan a ese paso**, no contra el resultado final:
un paso posterior puede quitar la columna legítimamente.

Intercambiar dos nombres —`A → B` y `B → A` a la vez— sí vale: las dos se van juntas,
así que ninguna estorba a la otra.

### El origen principal, y por qué importa cuál es

El primer origen lleva la etiqueta **principal**: es el del `FROM`. Los pasos se aplican
**sobre él**, y los demás orígenes sólo se le unen. Los demás traen un botón **hacer
principal** que lo cambia de sitio.

No es una preferencia de orden: cambia la lista. «Las conexiones, y de paso su sucursal»
y «las sucursales, y de paso su conexión» son dos cosas distintas en cuanto la unión es
**por la izquierda** — la primera pierde las sucursales sin conexión, y la segunda no.

Es el caso de un catálogo de sucursales: si arrancas de la tabla de conexiones, una
sucursal que todavía no tiene ambiente operativo no puede aparecer, porque no está ahí.
Arrancando del catálogo, aparece con sus columnas de conexión vacías — que es la verdad.

Al cambiar el principal, **los pasos siguen apuntando a las columnas que tenían**. Un
filtro sobre una columna que sólo existía en el origen anterior deja de tener sentido, y
la vista previa lo dice. Revisa los pasos después de cambiarlo.

### Qué es cada grupo de orígenes

No son cuatro vistas de lo mismo: de cada grupo sale un origen distinto, y eso cambia
lo que la transformación acaba leyendo.

| Grupo | Qué es | Cómo se lee |
|---|---|---|
| **Tablas del motor** | Tablas que viven dentro del archivo del motor analítico | Directo, como tabla |
| **Datos cargados** | Los datasets que trajo una conexión. No están en el motor: cada uno es un directorio de Parquet | Como Parquet, **más las etiquetas de su conexión** |
| **La misma tabla en varias conexiones** | Esa tabla traída por todas las conexiones que la tienen, apilada | Como arriba, pero de todas a la vez |
| **Secciones de este proyecto** / **Resultados de otras** | Lo que produjo otra transformación | Como Parquet |

Lo que de verdad los separa no es el formato, son tres cosas prácticas:

1. **Las etiquetas de la conexión.** Al leer un dataset se le añaden como columnas las
   constantes de su conexión —`id_sucursal`, la marca, lo que hayas puesto—. Se añaden
   *al leer*, no se escriben en el Parquet, para que renumerar una sucursal no obligue
   a volver a extraer cuarenta tablas. Una tabla del motor no trae nada de eso.
2. **Tienen actualización detrás.** Un dataset lo refresca una carga, y una carga se
   programa en *Flujos*. Una tabla del motor no tiene nada que la refresque.
3. **Apilar sucursales sólo funciona con datasets.** El grupo «La misma tabla en varias
   conexiones» —el que sustituye al bucle sobre sucursales del script de Qlik— se
   construye sobre ellos.

Lo que tú cargas y lo que tú transformas **nunca** aparece en «Tablas del motor». Si
ves ahí un nombre tuyo, es un fallo: repórtalo.

### Encontrar algo entre mil orígenes

Los orígenes están agrupados y **cada grupo se pliega** pulsando su título, con su
contador al lado. Lo que no uses se quita de en medio una vez y se queda quitado — se
recuerda por pantalla y por navegador.

Arriba hay un **buscador** que no se desplaza. Escribe trozos, en el orden que sea:

```
oriente presu     →  SUC_ORIENTE__presupuesto
orcamento         →  SUC_SUR__Orçamento_Produtos
```

No hace falta acertar los acentos, las mayúsculas ni los guiones bajos. La cabecera te
dice cuántos coinciden («23 de 1,065»), y si un grupo estaba plegado **se abre solo**
mientras haya resultados dentro; al limpiar la búsqueda vuelve a plegarse.

El mismo buscador está en *Proyectos*, y ahí un proyecto aparece si coincide su nombre
**o el de una de sus secciones**: buscar `hechos_venta` te lleva al proyecto que la
tiene sin abrirlos uno por uno.

> Si buscas algo y no aparece, acuérdate de que aquí solo está **lo que ya se trajo**.
> Una tabla de tu MySQL o de Pervasive no aparece hasta que existe como dataset.

### El panel de la izquierda

Con cuarenta sucursales, el nombre de un dataset es el de la conexión más el de
la tabla —`SUC_SUR__Orcamento_Produtos`— y no cabe. **Arrastra el borde
derecho del panel** para ensancharlo; doble clic lo devuelve a su ancho normal.
El ancho se recuerda por pantalla.

Y **cada sección se pliega** pulsando su título. Plegar las que no estás usando
le da su alto a la que sí.

---

## 6. El modelo: cómo se cruzan las tablas

![El lienzo del modelo](img/modelo.png)

El modelo dice qué es cada tabla (dimensión o hecho), cómo se relacionan y qué
métricas existen. Se dibuja arrastrando de un campo a otro.

### Crear uno

**Modelo → + Nuevo modelo.** Se pide el nombre y **la primera tabla**, en el mismo
paso: un modelo sin ninguna entidad no se puede guardar, así que un «crear» que lo
dejara vacío estaría prometiendo algo que no se cumple. Lo demás —más tablas, las
relaciones, las métricas— se arma en el lienzo.

En el desplegable de tablas sale **todo lo que se puede modelar**, en tres grupos:

| Grupo | Qué es |
|---|---|
| **Tablas del motor** | Las que viven dentro del archivo analítico |
| **Datos cargados** | Las tablas que trajiste de tus orígenes |
| **Resultados de transformaciones** | Lo que produjeron tus transformaciones |

Los dos últimos grupos son Parquet, no tablas, y aun así se usan igual: se les pone
una vista encima al consultarlos. Dos consecuencias prácticas: **un Parquet no
declara clave primaria**, así que hay que marcar cuál es en la lista de columnas —o
dejarla sin clave, y el diagnóstico avisará de que falta el grano—; y **los datos
frescos se ven solos**, sin reiniciar nada, porque la vista se resuelve en cada
consulta.

Si un resultado tuyo se llama igual que una tabla del motor, **gana la del motor**:
es lo que ya estaban leyendo los tableros. Las secciones marcadas como
**intermedias** no aparecen aquí; son andamiaje de una transformación.

**Las métricas se definen una vez.** «Utilidad» es una fórmula que vive en el
modelo, no algo que cada quien reescribe en su tablero. Es lo que hace que dos
personas no tengan dos utilidades distintas.

### Dividir una cifra de un hecho entre la de otro

El porcentaje de logro es lo vendido entre lo presupuestado. Lo vendido está en las
facturas; el presupuesto, en otra tabla y a otro grano —una fila por sucursal y mes,
no una por factura—. Una métrica normal no puede escribir eso: se agrega desde **un**
hecho, y desde las facturas la columna del objetivo no existe.

Para eso está la última opción de **Calcula desde**: **· otras métricas
(compuesta)**. Una compuesta no sale de ninguna tabla. Combina métricas que ya
existen, y puede nombrar cualquiera del modelo:

```
DIVIDIR([Unidades Vendidas], [Objetivo de Ventas], 0)
```

Lo que la hace correcta es **cuándo** se calcula: cada hecho agrega primero por su
lado, y la división se hace después, sobre las cifras ya sumadas. Si en vez de eso se
unieran las dos tablas antes de sumar, el objetivo del mes se repetiría una vez por
factura y saldría multiplicado por cuatrocientos. El número tendría buena pinta y
estaría mal, que es la peor combinación.

Dos cosas no se pueden escribir en una compuesta, y las dos por la misma razón:

- **Columnas.** `DIVIDIR(unidades, [Objetivo])` no vale: no hay ninguna tabla de la
  cual sacar `unidades`. Si esa cuenta hace falta, se hace en una métrica del hecho
  donde vive la columna y aquí se nombra el resultado.
- **`SUMA`, `PROMEDIO`, `CONTAR`…** Lo que recibe ya viene sumado; volver a sumarlo
  sería agrupar dos veces sobre el mismo grupo.

Las dos te las dice al **guardar**, no en el primer tablero que la use.

Una compuesta puede apoyarse en otra —`SI([% Logro] > 1, 1, [% Logro])`— y si dos se
llaman entre sí sin final, se avisa en vez de colgarse. Y pedirla en un tablero
devuelve **una** columna: las métricas de las que depende se calculan por dentro,
pero no se enseñan.

En el panel aparecen bajo **Compuestas**, con el punto hueco: los puntos rellenos
marcan algo que existe —una tabla—, y esto es un cálculo encima de lo que existe.

### Acotar por una columna que está en otra tabla

«Las ventas cuyo canal es digital» tiene un problema: el canal no está en la
factura, está en el catálogo de orígenes. Se escribe poniéndole delante el nombre de
la tabla:

```
CALCULAR(SUMA(Unidades), DIM_ORIGEN_VENTA.categoria_canal = 'Digital')
```

El autocompletado ofrece esas columnas ya con su prefijo, detrás de las del propio
hecho.

**El prefijo es obligatorio**, y no por gusto: `id_origen` está en la factura y en el
catálogo, y si se pudiera escribir suelto habría que adivinar de cuál se hablaba.
Adivinar es lo que este motor no hace.

Lo que ocurre por dentro es que esa tabla se une **antes de sumar**, dentro del
cálculo del hecho. Acotar después no se puede: para entonces el hecho ya está sumado
y ya no hay filas que dejar fuera.

Y se une **por la izquierda**, que es lo que hace que las demás métricas del hecho no
se enteren. Una factura con el origen vacío, o con un código que no está en el
catálogo, sigue contando en el total: sólo queda fuera de la métrica acotada, que es
lo único que se pidió acotar. Con una unión normal ese total habría bajado sin que
nadie lo pidiera.

Si el hecho no tiene camino hasta esa tabla —o tiene dos, y entonces habría dos
cifras posibles—, lo dice el **diagnóstico del modelo**. Ahí y no en el tablero de
quien sólo estaba mirando una cifra.

### Cuando una tabla se une por más de una fecha

Un contacto tiene fecha de primera visita, de asignación a sucursal y de prueba de
manejo. Las tres apuntan al calendario y las tres son ciertas, pero **cada
indicador cuenta por la suya**: el tráfico de piso por la visita, los leads
asignados por la asignación.

Sólo una relación puede estar **activa**. Si estuvieran dos, cada consulta tendría
dos caminos igual de válidos hacia el calendario y el total dependería de cuál
eligiera el compilador — que es exactamente lo que este motor no hace.

Así que se dibujan todas y se dejan **inactivas** menos una. Después, en el editor
de cada métrica, aparece **Se une por** con una casilla por cada relación inactiva
que toque su hecho:

```
Se une por      sin marcar nada, por la relación activa
  ☐ fecha_1ra_visita_piso      → dim_calendario.fecha
  ☑ fecha_asignacion_sucursal  → dim_calendario.fecha
  ☐ fecha_prueba_de_manejo     → dim_calendario.fecha
```

Marcar una la enciende **para esa métrica y sólo para esa**, y de paso apaga la que
estuviera activa entre esas dos tablas — si no, volverían a quedar dos caminos.
Dos métricas del mismo hecho pueden ir cada una por su fecha y salir juntas en el
mismo tablero.

Al guardar se comprueba que la relación exista y que toque al hecho de la métrica.
Elegir una que no lo toca no daría error al calcular: la cifra saldría por la
relación activa como si nada, y eso es peor que un error.

### Comparar contra otro mes

«Cuánto crecí respecto al mes pasado» se escribe con cuatro funciones, y las cuatro
van dentro de una **compuesta**:

| | |
|---|---|
| `MESANTERIOR([Unidades])` | la misma cifra, del mes de antes |
| `MISMOMESANIOANTERIOR([Unidades])` | del mismo mes del año pasado |
| `ACUMANIO([Unidades])` | lo que va del año, desde enero |
| `PROMEDIOMESES([Unidades], 3)` | promedio de los 3 meses anteriores, sin contar el de la fila |

Así queda el crecimiento mensual:

```
DIVIDIR([Unidades] - MESANTERIOR([Unidades]), MESANTERIOR([Unidades]), 0)
```

**Antes hay que decir cuál es la columna del mes.** En la tabla de campos de la
entidad del calendario hay una casilla **mes**: se marca la columna que nombra un
mes concreto —`Periodo_YYYYMM`, o una fecha—. **No** se marca un `Mes` de 1 a 12:
ese se repite todos los años, y correrlo un mes hacia atrás no significa nada. Por
eso la casilla sólo se puede marcar donde el tipo lo permite.

#### ¿De qué mes se compara?

Hay dos formas, y no hace falta elegir: el motor usa la que corresponda.

**Si la columna del mes está en el desglose**, cada fila es su propio mes y compara
contra el suyo. Es la tabla de «ventas por sucursal y mes».

**Si no está** —una tabla de una fila por sucursal, con «Ventas Mes Anterior» al
lado, que es como se lee un informe de dirección— el mes lo pone el **contexto**: el
que esté filtrado arriba. Es lo que hace Power BI, donde el periodo sale del
segmentador de la página y no de las filas de la tabla. Por dentro el cálculo baja
los meses a una capa escondida —hacen falta, o no habría mes anterior que mirar— y
arriba se queda solo el mes que manda.

Cuál manda: **el último mes que sobreviva a los filtros**. Con un mes filtrado, ese.
Con solo el año filtrado, su último mes. Y **sin ningún filtro de fecha, el último mes
que tenga la cifra que se compara** — no el último con datos de cualquier tabla: si el
objetivo está cargado hasta diciembre y las ventas llegan a agosto, manda agosto,
porque diciembre daría una fila con el objetivo puesto y todo lo demás en blanco.

Los filtros valen **estén en la columna que estén**, siempre que sean del calendario:
filtrar Año = 2026 y Nombre del mes = July elige julio de 2026 igual que filtrar la
columna «Año-Mes». Lo que se levanta para poder mirar atrás es la tabla de fechas
entera, no una columna suelta — de otro modo la capa de dentro se quedaría con un solo
mes y la comparación saldría vacía. Por eso las columnas de esos filtros tienen que
ser del **mismo origen** que la columna marcada como mes: un «Año» que venga del hecho
y no del calendario no elige el periodo.

Lo que **no** se puede es filtrar un día: el mes anterior de un día no existe, y
estirarlo al mes entero devolvería las unidades del mes en una fila que pedía un día.
Ahí el widget lo dice y no calcula.

Ese último caso tiene una consecuencia que conviene tener presente: la cifra cambia
en cuanto entre el mes siguiente —en cuanto la primera venta lo estrene—, sin que
nadie toque el informe. Por eso el widget
dice siempre, encima de la tabla, **«Comparado contra 202607»** — para que un número
firmado se pueda fechar. Si quieres que no se mueva, filtra el mes.

Lo único que sigue dando error es que el modelo **no marque ninguna** columna como
mes: entonces no hay contexto del que sacar el periodo, y en vez de repetirte el
total —que parecería una comparación— te lo dice.

Tres cosas que conviene saber, porque son decisiones y no accidentes:

- **Un mes sin datos sale vacío**, no el de dos meses atrás. Si en marzo no se
  facturó, el crecimiento de abril queda en blanco. Es lo correcto: la alternativa
  es enseñar una comparación falsa sin ninguna señal.
- **El promedio de 3 meses divide entre 3**, aunque alguno de esos meses no tenga
  datos. Es lo que hace Power BI, y es a propósito: un mes malo tiene que bajar el
  promedio, no desaparecer del denominador.
- **Lo que no se puede sumar, no se acumula.** El acumulado del año de un conteo de
  clientes distintos contaría dos veces a quien compró en enero y en marzo, así que
  se rechaza. Contra un solo mes sí vale.

Una función de tiempo puede ir **dentro de otra**, que es como se escribe el
acumulado del año pasado:

```
MISMOMESANIOANTERIOR(ACUMANIO([Unidades]))
```

Se calcula en dos pasos —primero el acumulado de cada mes, luego el salto de doce—
y da exactamente el acumulado del mismo mes del año anterior.

#### Cifras a las que el periodo no aplica: el inventario de hoy

Hay cifras que no pertenecen a ningún mes. El inventario es la más común: hay ciento
veinte unidades en el patio, y son las mismas se mire el informe de julio o el de
marzo. Es una **foto**, no un flujo. La cartera de vencidos, los empleados activos y
el saldo de una cuenta son lo mismo.

Y eso choca con lo de arriba. En cuanto en la tabla entra una comparación mensual
—un promedio de tres meses, por ejemplo, para sacar «meses de inventario»— la tabla
necesita un mes de referencia. Al pedirle a la foto la cifra de ese mes **no tiene ni
una fila**, porque la foto está fechada hoy y el mes que manda es el último cerrado.
Resultado: toda la columna del inventario en blanco y el cociente en cero, sin un
aviso. Y si la tabla de la foto no se relaciona con el calendario en absoluto, ni
siquiera hay por dónde unirse y la consulta falla.

Para eso hay una casilla, y **normalmente va en la tabla**, en el inspector de la
entidad:

```
☑ Es una foto: el periodo no la afecta
```

En la tabla y no en cada métrica porque una de inventario trae ocho —el total, los
tramos de antigüedad, el monto, los días— y todas son la misma foto. Marcarlas una
por una es la forma de olvidar una y dejar esa columna en blanco sin que nada lo
diga. Puesta en el hecho **la heredan todas**, incluidas las que agregues después, y
en el editor de cada métrica la casilla sale marcada y bloqueada, diciendo de dónde
la hereda.

Si el hecho es mixto —cifras de foto y de flujo en la misma tabla— la misma casilla
está en el editor de la métrica y se marca ahí, una a una. Las dos suman: basta con
que lo diga una de las dos.

Con ella puesta, a esa métrica **se le quitan las columnas y los filtros del
calendario** y su cifra se repite en cada periodo del desglose: la misma en la fila
de julio y en la de junio, porque no es de ningún mes. Es el
`CALCULATE(..., ALL(Calendario))` de DAX.

Tres cosas que conviene saber:

- **Los periodos los ponen las demás cifras.** Si la tabla habla de mayo, junio y
  julio, la foto sale en esos tres — no en los doce del calendario. El calendario
  suele llegar a diciembre, y sacarlos de ahí regalaría cinco meses vacíos que nadie
  pidió.
- **Una foto no decide cuál es el último mes con datos.** Como tiene cifra en todos
  los meses, si contara para elegir el mes que manda, mandaría siempre el último — y
  las ventas de ese mes saldrían en blanco. La regla sigue siendo «el último mes con
  la cifra que se compara».
- **Sólo en un hecho.** Una compuesta no lee ninguna tabla, así que no hay filtro que
  quitarle: la casilla se pone en las métricas que combina, o en la tabla de las que
  combina —«meses de inventario» sale bien sin marcarla ella—. Una dimensión tampoco
  puede: de ahí no sale ninguna cifra. Las dos cosas se dicen al guardar.

#### Una cifra que no cambia con el filtro de un campo

Lo mismo, pero con un campo cualquiera en vez del calendario. En el editor de la
métrica:

```
No la afectan los filtros de  [ segmento, Ventas.forma_pago ]
```

Si alguien filtra el tablero por segmento, las demás cifras se recortan y esta no: el
objetivo del mes sigue siendo el del mes entero, y el «% de cumplimiento» que lo usa
de divisor sigue comparando contra él. Es el `{$<Segmento=>}` de Qlik y el
`REMOVEFILTERS(Segmento)` de DAX.

- `campo` solo vale para ese campo en cualquier tabla; `Tabla.campo`, solo en esa.
- Lo que se ignora es **el filtro**, no la columna: si el campo está en el desglose,
  la tabla sigue partida por él.
- **Los permisos no se ignoran.** Si una política limita lo que alguien ve, esta cifra
  también queda limitada.
- Igual que la foto, solo en una métrica de un hecho.

#### Una columna que está en varios hechos

Si las ventas y el tráfico traen los dos la columna `segmento`, desglosar una tabla
con cifras de los dos por «Ventas → segmento» desglosa **cada cifra por su propio
segmento**: las ventas por el de la venta y el tráfico por el de la visita. No se une
una tabla de hechos con otra (eso repetiría cada venta por cada visita). Vale igual
para un filtro. Solo cuando la columna tiene el mismo nombre y el mismo tipo en los
dos hechos; si no, se busca el camino como siempre.

#### Una foto dentro de una tabla dinámica

Una tabla dinámica repite cada métrica **debajo de cada columna**: si abres los meses,
cada métrica sale una vez por mes. Para una foto eso no vale — el inventario de hoy no
es «el inventario de enero» siete veces, y sumar la fila daría siete veces el
inventario.

Así que en el panel del widget hay **Fuera de las columnas**, con una casilla por
métrica. La que marques sale en **su propia columna, una sola vez**, a la derecha del
Total:

```
MODELO        Ene  Feb  Mar  …  Jul  TOTAL  Inventario Actual
```

Su cifra la calcula el motor **sin el mes**, en una consulta aparte. No se deduce
sumando las celdas de los meses, y eso es a propósito: sólo el motor sabe si esa
métrica se suma, se promedia o es una foto, y deducirlo aquí sería multiplicar por
siete sin avisar.

Y como esa consulta no lleva la columna de columnas, **alcanza filas que la matriz no
tiene**: una familia con inventario y sin una sola venta no sale de la consulta de las
ventas. Esas filas se añaden igual, con los meses en blanco y su inventario puesto —
que es la verdad. Si no se añadieran, su inventario desaparecería de la tabla y el
total de esa columna no cuadraría con la misma métrica pedida por su cuenta; y una fila
que falta no se ve, mientras una fila con los meses vacíos sí.

Al menos una métrica tiene que quedarse dentro: sin ninguna no hay columnas que abrir,
y se dice al guardar.

**Las columnas se ordenan por otra columna.** Si abres en columnas el nombre del mes
—texto— ordenado por sí mismo sale *abril, agosto, diciembre*: no es un orden, es un
error que lo parece. Se arregla diciendo por qué otra columna va, y eso se puede decir
en **dos sitios**:

- En el **modelo**, en el inspector de la entidad: la última columna de la tabla de
  campos. Vale para todos los tableros, y hace falta publicar una versión.
- En el **tablero**, en el panel del widget: **Ordenar los valores por**, con un
  desplegable por cada desglose. Vale sólo para ese widget y no toca el modelo.

Lo del widget gana sobre lo del modelo. Están los dos a propósito: el orden de una
lista es presentación, y quien arma una hoja tiene que poder cambiarlo sin publicar una
versión del modelo —que se lo cambia a los demás tableros, y que no todo el mundo
puede hacer—. Cuando el orden es una propiedad del dato («los meses van así»), va en el
modelo y no se repite widget a widget.

Sólo se ofrecen columnas de la **misma tabla**: un orden que viniera de otra necesitaría
una unión, y entonces el orden dependería de por dónde se une.

El mismo control ordena la lista de un **panel de filtros**, que es donde más se nota:
un desplegable de meses que empieza en abril es inservible.

#### El nombre, el ancho y el alto de las columnas

Cada columna de la lista se **despliega** con el triangulito de su derecha, y ahí está
todo lo suyo:

| | |
|---|---|
| **Etiqueta** | cómo se llama la columna *en este widget*. Vacío: el nombre del modelo |
| **Formato** | número, moneda, porcentaje… |
| **Semáforo** | los colores por umbral |
| **Fila de totales** | qué suma, o si no suma |
| **Formato de la columna** | negrita, alineación, **ancho**, colores, marco |

El **ancho** va en píxeles; vacío, la columna se ajusta a su contenido. Con un ancho
puesto pasan dos cosas distintas a propósito:

- La **cabecera parte el texto** en varias líneas, incluso dentro de una palabra. Un
  título como «% Seguimiento Efectivo Tareas» sobre una columna de porcentajes ocupa
  cuatro veces lo que la cifra; partido cabe, y recortado se perdería.
- Los **datos se recortan** con puntos suspensivos. Una cifra partida en dos líneas no
  se lee.

Si el título parte muy feo, la salida no es ensanchar: es **renombrar la columna** en
Etiqueta. «% Seg. Efec.» dice lo mismo en un tercio del sitio.

El **Alto de las filas** está en el panel del widget, no en la columna: una columna no
tiene alto propio, el alto lo comparten todas las filas. Afecta a las filas de datos y
no a la cabecera — recortar la cabecera al alto de una fila dejaría el título cortado,
que es el problema que el ancho venía a resolver.

#### Esconder las filas que no dicen nada

En el panel del widget, para una tabla y una dinámica:

```
Filas sin datos
  ( mostrarlas todas                            )
  ( ocultar las que no tienen ni una cifra      )
  ( ocultar también las que están en cero       )
```

**Son dos criterios y no uno porque vacío y cero son distintos.** Un renglón sin una
sola cifra es ruido; «vendió cero» es un dato, y a veces es el que importa. Se elige en
vez de decidirlo por ti.

En una dinámica se juzga la fila **entera**: sus celdas de todos los meses *y* las
columnas de fuera. Una familia sin ventas pero con inventario sí dice algo, y no se
esconde.

Se filtra antes de los totales, así que el pie es de lo que se ve. Con «ocultar también
los ceros», ojo si algún total es un promedio: quitar filas en cero cambia el promedio,
igual que quitarlas a mano lo cambiaría.

Y se filtra sobre lo que ya bajó: si el widget tiene un máximo de filas y se alcanzó,
esconder las vacías no trae las que faltaban.

#### Cuando la respuesta es «cero» y no «no hay datos»

Las filas de una tabla salen de las **cifras**: sin cifras no hay filas, y en vez de una
tabla vacía el widget explica por qué —la tabla no está cargada, la unión no casa, una
política tapa todo, los filtros no dejan nada—. Eso está bien para explorar.

No está bien para un informe de una sucursal fija. Ahí la respuesta es **cero**, y un
recuadro explicando que no hay datos es un hueco en la hoja que alguien firma. Para eso,
en el panel del widget:

```
☑ Mostrar las filas aunque no tengan ninguna cifra
```

Con eso, los valores del desglose salen de **sus propias tablas** y las cifras se les
pegan al lado. Es el «mostrar elementos sin datos» de Power BI. Para que la celda diga
`0` en vez de quedarse en blanco, marca la métrica con **«Si no hay dato, cero»**.

Tres reglas que la hacen segura, y conviene conocerlas:

- **Los permisos por fila se aplican igual.** Es lo que impide que un widget sin datos
  se convierta en la forma más fácil de averiguar los nombres que alguien no puede ver.
  Si una política protege una tabla que desde el desglose sólo se alcanza atravesando un
  hecho, la opción se niega en vez de saltarse el permiso.
- **Los filtros de su propia tabla sí acotan.** Filtrar la región deja las sucursales de
  esa región, no todas.
- **Un filtro de fecha no borra valores del catálogo.** Una sucursal no deja de existir
  porque no facturara en un mes: su tabla sólo llega al calendario *atravesando* las
  facturas, y ese camino significa «las que facturaron», que es lo contrario de lo que se
  pidió. Ese filtro no se aplica a la lista — y como una hoja filtra por mes siempre, sin
  esta decisión la opción sería inservible.

Su contraria es **Filas sin datos**, más arriba: una crea filas que no existen, la otra
esconde las que no dicen nada. Puestas juntas se anulan, así que elige una.

#### Cuando la columna es el eje y la selección no debe recortarla

Selecciona julio en el panel de filtros y una matriz de meses se queda con una sola
columna. A veces es lo que se quiere; en una tabla «mes a mes» no lo es: los meses son
el **dibujo**, no el recorte, y la tabla tiene que seguir mostrando los doce mientras
las demás cifras de la hoja sí se recortan.

Para eso, en el panel del widget:

```
No le afecta la selección de
  ☑ MES
  ☐ Sucursal
```

Se saltan sólo las **selecciones de la hoja**, no los filtros propios del widget: ésos
los escribió quien armó el widget, para este widget.

Y cuando esa selección está puesta, el widget **lo dice** encima de la tabla —«No le
afecta la selección de MES»—. Sin ese renglón, alguien elige julio, esta tabla no
cambia, y la lectura es «está roto»; o peor, se firma una cifra sin filtrar creyéndola
filtrada.

Es lo que en Power BI se consigue con una tabla de encabezados desconectada, a la que
el segmentador no llega.

Con esto, una matriz de meses con dos o tres columnas de cálculo al lado ya sale sin
ningún truco. En Power BI lo mismo pide una tabla desconectada de encabezados, con una
columna de orden y una medida con `SWITCH` — porque allí no se pueden poner columnas
calculadas junto a las de una matriz. Aquí el Total es la columna de total y las demás
son métricas fuera de las columnas.

Un aviso sobre el Excel: al exportar el widget baja la tabla **plana** —una fila por
cada cruce— y ahí la foto aparece repetida en cada mes. Es el dato correcto fila a
fila, pero **no sumes esa columna en Excel**: el total saldría multiplicado por el
número de meses.

#### Si no hay dato, cero

Una celda vacía suele ser lo correcto: «no se sabe» no es «cero». El problema es que
el vacío **se contagia a la operación de al lado**:

```
SI(stock > promedio, stock - promedio, 0)
```

Con el promedio vacío eso no da falso: da **nulo**, y la rama se va al «si no». Así que
una familia que no vendió nada en tres meses —la que tiene *todo* su inventario de
excedente— sale con excedente cero. La cifra más alta posible saliendo como la más
baja, sin un aviso.

En el editor de la métrica hay una casilla:

```
☑ Si no hay dato, cero
```

Vale al mostrarla y **dentro de cualquier fórmula que la use**: se envuelve en cada
sitio donde la métrica se lee, que es donde ocurre el contagio.

Es opcional a propósito, porque las dos lecturas son ciertas según la métrica. En un
promedio de ventas, no haber vendido nada **es** cero. En un objetivo, vacío y cero son
distintos —«no se ha cargado» contra «el objetivo es cero»— y marcar la casilla
esconde una carga que falta.

Lo que **no** cambia es cuál es «el último mes con datos»: eso se sigue decidiendo con
la cifra cruda. Si un cero inventado contara como dato, el mes que manda sería siempre
el último del calendario y las ventas de ese mes saldrían en blanco.

Si sólo lo quieres en un sitio y no en la métrica entera, `SIVACIO([metrica], 0)` hace
lo mismo dentro de una fórmula suelta.

#### Una columna con una constante

Una **compuesta** cuya fórmula es sólo un número. En «Calcula desde» eliges
`· otras métricas (compuesta)` y escribes:

```
1
```

Sale como una columna más, con ese valor en cada fila. Sirve para un objetivo escrito a
mano, un factor, o una unidad para dividir.

Lo único: **una constante no puede ir sola** en un widget. No sale de ninguna tabla, así
que no tiene filas propias — pídela junto a la cifra con la que se compara y la
acompañará fila por fila. Si va sola, el widget lo dice.

### Ordenar las métricas: tablas de medidas

Una métrica sale en el panel con su signo **Σ**, así que no se confunde con una
tabla ni con una columna. Y se pueden agrupar en **tablas de medidas**: cajones que
tú inventas —«KPIs de venta», «KPIs de taller»— con **+ Tabla de medidas**. Es lo
mismo que en Power BI, incluido lo importante:

- **No son entidades.** No tienen datos, no se relacionan con nada y no aparecen en
  el lienzo ni en el diagnóstico. Solo ordenan.
- **No cambian ninguna cifra.** En la métrica hay dos campos distintos a propósito:
  **Calcula desde** es el hecho —lo que decide de dónde sale el número— y **Aparece
  en** es el cajón. Mover una métrica de cajón no le toca el resultado.
- Lo que no esté en ningún cajón sigue viéndose **bajo su hecho**, como antes.

Quitar un cajón (`✕`) **no borra sus métricas**: vuelven a verse bajo su hecho.
Cambiarle el nombre (`✎`) arrastra a las suyas con él.

**Cada grupo se pliega** pulsando su cabecera, igual que los grupos de *Transformar*
y *Flujos*: lo que se pulsa es toda la cabecera, no sólo el triángulo. Con cinco
cajones de seis métricas, llegar al último pide atravesar treinta renglones que en
ese momento no te interesan; pliegas el que no estás usando y **se queda plegado**.
Se recuerda por modelo y por cajón, en tu navegador, así que no es un cambio del
modelo: no marca cambios sin guardar ni hay que publicar nada.

### El grano, y por qué conviene comprobarlo

El **grano** son las columnas que *juntas* identifican una fila. En una tabla de
objetivos mensuales son la sucursal y el mes: por separado las dos se repiten —cada
mes vuelven todas las sucursales— y juntas no deberían.

No es la clave primaria. La clave primaria es **una** columna, y es por donde se
une; si declaras como clave primaria una que sí se repite, estás afirmando algo
falso y el motor deja de avisarte cuando una relación duplica filas. Cuando no hay
ninguna columna que valga sola, deja la clave primaria en **(ninguna)** y declara el
grano con las dos.

Las columnas se **eligen de la lista**, no se escriben: cada una queda como una
etiqueta con su × para quitarla, y el desplegable de al lado añade la siguiente. Un
`Fecha_objetivo` con la o minúscula no sería un error de tipografía, sería un grano
que habla de una columna que no existe.

El grano es una afirmación, así que hay un botón **Comprobar** al lado. Cuenta las
filas y las combinaciones distintas:

> No se cumple. 5 080 filas para 40 combinaciones de `sucursal_id`: sobran 5 040.

Vale la pena hacerlo al declararlo y después de cada carga grande. Si un mes se
cargó dos veces, el objetivo queda duplicado y el porcentaje de logro sale a la
mitad **sin que nada falle** — que es la forma de error más cara de encontrar.

Cambiar el grano borra el resultado anterior. Ese cuadro afirma algo de unas columnas
concretas; dejarlo puesto tras quitar una sería afirmar de un grano nuevo lo que se
comprobó del viejo.

### La pestaña «Datos»: filtrar y ordenar por columna

La pestaña **Datos** del modelo tiene dos vistas: **Resultado** —tus métricas, con el
desglose que elijas— y **Muestra de filas** —una tabla tal cual está, sin agregar
nada—. Las dos ejecutan **lo que tienes en pantalla**, sin publicar.

Debajo del título de cada columna hay una casilla. Lo que escribas ahí **lo filtra el
servidor**, no la pantalla:

| Escribes | Busca |
|---|---|
| `AOA` | contiene `AOA` (en columnas de texto) · igual a `AOA` (en números) |
| `=AOA` | exactamente `AOA` |
| `>100` | mayor que 100. También `>=`, `<`, `<=`, `<>` y `!=` |
| `2026-08` | contiene `2026-08` — la forma corta de «las de agosto» |
| `AOA, CAOA` | cualquiera de la lista |

Se aplica con **Enter**, o al salir de la casilla. Un clic en el título ordena:
ascendente, descendente, y un tercer clic vuelve al orden de origen.

**Por qué esto importa más de lo que parece.** La tabla llega recortada —200 filas en
Resultado, las que elijas en Muestra— y el recorte se hace **después** de ordenar y
filtrar. Es decir:

- Ordenar por fecha de mayor a menor **sí** te da las facturas más recientes, porque
  el orden viaja a la consulta.
- Si el resultado se cortó, sale un aviso: *«hay más de 200: se enseñan las 200
  primeras del orden actual»*. Sin ese aviso una tabla recortada se lee como si fuera
  todo, se suma y se firma.

Dos límites que conviene saber:

- **Las métricas no llevan casilla, sólo se ordenan.** Filtrar una métrica es filtrar
  una cifra ya sumada, y estos filtros se aplican antes de sumar: la casilla daría un
  número distinto del que estás viendo. Ordenar de mayor a menor contesta casi siempre
  la misma pregunta.
- En **Muestra de filas** se filtran las columnas de esa tabla, no de las relacionadas.

### Ver el modelo como texto

La pestaña **YAML** enseña el modelo tal cual se guarda. Cuando tienes trabajo sin
publicar hay **dos**, y conviene tener claro cuál miras:

- **Borrador** — lo que estás armando. Es lo que se abre primero.
- **Publicada vN** — lo que ven los tableros **ahora mismo**.

Si el lienzo tiene cambios que todavía no guardaste, el borrador tampoco los lleva:
guarda primero. El aviso de arriba te lo dice.

Es el texto que hay que pasar cuando alguien te pide «el modelo»: llevar el
publicado cuando lo que trabajaste está en el borrador es enseñar un modelo que no
es el tuyo.

**Y se puede traer un YAML de fuera.** El botón **Importar YAML…** abre un cuadro
donde pegarlo: un modelo escrito a mano, un respaldo, o un juego de métricas
traducido de otra herramienta. Sin eso, meter noventa métricas significaba teclearlas
una por una.

Valen dos cosas:

| Lo que pegas | Qué hace |
|---|---|
| El **modelo completo** — empieza por `modelo:` y lleva `entidades:` | Reemplaza el borrador |
| Un **trozo con sólo `metricas:`** (y `tablas_medidas:` si hace falta) | Se mezcla con lo que ya tienes |

La mezcla es lo normal cuando las tablas ya están dibujadas y lo que llega de fuera
son las métricas. Va **por nombre**: las de igual nombre se sustituyen y las demás se
quedan, así que no desaparece nada que hayas escrito. Al terminar te dice qué hizo:
«96 métricas nuevas, 0 reemplazadas y 1 sin tocar».

En los dos casos se toca el **borrador**, nunca una versión publicada — lo que ven los
tableros no cambia hasta que publiques. Y se revisa igual que si lo hubieras armado
en el lienzo: si una métrica nombra una columna o un hecho que no existe, no entra, y
el error habla de la métrica.

El editor de arriba sigue siendo de sólo lectura. Teclear encima de lo que estás
mirando invita a editar por error la versión publicada; importar es un acto con su
botón, que dice qué va a reemplazar.

### Ordenar el lienzo

Con más de media docena de tablas, colocarlas a mano deja de ser posible. El botón
**⊞** de los controles del lienzo las recoloca: **hechos en la primera columna**,
las dimensiones que tocan un hecho en la siguiente, las de copo de nieve después, y
lo que no se relaciona con nada al final, apartado —verlo apartado es información—.
Dentro de cada columna cada tabla se pone a la altura media de aquellas con las que
se relaciona, que es lo que quita la mayoría de los cruces.

Ninguna tabla queda encima de otra y ninguna línea pasa por encima de una tabla.

Es un botón y no algo automático a propósito: la disposición se guarda con el modelo,
y mover de sitio un lienzo que alguien ordenó a mano sin que lo haya pedido es peor
que dejarlo desordenado. Se deshace con **un** «Deshacer».

Y para seguir una relación concreta en un modelo con muchas: **pasa el ratón por una
tabla** y se apagan todas las líneas que no son suyas.

### Tablas con muchas columnas

Cada tabla del lienzo enseña **todas** sus columnas, para que puedas arrastrar desde
cualquiera de ellas: una relación se crea arrastrando de un campo a otro, así que un
campo que no se ve es un campo por el que no se puede unir.

Un catálogo de veintidós columnas ocupa sitio, claro. Para quitarlo de en medio sin
perderlo, el botón de su cabecera la deja en **solo los campos unidos** —los de sus
relaciones y su clave— y te dice cuántos esconde: `+9`. Pulsándolo otra vez vuelven
todos. Los conectores de los campos que quedan siguen funcionando igual, así que las
relaciones que ya tenía se ven perfectamente.

Compactar una tabla **no cambia el modelo**: no marca cambios sin guardar, no sale en
el YAML y no hay que publicar nada. Es como el ancho de los paneles — se guarda en tu
navegador, por modelo, y cada quien la ve como la dejó.

### Los paneles se ensanchan

Los dos paneles laterales —el de la izquierda y el de la derecha— se ensanchan
**arrastrando su borde**, y con **doble clic** vuelven a su ancho normal. El ancho se
recuerda por pantalla y en tu navegador: es una preferencia de este monitor, no algo
que viaje con tu usuario.

Merece la pena para el de la derecha cuando inspeccionas una tabla de muchas columnas:
en su ancho normal los nombres salen cortados, y ahí no se distingue
`Nombre_Conexion` de `Nombre_DB` — que es lo que necesitas leer para elegir por dónde
unirla.

### Cuando cambias la transformación por debajo

El modelo guarda su propia copia de las columnas, tomada el día que agregaste la
tabla. Es a propósito: así el modelo se abre y compila sin tocar la base. El precio es
que si luego cambias la transformación, esa copia se queda vieja — y el inspector de
la entidad te lo dice en un aviso amarillo en cuanto la seleccionas.

El aviso separa tres cosas, porque no se arreglan igual:

| Lo que pasó | Qué hacer |
|---|---|
| Cambió el tipo de una columna, o hay columnas nuevas | **Actualizar columnas desde el origen**. Tu trabajo se conserva: el rol, la etiqueta, «ver» y «PII» no se vuelven a adivinar |
| Una columna ya no está **y no la usa nadie** | Se quita al actualizar, sin más |
| Una columna ya no está **y algo la usa** | El aviso te dice exactamente qué la usa —qué relación, qué métrica, si es la clave o está en el grano— y lo decides tú |

**Si lo que hiciste fue renombrar**, que es el caso normal, díselo: cada columna que
desapareció tiene al lado un desplegable y un botón **«Es la misma»**. Al confirmarlo,
el nombre nuevo se lleva consigo el rol, la etiqueta, «ver», «PII», «única», la clave
primaria, el grano y **las relaciones**. Si hay una sola columna que desapareció y una
sola candidata, te la propone ya elegida.

Lo único que no se arregla solo es la **fórmula de una métrica** que nombre la columna
vieja. Ahí el nombre es texto dentro de una fórmula que puede tener variables, y
cambiarlo por ti podría pisar una `VAR` que se llame igual. Astrolabio te dice qué
métricas hay que revisar, y las revisas tú.

### El panel de diagnóstico

Marca los problemas que producen cifras mal sin avisar:

| Problema | Qué significa |
|---|---|
| **Ruta ambigua** | Hay dos caminos para cruzar dos tablas y dan resultados distintos. Al usarlo, el tablero te pide elegir cuál, y guarda tu respuesta |
| **Fan trap** | Unir dos hechos de distinto grano infla los totales al sumar |
| **Tabla huérfana** | No se relaciona con nada; sus cifras no se pueden cruzar |
| **Falta el grano** | Sin saber qué es una fila, no se puede detectar lo anterior |

Que aparezcan no significa que esté mal: significa que hay una decisión que tomar,
y que la herramienta no la va a tomar por ti en silencio.

### Versiones

Guardar el modelo **crea una versión nueva**; las anteriores no se tocan. Cada
tablero está anclado a una versión concreta, así que cambiar el modelo no rompe en
silencio lo ya publicado.

---

## 7. Tableros

![Un tablero](img/tablero.png)

**Tableros → + Nuevo tablero.** Se arrastran widgets y se colocan a gusto: KPI,
barras, líneas, pastel, tabla.

### El estante: carpetas

Los tableros se guardan en **carpetas**, y en la columna de la izquierda están todas
con cuántos tienen dentro, más «Todos» y «Sin carpeta». El buscador de arriba busca
por el nombre del tablero, por su carpeta y por su modelo.

La carpeta se escribe al crear el tablero, y se cambia después en **Editar → Tablero →
Carpeta**. Se teclea: si ya existe, se ofrece. No hay que crear la carpeta antes ni
borrarla después — una carpeta existe mientras haya algo dentro.

> **Una carpeta solo ordena. No da ni quita acceso a nada.**
>
> Esto es lo único importante que hay que saber de las carpetas. En Qlik un *stream*
> es a la vez la carpeta y el permiso; aquí no. Quién ve qué lo siguen decidiendo el
> **rol** y si el tablero está **publicado**: un lector no ve un borrador aunque esté
> en una carpeta que se llame «Público», y sí ve uno publicado aunque esté en una que
> se llame «Dirección».
>
> Si hace falta que un tablero lo vean solo unas personas, eso se hace con los roles y
> las políticas por fila (capítulo 8), no metiéndolo en una carpeta.

Mover un tablero de carpeta **no le quita la certificación**, y tampoco renombrarlo:
ninguna de las dos cosas toca una cifra. Lo que sí quita el sello es cambiar lo que el
tablero mide.

Cada widget lleva dimensiones (por qué se desglosa) y métricas (qué se mide), y
salen de listas del modelo. Cuando la lista es larga —noventa y seis métricas— tiene
un buscador arriba: busca por el nombre que se ve, por el técnico y por la tabla, sin
acentos y por trozos en cualquier orden, así que `logro unid` encuentra
«% Logro Unidades». Lo que ya está elegido no desaparece al buscar; si lo hiciera, no
habría forma de quitarlo sin acordarse de cómo se llamaba.

### Semáforos: la flecha verde, amarilla o roja

En las propiedades de una columna, **Semáforo → Poner semáforo**. Se compara contra
un **objetivo fijo** (45 días, 100 %, 0) o contra **otra columna del mismo widget**
(lo facturado contra su objetivo, el mes contra el anterior), y hay que decir **hacia
dónde está bien**:

- *Más es mejor* — un logro, unas unidades.
- *Menos es mejor* — los días que un auto lleva en inventario, un gasto.

Esa segunda opción es la razón de que la dirección se declare en vez de adivinarse.
«Más es mejor» no vale para todo: 224 días en inventario contra un objetivo de 45 es
el peor número de la tabla, y un semáforo que pintara verde hacia arriba lo pondría en
verde. Si la columna es un porcentaje, el objetivo se escribe **como se ve** —`100`,
no `1`—.

**El amarillo.** Con un segundo umbral, *amarillo desde*, el semáforo tiene tres
colores: verde al pasar el objetivo, amarillo (◆) entre los dos umbrales y rojo antes.
Con objetivo 100 % y amarillo desde 90 %, un 95 % sale amarillo y un 80 % rojo. Si
menos es mejor, el amarillo va por encima del objetivo. Vacío, el semáforo es de dos
colores. Sólo contra un objetivo fijo.

Se puede mostrar la flecha, el fondo, o los dos. **Siempre hay flecha además de
color**: uno de cada doce hombres no distingue verde de rojo, y una cifra que solo se
lee por el color no se lee.

La excepción es **Solo el color de la cifra**: la cifra en verde o rojo, sin flecha
ni fondo. Sirve para reproducir un informe que ya se lee así —la diferencia contra el
mes anterior que en Qlik sale roja si sube y verde si baja—; para un indicador nuevo
conviene la flecha.

Un caso que conviene conocer, porque es el que más engaña: **una sucursal con objetivo
y sin ninguna venta**. No trae cifra —el hecho no tiene filas para ella—, así que no
hay nada que comparar. Sale en **ámbar con `?`**, no en verde ni en rojo, y al pasar
el ratón se explica. Dejarla sin marcar la haría parecer neutral justo cuando es el
peor caso de la tabla, y pintarla como cero sería que la pantalla decidiera que «sin
filas» significa «cero» — que es una decisión de la métrica, no del semáforo.

### Subtotales por grupo y valores agrupados

En una tabla con varios desgloses —sucursal, tipo de pedido, estatus— cada desglose
después del primero puede llevar **subtotal**: en las propiedades del widget, *Subtotal
en «Tipo pedido»*. El renglón suma ese desglose y los que le siguen **dentro de cada
grupo de los de antes**, y lleva su rótulo (por omisión «Total», se cambia al lado) en
la columna de ese desglose. Es lo que en Qlik se ve como el «GRAN TOTAL» de cada
sucursal y el «TOTAL» de cada tipo.

- Con *Totales al principio* el subtotal va arriba de su grupo; si no, abajo.
- Cada columna se totaliza como diga su total: sumada, promediada, o calculada por el
  motor para el grupo (lo correcto para un porcentaje). Una columna sin total deja el
  subtotal en blanco.
- *Fila de totales* se puede quitar y dejar solo los subtotales.
- Con subtotales, o con *Agrupar los valores repetidos*, una sucursal que se repite en
  filas seguidas se escribe una vez, en una celda alta.

### Ver un widget en grande

El botón **⤢** de la cabecera abre el widget en una ventana que ocupa casi toda la
pantalla, con los mismos filtros. Es para leer una tabla entera cuando en su celda se
ven cortadas las columnas o las filas. Se cierra con **✕** o con Escape.

### La tabla dinámica: la matriz con los meses a lo ancho

**Tipo → Tabla dinámica.** Lleva **dos desgloses**: uno se queda en las filas y otro
se abre en columnas, que es la matriz de «inventario por modelo y mes». Cuál se abre
se elige en **Se abre en columnas**; los demás se quedan a la izquierda, en el orden
de la lista de columnas de desglose.

Con una métrica, cada celda es esa cifra. Con varias, cada valor de columna se abre en
tantas subcolumnas como métricas, y la cabecera queda en dos pisos. A la derecha
aparece una columna **Total** por fila, que se puede quitar.

**Una celda vacía se queda en blanco, no en cero.** No es lo mismo «ese mes no hubo
ninguno» que «no hay dato para ese mes»: un cero afirma algo que el dato no dice.

**Cifras en filas.** Con *Cifras en filas* marcado, cada métrica va en su propia fila
debajo de cada desglose y los meses quedan a lo ancho: inventario, objetivo y reservas
uno debajo de otro, mes a mes, como un estado de cuenta. El encabezado de la columna de
los nombres de las cifras se escribe en *Encabezado de la columna de cifras*. Las
métricas de *Fuera de las columnas* salen como filas con su única cifra en la columna
de total. Con las cifras en filas basta un solo desglose, el que se abre a lo ancho: objetivo, real y alcance uno debajo de otro y una columna por sucursal.

**Totales al principio.** Con *Totales al principio* (en las tablas y en las dinámicas)
la fila de totales va arriba, como primera fila, y en una dinámica la columna de total
va a la izquierda, antes de los meses. Es como los pone Qlik.

**Sin fila de totales.** Quitando *Fila de totales* queda solo la columna de total de
cada fila —el total del año de cada sucursal— sin el renglón que suma todas las
sucursales. Así es, por ejemplo, el inventario mes a mes de la junta de refacciones de
Qlik.

Dos cosas que conviene saber:

- **El orden de las columnas.** Si los valores son números —el mes como número,
  año-mes— van en orden numérico. Si son texto, van en el orden en que el modelo los
  devuelve, que es alfabético: un mes guardado como nombre saldría abril, agosto,
  diciembre. Eso no es un orden, es un error que parece un orden, así que la tabla lo
  avisa arriba y te dice que abras en columnas una columna numérica.
- **El cruce se hace en el navegador**, sobre la misma consulta plana que pide
  cualquier otro widget. Es lo que hace que una tabla dinámica pase por la misma
  seguridad por fila, el mismo anclaje de versión y el mismo Excel que todo lo demás,
  en vez de ser el widget especial que trae sus datos por otro lado. El **máximo de
  filas** se aplica a esas filas planas: si lo alcanzas, faltan combinaciones.

### El catálogo: las métricas por la tabla de la que salen

Debajo de **Métricas** y de **Dimensiones**, lo que se puede elegir viene agrupado
por la tabla de la que sale —`fact_venta`, `fact_servicio`, `fact_refaccion`…— y cada
grupo se abre y se cierra pulsando su nombre. Con casi cien métricas, una lista
plana obliga a atravesar las de ventas para llegar a las de refacciones y no deja ver de
un golpe qué trae cada tabla.

Tres detalles que importan:

- La cabecera de un grupo cerrado **sigue diciendo cuántas hay dentro y cuántas usa
  este widget** («2 de 12»). Un grupo cerrado que esconde una métrica en uso sería
  una trampa.
- Nacen abiertos los grupos que aportan algo a este widget, y cerrados los demás. En
  cuanto abres o cierras uno a mano, se acuerda —en este navegador— y manda tu
  decisión.
- **Al buscar se abren todos**, y lo ya elegido no desaparece nunca de la lista
  aunque no coincida con lo que buscas.

**`compuesta`** no es una tabla: son las métricas calculadas sobre otras métricas.
Por eso va al final y con ese nombre, en vez de mezclada entre las tablas como si
existiera un origen que se llama así.

### Las columnas de un widget: orden y propiedades

Debajo del título, **Columnas de cifras** lista lo elegido **en el orden en que
sale**, numerado, con flechas `↑` y `↓` para subir y bajar. Ese es el orden de las
columnas de la tabla: si quieres «Unidades Vendidas» antes de «Objetivo de Ventas»,
se cambia ahí y se guarda con el tablero. Igual con **Columnas de desglose**, que
son las de la izquierda.

Es una lista aparte del catálogo a propósito: en el catálogo el orden es el del
modelo, y aquí importa otro —el de las columnas de la tabla y de las series del
gráfico—. Mezclarlos obligaría a elegir entre poder buscar y poder ordenar.

Cada columna se abre con `▸` y tiene sus propias propiedades:

- **Etiqueta.** El nombre en *este* widget. En el modelo sigue llamándose igual, que
  es lo que ven los demás tableros: un ajuste de estética no debe cambiarle el
  vocabulario a nadie más.
- **Formato.** Entero, con decimales, moneda o porcentaje. El del modelo viene
  marcado como «(del modelo)», y si lo eliges vuelve a seguir al modelo.
- **Fila de totales** (en las tablas). Suma, promedio, calculado por el motor o sin
  total.

Sobre los totales: se ponen solos **suma** en dinero y en conteos, y **sin total** en
porcentajes y en cifras con decimales. No es pereza: la suma de cuarenta porcentajes
no significa nada, y una cifra con decimales casi siempre es un promedio o una razón,
así que sumarla daría un número que parece bueno y no lo es. Se puede forzar la suma
—la pantalla te deja y te dice por qué no deberías—, pero el total correcto de un
logro se calcula con una métrica que divida los dos totales, no sumando los
porcentajes de cada fila. Eso es **calculado por el motor**: la misma métrica sin
ningún desglose y con los mismos filtros, que para un logro es el logro del total. Es
el total de Qlik y de Power BI. Cuesta una consulta más por tabla, y cuenta todas las
filas aunque la tabla esconda las vacías. Lleva el semáforo de la columna.

El total sumado o promediado es de **las filas que se trajeron**. Si el widget tiene un máximo de filas y
se alcanzó, es el total de ésas.

### «Faltan filas»

Si un widget alcanza su **Máximo de filas** y había más, aparece una banda ámbar encima
del dato:

> **Faltan filas.** Se alcanzó el máximo de 10 filas y hay más. Lo que se ve es una
> parte, y los totales son los de esa parte. Sube el máximo o filtra para que quepa.

No se puede cerrar: mientras la tabla esté cortada, el aviso está. Una tabla recortada
que no dice que lo está se lee como completa, se suma y se firma, y eso es peor que un
error —un error se ve.

En una **tabla dinámica** el aviso dice algo distinto, porque el motivo es otro: cada
fila de la tabla cuesta tantas filas de datos como columnas abra el cruce. Sube el
máximo, o reduce las columnas filtrando el desglose que se abre.

El «Máximo de filas» siempre significa **filas de la tabla que ves**, también en la
dinámica: el cálculo de cuántas filas de datos hacen falta se hace por dentro.

### Hojas: un tablero es un libro

Un tablero tiene **hojas**, como un libro, y se cambia de una a otra en la barra de
pestañas. Cada hoja tiene su propio espacio: un widget vive en una hoja y las
posiciones son de esa hoja, así que dos hojas no se estorban.

**Las selecciones son del libro, no de la hoja.** Si filtras julio en una hoja y
pasas a la siguiente, sigue en julio. Que cada hoja tuviera su propio filtro es la
forma más cara de leer dos cifras que no se pueden comparar.

En **Editar → Hoja** se le pone nombre, se cambia de sitio en el libro, y se elige el
tamaño del espacio de trabajo:

- **Cabe en la pantalla** (por omisión): la hoja entera se ve de un golpe. El alto se
  reparte entre las filas que pidas, así que no hay que desplazar para saber si hay
  algo más abajo. Un widget que nadie ve es una cifra que nadie revisa.
- **Se desplaza**: la fila mide siempre lo mismo y la página baja. Es para un informe
  largo que se lee de arriba abajo, como una hoja con diez secciones.

**Columnas** y **filas** definen la rejilla — de 12 columnas por omisión, hasta 24.
Con más columnas las cajas se ajustan más fino; con 24 columnas de dos centímetros ya
no se lee nada, y por eso ahí está el tope.

Si pones widgets más abajo de las filas que declara la hoja, la hoja **se desplaza de
todos modos** y te lo dice. Recortar lo que sobra dejaría widgets que no se pueden ni
ver ni alcanzar.

### Filtros asociativos

Al hacer clic en un valor, **todo el tablero se filtra**, y los demás filtros
muestran qué valores siguen siendo posibles con esa selección y cuáles ya no. Es el
comportamiento al que uno se acostumbra en Qlik.

Un widget de tipo **Filtro** lleva los campos que quepan, no uno solo. Nace ancho y
bajo —la barra de arriba de la hoja: Año, Mes, Estado, Marca, Sucursal en fila— y en
ese alto cada campo se colapsa en un desplegable que dice en una línea qué hay
elegido. Si lo estiras hacia abajo, los desplegables se convierten en listas abiertas
que se reparten el alto. No hay que configurar nada: lo decide el espacio que le
dejes.

**El nombre de cada campo lo pone el widget.** En el inspector, cada campo del panel
tiene su **Etiqueta**: sirve para que el filtro diga «Mes» y no `NOMBRE_MES`. Cambia
el nombre solo en ese widget; en el modelo sigue llamándose igual, que es lo que ven
los demás tableros.

**En qué orden salen los valores.** Por omisión, por su propio valor — que en un
campo de texto es el orden alfabético, y para los meses no sirve: «abril, agosto,
diciembre» no es como va el año. Eso se arregla en el modelo, no en el tablero:
en la tabla de campos de la entidad, la columna **orden** dice por qué OTRA columna
se ordena. Y como vive en el modelo, hay que **publicar** una versión y que el tablero
la **adopte** —el aviso amarillo de arriba lo ofrece—: mientras el tablero siga
anclado a la versión vieja, el filtro sigue saliendo como salía. Para el nombre del mes, por el número del mes. Es el «ordenar por
columna» de Power BI, y vale para cualquier campo con un orden propio: los rangos de
antigüedad, las etapas de un embudo, las tallas.

Solo se ofrecen columnas de la misma entidad: un orden que viniera de otra tabla
necesitaría una unión, y entonces el orden de un filtro dependería de por dónde se
une, que es exactamente lo que no puede pasar.

### Consultar al pulsar «Aplicar filtros»

En un tablero grande, cada clic en un filtro vuelve a pedir todos los widgets, y casi
siempre se mira un recorte: una marca, un mes, una sucursal. En el panel **Tablero**
(al editar) está **«Consultar datos solo al pulsar Aplicar filtros»**. Con eso:

- Al abrir el tablero **solo se cargan los filtros**. Los widgets dicen «Elige los
  filtros y pulsa Consultar».
- Elegir valores es inmediato: no se consulta nada mientras se marcan.
- **«Consultar»** (la primera vez) o **«Aplicar filtros»** pide los datos con lo
  elegido. El botón se apaga mientras no haya cambios por aplicar.

Mientras se marcan, los demás filtros muestran lo que dejan fuera los filtros **ya
aplicados**, no los que se acaban de marcar: recalcularlo en cada clic es justo la
espera que este modo evita. Se pone al día al aplicar.

Al editar el tablero los datos se piden como siempre, porque quien arma la hoja
necesita ver las cifras. Los informes en PDF y por correo aplican solos sus filtros.

### El formato de una columna

En el inspector, al abrir una columna de cifras, está **Formato de la columna**:
negrita, alineación, color de la letra, color del fondo y **marco**.

El marco elige sus lados, como la barra de bordes de una hoja de cálculo: **Izq**, **Der**,
**Arriba**, **Abajo** y **Entre filas**. «Arriba» y «abajo» son los extremos de la columna
—encima del encabezado y debajo de la última fila, que es la de totales cuando la hay—, no
de cada celda; para las rayas de cada renglón está «entre filas», que es el borde interior
horizontal de Excel.

Es **aparte del semáforo**, y la diferencia importa: el semáforo habla del dato y cambia
de una fila a otra; esto es del informe y es igual en todas las filas. Los dos caben a la
vez, porque el semáforo se dibuja dentro de la celda.

Dos cosas que hace por su cuenta, para que la tabla siga leyéndose:

- **La alineación va también al encabezado** —una columna centrada con el título a la
  izquierda se lee torcida— pero los colores no: si cada columna pintara su encabezado,
  la primera fila dejaría de leerse como una fila de títulos.
- **La fila de totales toma el marco y la alineación, no los colores.** El marco es la
  columna y tiene que llegar abajo; el fondo de los totales es lo que los hace
  reconocibles.

Sin colores puestos, la columna sigue el tema y se lee igual en claro y en oscuro. Con
uno puesto, manda el tuyo en los dos.

En una **tabla dinámica** el formato va por métrica y no por columna: ahí las columnas
las pone el dato —un mes cada una— y no se pueden formatear de a una.

### El tamaño de un widget, en números

Al seleccionarlo, el inspector muestra **Tamaño y sitio**: ancho, alto, columna y fila.
Arrastrar y estirar sirve para acomodar; lo que no sirve es para *acertar*. Dos tablas
que deberían medir igual acaban con una columna de diferencia, y ahí se escribe.

Las medidas van en **columnas y filas de la hoja**, no en píxeles: así el widget mide lo
mismo en un monitor y en un portátil. Si pides más de lo que cabe, se recorta al tamaño
de la hoja; y lo que se ajusta es la posición, no el ancho — quien escribe un ancho
quiere ese ancho.

### Títulos y subtítulos

El widget **Texto** hace de título de sección. Lleva tamaño —desde «Nota» hasta
«Portada»—, color, negrita y alineación, y cuando no le pones título propio **no
dibuja tarjeta**: se lee como parte de la hoja, no como un widget más. Al editar sí
aparece su marco, que es el asa con la que se arrastra.

El color es opcional a propósito: sin color puesto sigue el tema y se lee igual en
claro y en oscuro. Con uno puesto manda el tuyo en los dos, que es lo que quieres
cuando el título va en el color de la marca.

### Ordenar los widgets de la hoja

En la lista de widgets de la izquierda, cada uno lleva **↑ / ↓**. Sube o baja su
**banda** —los widgets que empiezan en la misma fila, como los tres filtros de
arriba—, y las dos bandas se reparten el sitio que ocupaban: nada de lo que hay más
arriba o más abajo se mueve.

Se mueve por bandas y no por posición en una lista porque una hoja es una rejilla, no
una lista: dos widgets pueden estar uno al lado del otro, y eso en una lista no se
puede decir. La lista sale en el orden en que se lee la hoja, que es el mismo en que
sale el informe en PDF.

### Que el informe llegue por correo cada mes

En el menú del botón **PDF** está **«Enviar por correo cada mes…»**. Ahí se configura a
quién, cuándo, de qué periodo y qué va dentro. Lo genera el servidor y lo manda solo: no
hace falta que nadie entre.

**De qué periodo** es lo único que hay que pensar dos veces:

- **El mes anterior** — se calcula en cada envío. El 2 de septiembre manda agosto y el 2
  de octubre manda septiembre, sin que nadie toque nada. Es lo que quieres para un
  informe mensual. Necesita que el modelo tenga marcada la columna del mes; si no la
  tiene, no se deja guardar y lo dice ahí mismo.
- **Los filtros guardados del tablero** — manda siempre con lo que el tablero tenga
  guardado. Si eso es un mes concreto, mandará ese mes para siempre.

**Qué va dentro:** el PDF adjunto, la hoja como imagen en el cuerpo del correo —se ve
sin abrir nada, pero es una imagen y no se puede copiar una cifra—, o las dos.

**El asunto lleva el periodo** aunque escribas uno propio: «Plan de acción — agosto de
2026». Un informe que circula por correo tiene que poder decir de qué mes es sin que
haya que abrirlo.

Dos cosas que conviene tener claras:

- **Se manda con la sesión de quien lo programó.** Si tus políticas te limitan a unas
  sucursales, el correo va limitado igual. Quien lo programa decide con qué ojos se ve.
- **Nace apagado.** Encenderlo es decidir que empieza a salir. Antes de eso, usa
  **«Probar ahora»**: sale a los mismos destinatarios, así que comprueba la lista entera
  y no solo que el servidor de correo contesta.

En la lista se ve cuándo le toca la próxima y cómo fue la última. Si falló, lo dice ahí
—un envío que lleva tres meses fallando en silencio es un informe que nadie recibe y
todos creen que llega.

### Cuando un widget sale vacío

«Sin datos» a secas manda a buscar a ciegas, así que el widget dice **por qué**. Son
cuatro causas y cada una se arregla en otro sitio:

| Lo que dice | Dónde se arregla |
|---|---|
| «`FACT_X` no tiene ni una fila: la tabla está vacía» | En **Flujos**: falta la carga |
| «…ninguna llega al desglose por `A.col → B.col`: la unión no encuentra pareja» | En el **modelo**: casi siempre el tipo o el formato del código |
| «las políticas de seguridad no te dejan ver ninguna» | En **Gobierno**: es lo que se pidió |
| «Los filtros puestos no dejan ninguna fila» | En el propio tablero |

La segunda es la que cuesta encontrar sin ayuda, porque no se parece a un error: se
parece a «no hubo ventas». Para revisarla, mira unas filas de cada tabla en la
pestaña **Datos** del modelo y compara los códigos: `0034` guardado como texto no
encuentra al `34` guardado como entero, y las dos columnas se ven bien.

Y si el aviso es **«no tiene ninguna relación con…»** cuando la relación está
dibujada en el lienzo: el tablero está anclado a una versión del modelo. Publica una
versión y adóptala desde el aviso amarillo del tablero. El mensaje dice qué versión se
está consultando, para que se pueda comparar.

### Exportar

Cada widget tiene su flecha: **Excel** o **CSV**. El archivo lleva una hoja con el
contexto —qué filtros estaban puestos, qué versión del modelo, quién lo exportó y
cuándo— para que una tabla que alguien manda por correo siga diciendo de dónde salió.

### La hoja entera en PDF

El botón **PDF** de la barra de arriba saca la hoja que estás viendo como informe, con
los filtros puestos. Lo primero del menú es lo que quieres casi siempre:

**Descargar PDF** — y **Descargar imagen (PNG)**. El archivo lo genera el **servidor**,
con su propio navegador: no abre ningún diálogo, no depende del navegador que uses y
sale igual en Safari que en Chrome. Es una sola página, del alto que haga falta, con
todo dentro, y **con los filtros que tengas puestos en ese momento** — no hace falta
guardar el tablero antes.

Debajo, separadas por una raya, están las dos de **imprimir**, que abren el diálogo del
navegador. La de A4 es la de papel. La de una sola hoja pide un tamaño de página a
medida, y ahí hay una diferencia que conviene saber: **Chrome lo respeta y Safari no**
—Safari saca tamaño Carta y corta lo que sobra—. Si usas Safari, usa «Descargar PDF».

Las dos formas dibujan lo mismo y miden igual, porque es el mismo código: el servidor
abre esta misma pantalla.

**Mientras trabaja, lo dice.** Generar tarda: el servidor abre la hoja en su navegador y
espera a que cada widget traiga sus cifras, y con una hoja larga eso puede ser medio
minuto. Al pulsar, el menú se convierte en el aviso —con un anillo girando, porque un
texto quieto se lee igual estando atorado— y el botón de la barra pasa a decir
«Generando… 12s». No se dejan las opciones puestas a propósito: quien no ve nada
moverse vuelve a pulsar, y entonces son dos navegadores abriendo la misma hoja.

El aviso lleva los **segundos transcurridos**, y eso es más que un adorno: «generando»
a los tres segundos y a los cuarenta se leen igual, y ahí está toda la diferencia entre
esperar y sospechar. El servidor se rinde a los sesenta, así que el número dice también
cuánto queda de paciencia.

Dos avisos que salen si el servidor no está del todo montado, y los dos traen la orden
para arreglarlo:

- **«Chromium no está donde este proceso lo busca»**: el navegador quedó en la carpeta
  de otra cuenta de Windows.
- **«No hay nada escuchando en…»** o **«sigue en la dirección de desarrollo»**: falta
  `ASTROLABIO_URL_PUBLICA`. El servidor abre la aplicación como la abre una persona, así
  que necesita **la misma dirección que escribes en el navegador**.

En los dos casos hay que reiniciar el servicio Astrolabio después: las variables de
máquina se leen al arrancar.

**Una sola hoja.** Para presentar o mandar por correo. Una única página, del alto
que haga falta y todo lo ancha que necesite la hoja, con **todo dentro**: nada
queda cortado ni partido entre dos páginas porque no hay dos páginas. Es la que
quieres para proyectar.

Sale de 1600 px de ancho —fijo, para que el mismo tablero dé el mismo PDF en un
portátil y en un monitor— y **se ensancha si algo no cabe**: una tabla de veinte
columnas, que en pantalla se desplaza dentro de su widget, aquí no tiene dónde
desplazarse, así que la página crece hasta que entra. Si ni así entra, lo dice y no
entrega un PDF cortado.

**Páginas A4.** Para papel. Se pagina en apaisado; una tabla larga sigue en la
página siguiente repitiendo sus encabezados, y la fila de totales sale una sola vez
y al final.

En las de imprimir, el diálogo del navegador pide el destino: ahí eliges **«Guardar
como PDF»** —o una impresora, si es para papel—. Ese diálogo no se puede saltar desde
una página web: ninguna puede elegir el destino de impresión, y por eso existe la
descarga desde el servidor. Deja los márgenes y la escala como vienen: la medida de la
página ya la trae el documento.

El informe empieza por una cabecera que solo existe en el PDF: el nombre del
tablero, la hoja, **los filtros aplicados**, el modelo y su versión, y quién lo
emitió y cuándo. Es lo mismo que lleva la hoja de procedencia del Excel, y por lo
mismo: un PDF que circula por correo tiene que poder decir de qué mes es sin que
nadie tenga que preguntarlo.

Sale **la hoja activa** —si el tablero tiene varias, cambia de pestaña y saca cada
una—, con sus widgets en el sitio donde los pusiste y en la paleta clara aunque
tengas la pantalla en oscuro.

Dos cosas que conviene saber:

- **Va lo que el widget cargó.** Si a una tabla le faltan filas, el aviso ámbar sale
  con ella, así que el PDF lo dice; pero para el detalle completo lo que hay es el
  Excel del widget, que se trae hasta 50 000 filas.
- El texto de las tablas es **texto de verdad**: se puede buscar y copiar del PDF.
  Los gráficos se redibujan al tamaño que les toca en el informe, así que las
  etiquetas que en pantalla salían recortadas se leen enteras.

---

## 8. Quién ve qué

![Gobierno](img/gobierno.png)

**Gobierno** (solo administradores) tiene tres pestañas.

**Usuarios.** Alta, rol y *atributos*. Un atributo es un dato de la persona —por
ejemplo `region_id = 3`— que las políticas usan para filtrar.

### Contraseñas al crear y al restablecer

Junto al campo hay tres botones: **Generar**, **Ver/Ocultar** y **Copiar**.

- **Generar** crea una del tipo `Kp7m-Qx3r-Tz9w` y la deja a la vista. Sin caracteres
  que se confunden al dictarlos (ni `0`/`O` ni `1`/`l`/`I`): una contraseña temporal
  que falla por una O que era un cero acaba en otra llamada, y a veces en un bloqueo.
- **Copiar** funciona también si se entra por `http://` con la IP del servidor, donde
  el navegador no deja usar el portapapeles moderno.
- Al restablecer, **la contraseña se queda en el campo** después de guardar, para
  copiarla. Antes se borraba justo en ese momento.

**Guardar** también la guarda: si has escrito o generado una, el botón dice
«Guardar, con la contraseña nueva», la pone y **deja el panel abierto** para que la
copies. Antes Guardar la ignoraba y cerraba, así que la persona se quedaba con la
anterior y la que le dabas no funcionaba. Si intentas cerrar con una contraseña sin
guardar, avisa en vez de tirarla.

Lo que no se puede es **verla después**: sólo se guarda su hash, así que al cerrar
el panel ya no hay forma de recuperarla. Si alguien la pierde, se le genera otra.

En **Auditoría**, cada ingreso fallido dice por qué: «contraseña incorrecta ·
intento 3 de 8», «no existe ninguna cuenta con ese correo» —el de quien escribe su
usuario sin el `@dominio`— o «la cuenta está desactivada». A la persona que intenta
entrar se le sigue diciendo lo mismo en todos los casos, para no revelar qué correos
existen. La contraseña que tecleó no se guarda nunca, ni un trozo.

### «No puedo entrar»: desactivado o bloqueado

Son dos cosas distintas, y se resuelven distinto.

**Desactivado.** Lo decide un administrador. La fila sale atenuada con la etiqueta
«desactivado»; se quita en **Editar → Activo**.

**Bloqueado.** Es automático: tras **8 contraseñas equivocadas seguidas** la cuenta no
acepta intentos durante **15 minutos** —ni siquiera con la contraseña buena, porque
si la aceptara, quien estuviera probando sabría que acertó—. En la lista sale una
etiqueta ámbar **«bloqueado · N min»** con su botón **Desbloquear**, que suelta sólo a
esa cuenta. La lista se refresca sola cada 30 segundos.

- **Restablecer la contraseña también desbloquea.** Si alguien llama porque no puede
  entrar y le das una contraseña nueva, le sirve al momento.
- **Desbloquear queda en Auditoría** (`usuario_desbloqueado`, con quién lo hizo y
  cuánto faltaba). Los bloqueos quedan como `ingreso_bloqueado`.
- **No reinicies el servicio para desbloquear a alguien.** También funciona, porque
  el contador vive en memoria, pero suelta a **todas** las cuentas a la vez —incluida
  la que alguien pudiera estar atacando en ese momento—.

**Seguridad por fila.** Una política es una condición que se añade a **todas** las
consultas de quien le aplica:

```
entidad:   cat_sucursal
predicado: region_id = {{ usuario.region_id }}
aplica a:  lector
```

Tres cosas que conviene saber:

- El filtro **no se puede quitar** desde el tablero: se inyecta en el SQL.
- **También filtra el total.** Aunque no desglose por sucursal, la cifra viene
  filtrada. Si no fuera así, el gran total delataría lo que la persona no ve.
- **Falla cerrado**: si a alguien le falta el atributo que la política necesita, no
  ve nada en vez de verlo todo.

**Simulador.** «Ver como» otro usuario, sin su contraseña. Muestra qué políticas le
aplican, con qué valores, y qué cifras le salen. Es la única forma de que un
administrador compruebe una política, porque a él no le aplican.

**Auditoría.** Quién hizo qué y cuándo: ingresos, ingresos fallidos, consultas,
cargas, cambios de política. **No se puede borrar** — un registro que se puede
limpiar no sirve para lo único que existe.

---

## 9. Avisos cuando algo falla

![Avisos](img/avisos.png)

Un flujo que se rompe de madrugada no se lo cuenta a nadie: los tableros siguen
abriendo, con las cifras del día anterior y sin ninguna señal de que están viejas.

Una **regla de aviso** dice a quién contárselo, por **correo** o por **webhook**
(Teams, Slack). Por defecto cubre todo lo que falle, que es lo que conviene: una
regla por dataset deja sin cubrir justo el que se cree mañana.

- **Prueba la regla** con el botón que está a su lado. Un canal que nadie probó no
  es cobertura, es creer que la hay.
- **Repetición**: una carga rota cada 15 minutos mandaría 96 correos al día y
  conseguiría que se archiven todos. Por eso se manda uno y se callan los
  siguientes durante el tiempo que elijas.
- **También avisa al recuperarse**, que es la otra mitad: si no, nadie sabe si
  sigue roto.

Si el correo no está configurado en el servidor, la propia regla lo dice en rojo.

---

## 10. Preguntas frecuentes

**¿Los datos salen de mi servidor?**
No. No hay telemetría, ni fuentes de un CDN, ni ninguna llamada a internet.

**¿Puedo seguir usando Excel?**
Sí: cualquier widget exporta a Excel o CSV con su contexto.

**Una cifra no cuadra con mi sistema origen. ¿Por dónde empiezo?**
1. **Historial del dataset**: ¿cuándo fue la última carga buena?
2. **Conteo por paso** en la transformación: ¿dónde cambia el número?
3. **SQL a la vista** en el tablero (editores y administradores lo ven).
4. **Auditoría**: ¿alguien cambió el modelo o una política?

**¿Por qué el tablero me pide elegir un camino?**
Porque hay dos formas legítimas de cruzar esas tablas y dan cifras distintas. Elige
la que corresponde a tu pregunta; queda guardada en el tablero y ya no vuelve a
preguntar.

**Cambié el modelo y el tablero sigue igual.**
Es a propósito: el tablero está anclado a una versión. Ábrelo y actualízalo a la
versión nueva cuando quieras.

**¿Cuántos datos aguanta?**
Las pruebas corren sobre 11.5 millones de filas en una laptop, con respuestas por
debajo del segundo. El límite práctico es la memoria del servidor.

**¿Se puede en inglés?**
Hoy no; toda la interfaz está en español. Las traducciones son bienvenidas
([CONTRIBUTING.md](../CONTRIBUTING.md)).
